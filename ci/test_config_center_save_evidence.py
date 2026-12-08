"""Protect the ConfigCenter save evidence boundary without a service or a JVM."""
from contextlib import redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from integrations.config_center.save_evidence import INTENT, ROLLBACK_KIND, SNAPSHOT, inspect_save, main


def state(version, digest):
    return {"version": version, "settingsSha256": digest * 64}


def observations():
    operation = {"kind": "CONFIG_UPSERT", "app": "settings", "env": "isolated", "key": "locale.主",
                 "number": "original", "intentSha256": "a" * 64}
    target = {"sourceCommit": "a" * 40, "jarSha256": "b" * 64, "id": "c" * 32}
    intent = {"schema": INTENT, "target": target, "operation": operation, "before": state(1, "1"), "desired": state(2, "2")}
    snapshot = {"schema": SNAPSHOT, "target": target, "operation": operation, "current": state(2, "2"),
                "originalHistory": state(2, "2"), "historyCount": 1, "namespaceRevision": 1,
                "receipt": {"status": "MATCHING_RECEIPT", "result": state(2, "2")}}
    return deepcopy(intent), deepcopy(snapshot)


def verdict(intent, snapshot=None):
    result = inspect_save(intent, snapshot)
    return result["status"], result["reason"]


def write_json(path, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


class ConfigCenterSaveEvidenceTests(unittest.TestCase):
    def test_confirmation_keeps_original_result_when_current_version_is_newer(self):
        intent, snapshot = observations()
        for current in (state(2, "2"), state(3, "3")):
            with self.subTest(current=current):
                snapshot["current"] = current
                result = inspect_save(intent, snapshot)
                self.assertEqual(result["status"], "CONFIRMED_COMMITTED")
                self.assertEqual((result["originalVersion"], result["currentVersion"]), (2, current["version"]))

    def test_missing_receipt_or_readback_stays_unknown_despite_same_settings(self):
        intent, snapshot = observations()
        snapshot["receipt"] = None
        self.assertEqual(verdict(intent, snapshot), ("NEEDS_REVIEW", "ORIGINAL_RECEIPT_MISSING"))
        self.assertEqual(verdict(intent), ("NEEDS_REVIEW", "READBACK_UNAVAILABLE"))

    def test_rollback_requires_same_target_terminal_observation_and_initial_state(self):
        intent, snapshot = observations()
        snapshot.update(receipt=None, originalHistory=None, current=state(1, "1"), historyCount=0, namespaceRevision=0)
        self.assertEqual(verdict(intent, snapshot), ("NEEDS_REVIEW", "ORIGINAL_RECEIPT_MISSING"))
        snapshot["rollback"] = {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64}
        self.assertEqual(verdict(intent, snapshot), ("CONFIRMED_ROLLED_BACK", "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE"))
        for key, value in (("current", state(1, "9")), ("originalHistory", state(2, "2")),
                           ("receipt", {"status": "DIFFERENT_REQUEST", "result": None})):
            with self.subTest(key=key):
                disagreement = deepcopy(snapshot)
                disagreement[key] = value
                self.assertEqual(verdict(intent, disagreement), ("NEEDS_REVIEW", "CONTRADICTORY_EVIDENCE"))

    def test_target_and_each_request_binding_must_match(self):
        intent, snapshot = observations()
        for field in ("sourceCommit", "jarSha256", "id"):
            with self.subTest(target_field=field):
                other = deepcopy(snapshot)
                other["target"][field] = "f" * len(other["target"][field])
                self.assertEqual(verdict(intent, other), ("NEEDS_REVIEW", "TARGET_MISMATCH"))
        for field in ("app", "env", "key", "number", "intentSha256"):
            with self.subTest(request_field=field):
                other = deepcopy(snapshot)
                other["operation"][field] = "f" * len(other["operation"][field])
                self.assertEqual(verdict(intent, other), ("NEEDS_REVIEW", "ORIGINAL_REQUEST_MISMATCH"))

    def test_mismatched_receipt_or_history_is_never_confirmed(self):
        intent, snapshot = observations()
        for status in ("DIFFERENT_REQUEST", "INVALID_RECEIPT"):
            with self.subTest(receipt_status=status):
                other = snapshot | {"receipt": {"status": status, "result": None}}
                self.assertEqual(verdict(intent, other), ("NEEDS_REVIEW", status))
        for fields in ({"originalHistory": None}, {"originalHistory": state(2, "4")}, {"current": state(1, "1")},
                       {"current": state(2, "5")}, {"receipt": {"status": "MATCHING_RECEIPT", "result": state(3, "2")}},
                       {"historyCount": 0}, {"namespaceRevision": 0}):
            with self.subTest(mismatched_fields=fields):
                self.assertEqual(verdict(intent, snapshot | fields), ("NEEDS_REVIEW", "HISTORY_OR_STATE_MISMATCH"))

    def test_cli_confirms_paired_files_in_an_independent_process(self):
        intent, snapshot = observations()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            operation, observation = folder / "original request.json", folder / "saved evidence.json"
            original_pin = write_json(operation, intent)
            snapshot_pin = write_json(observation, snapshot)
            command = [sys.executable, "-B", "-m", "integrations.config_center.save_evidence", str(operation),
                       "--intent-sha256", original_pin, "--snapshot", str(observation),
                       "--snapshot-sha256", snapshot_pin]
            process = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=15)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertEqual(json.loads(process.stdout)["status"], "CONFIRMED_COMMITTED")
            self.assertEqual((sha256(operation.read_bytes()).hexdigest(), sha256(observation.read_bytes()).hexdigest()),
                             (original_pin, snapshot_pin))

    def test_cli_rejects_wrong_digest_and_malformed_pinned_bytes(self):
        intent, snapshot = observations()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            operation, observation = folder / "original.json", folder / "snapshot.json"
            original_pin = write_json(operation, intent)
            wrong_pin = "0" * 64
            for raw, pin_override, reason in (
                (json.dumps(snapshot).encode(), wrong_pin, "FILE_DIGEST_MISMATCH"),
                (b'{"schema":"bad","schema":"twice"}', None, "MALFORMED_EVIDENCE"),
                (b'null', None, "MALFORMED_EVIDENCE"),
            ):
                with self.subTest(reason=reason), redirect_stdout(StringIO()) as output:
                    observation.write_bytes(raw)
                    result = main([str(operation), "--intent-sha256", original_pin, "--snapshot", str(observation),
                                   "--snapshot-sha256", pin_override or sha256(raw).hexdigest()])
                    self.assertEqual(result, 3)
                    self.assertEqual(json.loads(output.getvalue()), {"status": "REJECTED", "reason": reason})


if __name__ == "__main__":
    unittest.main()
