"""Protect the ConfigCenter save evidence boundary without a service or a JVM."""
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_save_comparison
from integrations.config_center import review_diff, save_evidence, save_followup
from integrations.config_center.save_evidence import INTENT, ROLLBACK_KIND, SNAPSHOT, InvalidEvidence, inspect_save, main
from integrations.config_center.save_handoff import HEADER, handoff_text, verified_handoff
from integrations.config_center.web_verify import verify_upload
from integrations.jiuwenswarm import config_save, prepare_config_save
from integrations.jiuwenswarm.saved_files import OWNER_ENV_KEYS
from runtime.runproof_runtime.effectwitness import competition_agent_investigate


MYSQL_TARGET = {"database": "rpf_fixture_config", "serverUuid": "10203040-1122-4334-8111-012345678901"}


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


def mysql_observations():
    intent, snapshot = observations()
    for value in (intent, snapshot):
        value["target"].update(MYSQL_TARGET)
    return intent, snapshot


def write_json(path, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def uploaded(raw):
    return {"bytes": b64encode(raw).decode("ascii"), "sha256": sha256(raw).hexdigest()}


class ConfigCenterSaveEvidenceTests(unittest.TestCase):
    def comparison_fixture(self, difference="none"):
        scratch = Path(self.enterContext(TemporaryDirectory())).resolve()
        bundle = scratch / "same inputs"
        pins = {}
        for role in config_save_comparison.CASES:
            folder = bundle / role
            folder.mkdir(parents=True)
            intent, snapshot = observations()
            for document in (intent, snapshot):
                document["operation"]["number"] = role
            if role == "rolled-back":
                snapshot.update(receipt=None, originalHistory=None, current=state(1, "1"),
                                historyCount=0, namespaceRevision=0)
                snapshot["rollback"] = {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64}
            if role == "needs-review":
                snapshot = None
                if difference in ("key", "app", "env"):
                    intent["operation"][difference] += "-other"
                elif difference == "content":
                    intent["before"]["settingsSha256"] = "9" * 64
                elif difference == "duplicate":
                    intent["operation"]["number"] = "committed"
            intent_pin = write_json(folder / "intent.json", intent)
            snapshot_pin = write_json(folder / "snapshot.json", snapshot) if snapshot else None
            note = verified_handoff(inspect_save(intent, snapshot), 1, intent_pin, snapshot_pin)
            raw = handoff_text(note).encode("ascii")
            (folder / "handoff.txt").write_bytes(raw)
            pins[role] = sha256(raw).hexdigest()

        index = bundle / "comparison.json"
        manifest = {"schema": config_save_comparison.SCHEMA, "handoffSha256": pins}
        pin = write_json(index, manifest)
        return scratch, bundle, pin

    def test_comparison_diagnosis_lists_all_trusted_missing_files_without_partial_results(self):
        scratch, folder, pin = self.comparison_fixture()
        self.enterContext(patch.object(config_save_comparison, "LOCAL", scratch))
        with (patch.object(config_save_comparison, "verify_folder") as verify,
              redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit) as stop):
            config_save_comparison.main([str(folder), "--expect-index-sha256", "0" * 64,
                                         "--expect-index-sha256=" + pin])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("cannot be repeated", errors.getvalue())
        verify.assert_not_called()
        paths = ["committed/intent.json", "committed/snapshot.json", "rolled-back/snapshot.json",
                 "needs-review/handoff.txt"]
        for name in paths:
            (folder / name).unlink()
        with patch.object(config_save_comparison, "recheck_handoff", side_effect=AssertionError("partial review")):
            rejected = config_save_comparison.verify_folder(folder, pin, diagnose=True)
        self.assertEqual(rejected["reason"], "COMPARISON_INPUTS")
        self.assertEqual([r["file"] for r in rejected["file_issues"]], paths)
        self.assertNotIn("cases", rejected)
        self.assertNotIn("same_target_version", rejected)
        self.assertNotIn(str(scratch), str(rejected))
        with patch.object(config_save_comparison, "read_pinned_handoff", side_effect=AssertionError("untrusted index")):
            bad = config_save_comparison.verify_folder(folder, "0" * 64, diagnose=True)
            self.assertEqual(bad["file"], "comparison.json")
            self.assertNotIn("file_issues", bad)

    def test_comparison_diagnosis_rejects_mixed_attachments_without_guessing_snapshot_requirements(self):
        scratch, folder, pin = self.comparison_fixture()
        self.enterContext(patch.object(config_save_comparison, "LOCAL", scratch))
        (folder / "committed/handoff.txt").write_bytes(b"unknown")
        (folder / "committed/intent.json").unlink()
        data = (folder / "committed/snapshot.json").read_bytes()
        for case in ("rolled-back", "needs-review"):
            (folder / case / "snapshot.json").write_bytes(data)
        rejected = config_save_comparison.verify_folder(folder, pin, diagnose=True)
        self.assertEqual([(r["file"], r["reason"]) for r in rejected["file_issues"]], [
            ("committed/handoff.txt", "HANDOFF_DIGEST_MISMATCH"),
            ("rolled-back/snapshot.json", "FILE_DIGEST_MISMATCH"),
            ("needs-review/snapshot.json", "HANDOFF_SNAPSHOT_UNEXPECTED")])
        self.assertNotIn("cases", rejected)

    def test_comparison_diagnosis_distinguishes_setting_content_and_operation(self):
        for difference in ("none", "key", "app", "env", "content", "duplicate"):
            with self.subTest(difference=difference):
                scratch, folder, pin = self.comparison_fixture(difference)
                with patch.object(config_save_comparison, "LOCAL", scratch):
                    result = config_save_comparison.verify_folder(folder, pin, diagnose=True)
                    default = config_save_comparison.verify_folder(folder, pin)
                if difference == "duplicate":
                    self.assertEqual(result, {"status": "REJECTED", "reason": "COMPARISON_DUPLICATE_OPERATION"})
                    continue
                pairs = result.pop("same_target_version")
                self.assertEqual(result, default)
                self.assertEqual(result["cases"][-1]["status"], "NEEDS_REVIEW")
                self.assertEqual(len(pairs), 3)
                self.assertEqual(pairs[1], {"cases": ["committed", "needs-review"],
                                            "same_setting": difference in ("none", "content"),
                                            "same_start": difference == "none"})

    def test_comparison_diagnosis_uses_the_pinned_bytes_once_and_preserves_manual_review(self):
        scratch, folder, pin = self.comparison_fixture()
        seen = set()
        read = config_save_comparison._read

        def once(path, maximum):
            self.assertNotIn(path, seen)
            seen.add(path)
            return read(path, maximum)

        out, err = StringIO(), StringIO()
        with (patch.object(config_save_comparison, "LOCAL", scratch),
              patch.object(config_save_comparison, "_read", side_effect=once),
              redirect_stdout(out), redirect_stderr(err)):
            code = config_save_comparison.main([str(folder), "--expect-index-sha256", pin, "--diagnose", "--summary", "zh-CN"])
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 9)
        self.assertIn("按请求编号分别核对", err.getvalue())
        self.assertEqual(json.loads(out.getvalue())["cases"][2]["reason"], "READBACK_UNAVAILABLE")

    def test_comparison_checks_each_role_and_its_pinned_handoff(self):
        scratch, bundle, pin = self.comparison_fixture()
        with patch.object(config_save_comparison, "LOCAL", scratch):
            result = config_save_comparison.verify_folder(bundle, pin)
            self.assertEqual(result["status"], "CONFIGCENTER_COMPARISON_CHECKED")
            self.assertEqual([row["status"] for row in result["cases"]], list(config_save_comparison.CASES.values()))
            self.assertEqual(result["cases"][2]["reason"], "READBACK_UNAVAILABLE")
            self.assertEqual(config_save_comparison.verify_folder(bundle, "0" * 64)["reason"], "FILE_DIGEST_MISMATCH")
            (bundle / "needs-review/snapshot.json").write_bytes((bundle / "committed/snapshot.json").read_bytes())
            self.assertEqual(config_save_comparison.verify_folder(bundle, pin), {
                "status": "REJECTED", "reason": "HANDOFF_SNAPSHOT_UNEXPECTED", "case": "needs-review",
            })
            (bundle / "committed/handoff.txt").write_bytes((bundle / "rolled-back/handoff.txt").read_bytes())
            self.assertEqual(config_save_comparison.verify_folder(bundle, pin), {
                "status": "REJECTED", "reason": "HANDOFF_DIGEST_MISMATCH", "case": "committed",
            })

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
                       "--intent-sha256", original_pin.upper(), "--snapshot", str(observation),
                       "--snapshot-sha256", snapshot_pin[:32].upper() + snapshot_pin[32:]]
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

    def test_mysql_snapshot_requires_its_original_server_and_catalog(self):
        intent, snapshot = mysql_observations()
        self.assertEqual(verdict(intent, snapshot), ("CONFIRMED_COMMITTED", "ORIGINAL_RECEIPT_AND_HISTORY_MATCH"))
        for field, changed in (
            ("database", "rpf_fixture_restore"), ("serverUuid", "10203040-1122-4334-8111-012345678902"),
        ):
            with self.subTest(field=field):
                other = deepcopy(snapshot)
                other["target"][field] = changed
                self.assertEqual(verdict(intent, other), ("NEEDS_REVIEW", "TARGET_MISMATCH"))

    def test_mysql_target_fields_are_paired_and_h2_rollback_cannot_be_reused(self):
        intent, snapshot = mysql_observations()
        malformed = deepcopy(snapshot)
        del malformed["target"]["serverUuid"]
        with self.assertRaises(InvalidEvidence):
            inspect_save(intent, malformed)
        snapshot.update(receipt=None, originalHistory=None, current=intent["before"])
        snapshot["rollback"] = {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64}
        with self.assertRaises(InvalidEvidence):
            inspect_save(intent, snapshot)

    def test_investigation_cli_compares_recipient_files_and_explains_missing_readback(self):
        intent, snapshot = mysql_observations()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            operation, observation = folder / "received intent.json", folder / "received snapshot.json"
            original_pin = write_json(operation, intent)
            snapshot_pin = write_json(observation, snapshot)
            command = [sys.executable, "-B", "-X", "utf8", "-m", "runtime.runproof_runtime.effectwitness.competition_agent_investigate",
                       "config-save", "--request", "original", str(operation), "--intent-sha256", original_pin,
                       "--summary", "zh-CN"]
            for extra, expected, status, guidance in (
                (["--snapshot", str(observation), "--snapshot-sha256", snapshot_pin], 0, "CONFIRMED_COMMITTED", "对应历史"),
                ([], 2, "NEEDS_REVIEW", "暂停写入"),
            ):
                with self.subTest(status=status):
                    p = subprocess.run(command + extra, cwd=Path(__file__).resolve().parents[1],
                                       capture_output=True, timeout=15)
                    self.assertEqual(p.returncode, expected, p.stderr)
                    self.assertEqual(json.loads(p.stdout)["status"], status)
                    self.assertIn(guidance, p.stderr.decode("utf-8"))

    def test_investigation_checks_exactly_one_original_number_before_opening_snapshot(self):
        intent, _ = mysql_observations()
        with TemporaryDirectory() as temp:
            file = Path(temp) / "intent.json"
            sha = write_json(file, intent)
            args = ["config-save", str(file), "--intent-sha256", sha,
                    "--snapshot", str(file.with_name("unused.json")), "--snapshot-sha256", "0" * 64]
            for selector, reason in (
                (["--request", "another"], "REQUEST_NUMBER_MISMATCH"),
                (["--request", "another", "--request", "original"], "INVALID_REQUEST_NUMBER"),
            ):
                with self.subTest(reason=reason), redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()), \
                        patch.object(save_evidence, "_pinned", wraps=save_evidence._pinned) as read:
                    self.assertEqual(competition_agent_investigate.main(args + selector), 3)
                    self.assertEqual(json.loads(output.getvalue()), {"status": "REJECTED", "reason": reason})
                    read.assert_called_once_with(file, sha)

    def test_web_transfer_preserves_bytes_and_full_version_precision(self):
        intent, snapshot = mysql_observations()
        intent["before"] = state(2**63 - 3, "1")
        intent["desired"] = state(2**63 - 2, "2")
        snapshot.update(current=state(2**63 - 1, "3"), originalHistory=intent["desired"],
                        receipt={"status": "MATCHING_RECEIPT", "result": intent["desired"]})
        form = {"requestNumber": "original"}
        for key, value in (("intent", intent), ("snapshot", snapshot)):
            form[key] = uploaded(json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8") + b"\r\n")
        expected = inspect_save(intent, snapshot)
        actual = verify_upload(json.dumps(form).encode())
        self.assertEqual(actual, expected | {
            "beforeVersion": str(2**63 - 3), "originalVersion": str(2**63 - 2), "currentVersion": str(2**63 - 1),
        })
        form["snapshot"]["sha256"] = "0" * 64
        self.assertEqual(verify_upload(json.dumps(form).encode()), {"status": "REJECTED",
            "reason": "FILE_DIGEST_MISMATCH", "file": "snapshot"})

    def test_web_transfer_needs_original_snapshot_and_rejects_incorrect_inputs(self):
        intent, snapshot = observations()
        form = {"requestNumber": "original", "intent": uploaded(json.dumps(intent).encode())}
        missing = verify_upload(json.dumps(form).encode())
        self.assertEqual((missing["status"], missing["reason"], missing["currentVersion"]),
                         ("NEEDS_REVIEW", "READBACK_UNAVAILABLE", None))
        snapshot["operation"] = snapshot["operation"] | {"number": "different"}
        other = verify_upload(json.dumps(form | {"snapshot": uploaded(json.dumps(snapshot).encode())}).encode())
        self.assertEqual((other["status"], other["reason"], other["originalVersion"], other["currentVersion"]),
                         ("NEEDS_REVIEW", "ORIGINAL_REQUEST_MISMATCH", None, None))
        for changes, reason, file in (
            ({"requestNumber": "Original"}, "REQUEST_NUMBER_MISMATCH", "intent"),
            ({"snapshot": uploaded(b"null")}, "MALFORMED_EVIDENCE", "snapshot"),
            ({"snapshot": uploaded(b'{"a":0,"a":1}')}, "MALFORMED_EVIDENCE", "snapshot"),
            ({"intent": {"sha256": "a" * 64, "bytes": "???="}}, "MALFORMED_EVIDENCE", "intent"),
            ({"intent": uploaded(b" " * (32 * 1024 + 1))}, "FILE_TOO_LARGE", "intent"),
            ({"snapshotPath": "snapshot.json"}, "MALFORMED_EVIDENCE", None),
        ):
            with self.subTest(reason=reason, file=file):
                rejected = verify_upload(json.dumps(form | changes).encode())
                self.assertEqual(rejected, {"status": "REJECTED", "reason": reason, "file": file})


class ConfigCenterHandoffTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.intent, self.snapshot = mysql_observations()
        self.intent_file = self.folder / "received intent.json"
        self.intent_pin = write_json(self.intent_file, self.intent)
        self.snapshot_file = self.folder / "snapshot.json"
        self.snapshot_pin = write_json(self.snapshot_file, self.snapshot)
        self.handoff_file = self.folder / "received summary.txt"
        self.direct = ["--request", "original", "--intent-sha256", self.intent_pin]
        self.received = ["--handoff", str(self.handoff_file)]

    def check(self, *args):
        with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors:
            code = competition_agent_investigate.main(["config-save", str(self.intent_file), *args])
        return code, output.getvalue(), errors.getvalue()

    def test_config_handoff_accepts_browser_text_and_compares_an_independently_pinned_supplement(self):
        browser = "\r\n".join([HEADER, "requestNumber=original", f"intentSha256={self.intent_pin}",
                               "snapshotSha256=-", "status=NEEDS_REVIEW", "reason=READBACK_UNAVAILABLE",
                               "beforeVersion=1", "originalVersion=-", "currentVersion=-"])
        self.handoff_file.write_bytes(browser.encode("utf-8-sig"))
        self.assertEqual(self.check(*self.received), self.check(*self.direct))
        self.assertEqual(self.check(*self.direct, "--print-handoff")[:2], (2, browser.replace("\r\n", "\n") + "\n"))
        more = self.received + ["--additional-snapshot", str(self.snapshot_file), "--additional-snapshot-sha256", self.snapshot_pin]
        code, output, human = self.check(*more, "--summary", "zh-CN")
        self.assertEqual(code, 0)
        result = json.loads(output)
        self.assertTrue(result["comparable"])
        self.assertEqual(result["original"]["reason"], "READBACK_UNAVAILABLE")
        self.assertEqual(result["additional"]["originalVersion"], 2)
        self.assertIn("交接复核", human)
        self.assertIn("快照采集时版本 2", human)
        direct = self.direct + ["--snapshot", str(self.snapshot_file), "--snapshot-sha256", self.snapshot_pin]
        self.assertEqual(self.check(*more, "--print-handoff"), self.check(*direct, "--print-handoff"))

    def test_config_handoff_requires_the_declared_snapshot_and_distinguishes_later_versions(self):
        initial = self.direct + ["--snapshot", str(self.snapshot_file), "--snapshot-sha256", self.snapshot_pin]
        code, summary, _ = self.check(*initial, "--print-handoff")
        self.assertEqual(code, 0)
        self.handoff_file.write_text(summary, encoding="utf-8")
        code, output, _ = self.check(*self.received)
        self.assertEqual((code, json.loads(output)["reason"]), (3, "HANDOFF_SNAPSHOT_REQUIRED"))
        code, output, _ = self.check(*self.received, "--snapshot", str(self.folder / "absent.json"))
        self.assertEqual((code, json.loads(output)["reason"]), (3, "HANDOFF_SNAPSHOT_UNAVAILABLE"))
        old = self.received + ["--snapshot", str(self.snapshot_file)]
        self.assertEqual(self.check(*old), self.check(*initial))
        newer = self.folder / "current snapshot.json"
        sha = write_json(newer, self.snapshot | {"current": state(3, "3")})
        code, output, _ = self.check(*old, "--additional-snapshot", str(newer), "--additional-snapshot-sha256", sha)
        result = json.loads(output)
        self.assertEqual((code, result["comparable"]), (0, True))
        self.assertEqual((result["original"]["currentVersion"], result["additional"]["currentVersion"]), (2, 3))

    def test_config_handoff_rechecks_the_claim_before_opening_any_additional_evidence(self):
        _, summary, _ = self.check(*self.direct, "--print-handoff")
        more = self.received + ["--additional-snapshot", str(self.snapshot_file), "--additional-snapshot-sha256", self.snapshot_pin]
        for text, reason in (
            (summary.replace("reason=READBACK_UNAVAILABLE", "reason=ORIGINAL_RECEIPT_MISSING"), "HANDOFF_RESULT_MISMATCH"),
            (summary.replace(self.intent_pin, "0" * 64), "FILE_DIGEST_MISMATCH"),
            (summary.replace("requestNumber=original", "requestNumber=other"), "REQUEST_NUMBER_MISMATCH"),
        ):
            self.handoff_file.write_text(text, encoding="utf-8")
            with self.subTest(reason=reason), patch.object(save_evidence, "_pinned", wraps=save_evidence._pinned) as read:
                code, output, _ = self.check(*more, "--print-handoff")
                self.assertEqual((code, json.loads(output)["reason"]), (3, reason))
                read.assert_called_once()
        for text, reason in (
            (summary.replace("beforeVersion=1", "requestNumber=other"), "MALFORMED_HANDOFF"),
            (summary + " " * 2048, "HANDOFF_TOO_LARGE"),
        ):
            self.handoff_file.write_text(text, encoding="utf-8")
            with self.subTest(reason=reason), patch.object(save_evidence, "_pinned") as read:
                code, output, _ = self.check(*more)
                self.assertEqual((code, json.loads(output)["reason"]), (3, reason))
                read.assert_not_called()

    def test_config_summary_separates_invalid_supplements_from_the_original(self):
        initial = self.direct + ["--snapshot", str(self.snapshot_file), "--snapshot-sha256", self.snapshot_pin]
        self.handoff_file.write_text(self.check(*initial, "--print-handoff")[1], encoding="ascii")
        extra = self.folder / "other.json"
        pin = write_json(extra, self.snapshot | {"operation": self.snapshot["operation"] | {"number": "other"}})
        for file, digest, code, zh, en in (
            (self.folder / "missing.json", pin, 2, "无法读取补充快照", "Cannot read the additional snapshot"),
            (extra, pin, 2, "补充快照与原请求不符", "Additional snapshot does not match the original request"),
            (extra, "0" * 64, 3, "补充快照的指纹不符", "Additional snapshot digest mismatch"),
        ):
            args = [*self.received, "--snapshot", str(self.snapshot_file), "--additional-snapshot", str(file),
                    "--additional-snapshot-sha256", digest]
            plain = self.check(*args)
            for locale, guidance in (("zh-CN", zh), ("en-US", en)):
                actual = self.check(*args, "--summary", locale)
                self.assertEqual(actual[:2], plain[:2])
                self.assertEqual(code, actual[0])
                self.assertIn(guidance, actual[2].splitlines()[0])
                self.assertIn("CONFIRMED_COMMITTED", actual[2])
                self.assertIn("original", actual[2])
                self.assertNotIn("没有取得原库快照", actual[2])
                self.assertFalse(json.loads(actual[1])["comparable"])

    def test_config_summary_distinguishes_reported_start_from_verified_versions(self):
        args = self.direct + ["--snapshot", str(self.snapshot_file), "--snapshot-sha256", self.snapshot_pin]
        _, handoff, human = self.check(*args, "--print-handoff", "--summary", "zh-CN")
        self.assertIn("保存前版本 1", human)
        self.assertIn("原请求保存版本 2", human)
        self.handoff_file.write_text(handoff.replace("beforeVersion=1", "beforeVersion=3"), encoding="ascii")
        for locale, expected in (("zh-CN", "交接声称保存前版本 3，原意图记录为 1"),
                                 ("en-US", "Handoff claims version 3 before save, original intent records 1")):
            with patch.object(save_evidence, "recheck_additional_details") as extra:
                code, output, human = self.check(*self.received, "--snapshot", str(self.snapshot_file),
                    "--additional-snapshot", "unused.json", "--additional-snapshot-sha256", self.snapshot_pin,
                    "--print-handoff", "--summary", locale)
                self.assertEqual((code, json.loads(output)["reason"]), (3, "HANDOFF_RESULT_MISMATCH"))
                self.assertIn(expected, human)
                extra.assert_not_called()

    def test_config_handoff_marks_only_verified_identical_snapshot_bytes(self):
        direct = self.direct + ["--snapshot", str(self.snapshot_file), "--snapshot-sha256", self.snapshot_pin]
        _, summary, _ = self.check(*direct, "--print-handoff")
        self.handoff_file.write_text(summary, encoding="ascii")
        copy = self.folder / "snapshot-copy.json"
        raw = self.snapshot_file.read_bytes()
        copy.write_bytes(raw)
        args = self.received + ["--snapshot", str(self.snapshot_file), "--additional-snapshot", str(copy),
                                "--additional-snapshot-sha256", self.snapshot_pin, "--summary", "en-US"]
        code, output, human = self.check(*args)
        compared = json.loads(output)
        self.assertEqual(code, 0)
        self.assertTrue(compared["sameSnapshot"])
        self.assertEqual(compared["original"], compared["additional"])
        self.assertIn("verified original snapshot byte for byte", human)
        copy.write_bytes(raw + b" ")
        code, output, human = self.check(*args)
        compared = json.loads(output)
        self.assertEqual((code, compared["reason"], compared["comparable"]), (3, "FILE_DIGEST_MISMATCH", False))
        self.assertNotIn("sameSnapshot", compared)
        self.assertNotIn("verified original snapshot byte for byte", human)

    def test_opposite_config_save_outcomes_require_review_in_both_orders(self):
        intent, committed = observations()
        rolled_back = committed | {
            "receipt": None, "originalHistory": None, "current": intent["before"],
            "historyCount": 0, "namespaceRevision": 0,
            "rollback": {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64},
        }
        intent_pin = write_json(self.intent_file, intent)
        extra_path = self.folder / "additional-snapshot.json"
        for original, extra in ((committed, rolled_back), (rolled_back, committed)):
            original_pin = write_json(self.snapshot_file, original)
            extra_pin = write_json(extra_path, extra)
            first, second = inspect_save(intent, original), inspect_save(intent, extra)
            note = verified_handoff(first, 1, intent_pin, original_pin)
            self.handoff_file.write_text(handoff_text(note), encoding="ascii")
            with self.subTest(first=first["status"], second=second["status"]):
                code, output, human = self.check(*self.received, "--snapshot", str(self.snapshot_file),
                    "--additional-snapshot", str(extra_path), "--additional-snapshot-sha256", extra_pin,
                    "--print-handoff", "--summary", "en-US")
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(output), {
                    "status": "NEEDS_REVIEW", "reason": "CONTRADICTORY_EVIDENCE", "requestNumber": "original",
                    "original": first, "additional": second, "comparable": True,
                })
                self.assertIn("evidence is contradictory", human)

    def test_internal_conflict_survives_normal_supplements_in_cli_and_agent(self):
        intent, saved = observations()
        rollback = {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64}
        conflict = saved | {"rollback": rollback}
        rolled = conflict | {"receipt": None, "originalHistory": None, "current": intent["before"],
                             "historyCount": 0, "namespaceRevision": 0}
        self.intent_file = self.folder / "intent.json"
        note = verified_handoff(inspect_save(intent, conflict), 1, write_json(self.intent_file, intent),
                                write_json(self.snapshot_file, conflict))
        raw = handoff_text(note).encode("ascii")
        (self.folder / "handoff.txt").write_bytes(raw)
        self.handoff_file.write_bytes(raw)
        path = self.folder / "additional-snapshot.json"
        for extra in (saved, rolled, saved | {"receipt": None}):
            pin = write_json(path, extra)
            code, output, _ = self.check(*self.received, "--snapshot", str(self.snapshot_file),
                "--additional-snapshot", str(path), "--additional-snapshot-sha256", pin, "--print-handoff")
            self.assertEqual(code, 2)
            agent = config_save.inspect(self.folder, "original", "original", sha256(raw).hexdigest(),
                                        additional_snapshot_sha256=pin)
            self.assertEqual(agent["next"], "MANUAL_REVIEW_NO_REPLAY")
            for pair in (json.loads(output), agent):
                self.assertEqual((pair["status"], pair["reason"]), ("NEEDS_REVIEW", "CONTRADICTORY_EVIDENCE"))
                self.assertEqual(pair["original"]["reason"], "CONTRADICTORY_EVIDENCE")
                self.assertEqual(pair["additional"]["status"], inspect_save(intent, extra)["status"])

    def test_config_rollback_guidance_requires_confirmed_no_effect(self):
        intent, snapshot = observations()
        self.intent_file = self.folder / "intent.json"
        intent_pin = write_json(self.intent_file, intent)
        note_path = self.folder / "handoff.txt"
        unresolved = snapshot | {"receipt": None, "originalHistory": None, "current": intent["before"],
                                 "historyCount": 0, "namespaceRevision": 0}
        rollback = unresolved | {"rollback": {"kind": ROLLBACK_KIND, "httpStatus": 500, "serverLogSha256": "d" * 64}}
        for snapshot in (rollback, None, unresolved):
            with self.subTest(snapshot=snapshot):
                confirmed = snapshot is rollback
                pin = write_json(self.snapshot_file, snapshot) if snapshot is not None else None
                note = verified_handoff(inspect_save(intent, snapshot), 1, intent_pin, pin)
                raw = handoff_text(note).encode("ascii")
                note_path.write_bytes(raw)
                result = config_save.inspect(self.folder, "original", "original", sha256(raw).hexdigest())
                self.assertEqual(result.get("operatorAction"), "REPORT_NO_EFFECT" if confirmed else None)
                self.assertEqual(result["next"], "REVIEW_SAVED_EVIDENCE" if confirmed else "MANUAL_REVIEW_NO_REPLAY")
                snapshot_args = ["--snapshot", str(self.snapshot_file)] if snapshot is not None else []
                code, _, human = self.check("--handoff", str(note_path), *snapshot_args, "--summary", "en-US")
                self.assertEqual(code, 0 if confirmed else 2)
                self.assertEqual("close this investigation" in human, confirmed)

    def test_config_handoff_refuses_to_pair_wrong_request_wrong_database_and_wrong_bytes(self):
        _, summary, _ = self.check(*self.direct, "--print-handoff")
        self.handoff_file.write_text(summary, encoding="utf-8")
        for other, expected_pin, exit_code, reason in (
            (self.snapshot | {"operation": self.snapshot["operation"] | {"number": "other"}}, None, 2, "ORIGINAL_REQUEST_MISMATCH"),
            (self.snapshot | {"target": self.snapshot["target"] | {"database": "rpf_fixture_other"}}, None, 2, "TARGET_MISMATCH"),
            (self.snapshot, "0" * 64, 3, "FILE_DIGEST_MISMATCH"),
        ):
            with self.subTest(reason=reason):
                sha = write_json(self.snapshot_file, other)
                code, output, _ = self.check(*self.received, "--additional-snapshot", str(self.snapshot_file),
                                             "--additional-snapshot-sha256", expected_pin or sha, "--print-handoff")
                result = json.loads(output)
                self.assertEqual((code, result["reason"], result["comparable"]), (exit_code, reason, False))
                self.assertEqual(result["original"]["reason"], "READBACK_UNAVAILABLE")

    def test_config_handoff_accepts_a_trusted_raw_digest_and_preserves_the_result(self):
        _, summary, _ = self.check(*self.direct, "--print-handoff")
        raw = summary.replace("\n", "\r\n").encode("utf-8-sig")
        self.handoff_file.write_bytes(raw)
        extra = ["--additional-snapshot", str(self.snapshot_file), "--additional-snapshot-sha256", self.snapshot_pin]
        pin = ["--handoff-sha256", sha256(raw).hexdigest().upper()]
        self.assertEqual(self.check(*self.received, *pin), self.check(*self.received))
        self.assertEqual(self.check(*self.received, *pin, *extra), self.check(*self.received, *extra))
        self.assertEqual(self.handoff_file.read_bytes(), raw)

    def test_investigation_accepts_mixed_case_intent_and_snapshot_fingerprints(self):
        _, unfilled, _ = self.check(*self.direct, "--print-handoff")
        self.handoff_file.write_text(unfilled, encoding="ascii")
        direct = ["--request", "original", "--intent-sha256", self.intent_pin.upper(), "--snapshot", str(self.snapshot_file),
                  "--snapshot-sha256", self.snapshot_pin.upper(), "--print-handoff"]
        supplement = [*self.received, "--additional-snapshot", str(self.snapshot_file), "--print-handoff",
                      "--additional-snapshot-sha256"]
        expected = self.check(*supplement, self.snapshot_pin)
        self.assertEqual(expected[0], 0)
        self.assertEqual(self.check(*direct), expected)
        self.assertEqual(self.check(*supplement, self.snapshot_pin[:32].upper() + self.snapshot_pin[32:]), expected)
        rejected, output, _ = self.check(*supplement, "A" * 64)
        self.assertEqual((rejected, json.loads(output)["reason"]), (3, "FILE_DIGEST_MISMATCH"))

    def test_config_handoff_rejects_a_changed_missing_or_unpinned_note_before_reading_evidence(self):
        _, summary, _ = self.check(*self.direct, "--print-handoff")
        raw = summary.encode("utf-8")
        pin = sha256(raw).hexdigest()
        self.handoff_file.write_bytes(raw + b"\n")
        self.assertEqual(self.check(*self.received)[0], 2)
        extra = ["--additional-snapshot", str(self.snapshot_file), "--additional-snapshot-sha256", self.snapshot_pin]
        with patch.object(save_evidence, "_pinned") as saved:
            for anchor, reason in ((pin, "HANDOFF_DIGEST_MISMATCH"), ("not-a-digest", "INVALID_HANDOFF_SHA256")):
                code, output, human = self.check(*self.received, *extra, "--handoff-sha256", anchor, "--summary", "zh-CN")
                self.assertEqual((code, json.loads(output)["reason"]), (3, reason))
                self.assertIn("可信 SHA-256", human)
            self.handoff_file.unlink()
            code, output, human = self.check(*self.received, *extra, "--handoff-sha256", pin, "--summary", "en-US")
            self.assertEqual((code, json.loads(output)["reason"]), (3, "HANDOFF_UNAVAILABLE"))
            self.assertIn("Check the path and permissions.", human)
            saved.assert_not_called()

    def test_config_handoff_digest_requires_a_handoff_file(self):
        with redirect_stderr(StringIO()) as errors, self.assertRaises(SystemExit) as stopped:
            competition_agent_investigate.main(["config-save", str(self.intent_file), *self.direct,
                                                "--handoff-sha256", "0" * 64])
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("--handoff-sha256 requires --handoff", errors.getvalue())


def request_fixture(root):
    """Synthetic originals for the browser-to-terminal handoff, with one repeated reference."""
    folder = Path(root) / "request"
    folder.mkdir()
    intent, snapshot = observations()
    intent_pin = write_json(folder / "intent.json", intent)
    snapshot_pin = write_json(folder / "snapshot.json", snapshot)
    note = verified_handoff(inspect_save(intent), 1, intent_pin, None)
    (folder / "handoff.txt").write_bytes(handoff_text(note).encode("ascii"))
    record = save_followup.review(note, folder / "intent.json", None, [(folder / "snapshot.json", snapshot_pin)] * 2)
    write_json(folder / "record.json", record)


class ConfigFollowUpTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.intent, self.good = observations()
        self.undo = self.good | dict(receipt=None, current=self.intent["before"], originalHistory=None,
                                     rollback=dict(kind=ROLLBACK_KIND, httpStatus=500, serverLogSha256="c"*64))
        self.later = self.good | dict(current=state(9007199254740993, "a"))
        self.intent_file = self.folder / "original.json"
        self.intent_pin = write_json(self.intent_file, self.intent)
        self.handoff = self.folder / "summary.txt"
        self.args = self.base()

    def base(self, snapshot=None):
        pair = self.pair(snapshot) if snapshot else None
        note = verified_handoff(inspect_save(self.intent, snapshot), 1, self.intent_pin, pair[1] if pair else None)
        raw = handoff_text(note).encode("ascii")
        self.handoff.write_bytes(raw)
        return [str(self.intent_file), "--handoff", str(self.handoff), "--handoff-sha256", sha256(raw).hexdigest(),
                *(["--snapshot", str(pair[0])] if pair else [])]

    def pair(self, snapshot):
        path = self.folder / f"file {len(list(self.folder.iterdir()))}.json"
        return path, write_json(path, snapshot)

    def call(self, pairs, *extra):
        args = [*self.args, *(value for p, pin in pairs for value in ("--follow-up", str(p), pin)), *extra]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = save_followup.main(args)
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_follow_up_keeps_initial_review_versions_and_byte_duplicates(self):
        one, two = self.pair(self.good), self.pair(self.later)
        code, result, human = self.call([one, two, two], "--summary", "zh-CN")
        self.assertEqual(code, 0)
        rows = result["rows"]
        self.assertEqual(rows[0]["reason"], "READBACK_UNAVAILABLE")
        self.assertEqual(rows[1]["currentVersion"], "2")
        self.assertEqual(rows[2]["originalVersion"], "2")
        self.assertEqual(rows[2]["currentVersion"], "9007199254740993")
        self.assertEqual(rows[2]["change"], "HIGHER")
        self.assertEqual(rows[3]["duplicateOf"], 2)
        self.assertIn("字节相同 #2", human)
        self.args = self.base(self.good)
        self.assertEqual(self.call([one] * 8)[1]["rows"][-1]["duplicateOf"], 0)
        self.assertEqual(self.call([one] * 9)[0], 3)

    def test_follow_up_preserves_conflicts_between_supplements_in_both_orders(self):
        for a, b in ((self.good, self.undo), (self.undo, self.good),
                     (self.good | {"rollback": self.undo["rollback"]}, self.good)):
            with self.subTest(first=a["receipt"]):
                code, result, human = self.call(list(map(self.pair, (a, b, self.later))), "--summary", "en-US")
                self.assertEqual(code, 2)
                self.assertIn("CONTRADICTORY_EVIDENCE", [i["reason"] for i in result["issues"]])
                self.assertEqual(result["rows"][-1]["status"], "CONFIRMED_COMMITTED")
                self.assertIn("pause writes", human)
        self.assertEqual(self.call([self.pair(self.undo)])[1]["status"], "CONFIRMED_ROLLED_BACK")

    def test_follow_up_locates_bad_inputs_and_keeps_later_valid_evidence(self):
        wrong = self.pair(self.good | {"operation": self.good["operation"] | {"number": "another"}})
        target = self.pair(self.good | {"target": self.good["target"] | {"id": "f"*32}})
        ok = self.pair(self.good)
        code, result, human = self.call([wrong, target, (ok[0], "b"*64), (self.folder / "absent", ok[1]),
                                         self.pair(None), ok], "--summary", "zh-CN")
        self.assertEqual(code, 2)
        self.assertEqual([e["slot"] for e in result["issues"]], [1, 2, 3, 4, 5])
        self.assertEqual([e["reason"] for e in result["issues"]], [
            "ORIGINAL_REQUEST_MISMATCH", "TARGET_MISMATCH", "FILE_DIGEST_MISMATCH",
            "READBACK_UNAVAILABLE", "MALFORMED_EVIDENCE"])
        self.assertIn("#1 · 补错请求", human)
        self.assertNotIn("snapshotSha256", result["rows"][1])
        self.assertEqual(result["rows"][-1]["currentVersion"], "2")
        self.assertNotIn(str(self.folder), str(result))

    def test_follow_up_detects_non_adjacent_state_conflict_and_reversed_order(self):
        self.args = self.base(self.later)
        changed = self.later | {"current": state(9007199254740993, "b")}
        code, result, _ = self.call(list(map(self.pair, (self.good, changed))))
        self.assertEqual(code, 2)
        self.assertEqual(result["issues"], [
            {"slot": 1, "against": 0, "reason": "LOWER_VERSION"},
            {"slot": 2, "against": 0, "reason": "VERSION_CONTENT_CONFLICT"}])
        for reason in ("DIFFERENT_REQUEST", "INVALID_RECEIPT"):
            bad = self.later | dict(receipt=dict(status=reason, result=None))
            self.assertEqual(self.call([self.pair(bad), self.pair(self.later)])[1]["reason"], reason)

    def test_single_supplement_and_agent_match_ordered_review_without_losing_history(self):
        changed = self.later | {"current": state(9007199254740993, "b")}
        lower = self.later | {"current": state(9007199254740992, "a")}
        folder = self.folder
        ip, sp, ap = (folder / f"{name}.json" for name in ("intent", "snapshot", "additional-snapshot"))
        intent_pin = write_json(ip, self.intent)
        for left, right, problem in (
            (self.later, changed, "VERSION_CONTENT_CONFLICT"), (changed, self.later, "VERSION_CONTENT_CONFLICT"),
            (self.later, lower, "LOWER_VERSION"), (lower, self.later, None), (self.later, self.later, None),
            (self.later | {"originalHistory": None}, self.later, "HISTORY_OR_STATE_MISMATCH"),
            (self.later | {"receipt": {"status": "INVALID_RECEIPT", "result": None}}, self.later, "INVALID_RECEIPT"),
            (self.later | {"receipt": {"status": "DIFFERENT_REQUEST", "result": None}}, self.later, "DIFFERENT_REQUEST"),
        ):
            with self.subTest(problem=problem):
                note = verified_handoff(inspect_save(self.intent, left), 1, intent_pin, write_json(sp, left))
                raw = handoff_text(note).encode("ascii")
                hp = folder / "handoff.txt"
                hp.write_bytes(raw)
                pin = write_json(ap, right)
                expected = save_followup.review(note, ip, sp, [(ap, pin)])
                web = verify_upload(json.dumps(dict(handoff=raw.decode(), intent=uploaded(ip.read_bytes())["bytes"],
                    snapshot=uploaded(sp.read_bytes())["bytes"], followUps=[uploaded(ap.read_bytes())])).encode())
                self.assertEqual(web, expected)
                with patch.object(config_save, "read_saved_file", wraps=config_save.read_saved_file) as read:
                    agent = config_save.inspect(folder, "original", "original", sha256(raw).hexdigest(),
                                                additional_snapshot_sha256=pin)
                    self.assertEqual([call.args[0] for call in read.call_args_list], [hp, ip, sp, ap])
                with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as human:
                    code = competition_agent_investigate.main(["config-save", str(ip), "--handoff", str(hp),
                        "--snapshot", str(sp), "--additional-snapshot", str(ap), "--additional-snapshot-sha256", pin,
                        "--summary", "en-US", *(["--print-handoff"] if problem else [])])
                self.assertEqual(code, 2 if problem else 0)
                self.assertEqual(agent["next"], "MANUAL_REVIEW_NO_REPLAY" if problem else "REVIEW_SAVED_EVIDENCE")
                for result in (agent, json.loads(output.getvalue())):
                    self.assertEqual(result["reason"], problem or "ORIGINAL_RECEIPT_AND_HISTORY_MATCH")
                    self.assertEqual(result["status"], expected["status"])
                    self.assertTrue(result["comparable"])
                    self.assertNotIn("settingsSha256", json.dumps(result))
                if problem in ("VERSION_CONTENT_CONFLICT", "LOWER_VERSION"):
                    self.assertIn("Pause writes", human.getvalue().replace("pause writes", "Pause writes"))

    def test_follow_up_reads_each_input_once_and_stops_at_untrusted_handoff(self):
        one, two = self.pair(self.good), self.pair(self.later)
        note = verified_handoff(inspect_save(self.intent, self.good), 1, self.intent_pin, one[1])
        seen = []
        def read(path, maximum):
            seen.append(path)
            return save_evidence._read_bytes(path, maximum)
        save_followup.review(note, self.intent_file, one[0], [two], read_bytes=read)
        self.assertEqual(seen, [self.intent_file, one[0], two[0]])
        seen.clear()
        with self.assertRaisesRegex(InvalidEvidence, "HANDOFF_RESULT_MISMATCH"):
            save_followup.review(note | {"beforeVersion": "3"}, self.intent_file, one[0], [two], read_bytes=read)
        self.assertEqual(seen, [self.intent_file, one[0]])
        self.handoff.write_bytes(b"changed")
        with patch.object(save_followup, "review", side_effect=AssertionError):
            self.assertEqual(self.call([two])[1]["reason"], "HANDOFF_DIGEST_MISMATCH")

    def test_follow_up_saved_record_rechecks_order_types_and_exact_bytes(self):
        pairs = [self.pair(self.good), self.pair(self.later)]
        record = self.folder / "review.json"
        code, saved, _ = self.call(pairs, "--save-record", str(record))
        self.assertEqual((code, saved["recordAction"]), (0, "SAVED"))
        raw = record.read_bytes()
        self.assertEqual(saved["recordSha256"], sha256(raw).hexdigest())
        self.assertNotIn(b"settingsSha256", raw)
        self.assertNotIn(b"file ", raw)
        check = ["--check-record", str(record), saved["recordSha256"].upper()]
        self.assertEqual(self.call(pairs, *check)[1]["recordAction"], "MATCHED")
        for other in (pairs[::-1], pairs[:1], pairs + pairs):
            self.assertEqual(self.call(other, *check)[:2], (3, {
                "status": "REJECTED", "reason": "RECORD_RECOMPUTATION_MISMATCH"}))
        self.assertEqual(self.call(pairs, "--save-record", str(record))[1]["reason"], "RECORD_ALREADY_EXISTS")
        self.assertEqual(raw, record.read_bytes())
        with patch.object(save_followup, "review", side_effect=AssertionError):
            self.assertEqual(self.call(pairs, *check[:-1], "0"*64)[1]["reason"], "RECORD_FILE_DIGEST_MISMATCH")
        for key, replacement in (("status", "CONFIRMED_ROLLED_BACK"), ("slot", False), ("currentVersion", "1")):
            forged = json.loads(raw)
            forged["rows"][0][key] = replacement
            pin = write_json(record, forged)
            self.assertEqual(self.call(pairs, *check[:-1], pin)[0], 3)
        record.write_bytes(b"null")
        self.assertEqual(self.call(pairs, *check[:-1], sha256(b"null").hexdigest())[0], 3)

    def test_follow_up_incomplete_cannot_export_and_verified_conflict_stays_manual(self):
        pairs = [self.pair(self.undo), self.pair(self.good)]
        record = self.folder / "review.json"
        code, result, _ = self.call(pairs + [(self.intent_file, "0"*64)], "--save-record", str(record))
        self.assertEqual((code, result["recordAction"]), (2, "INCOMPLETE"))
        self.assertFalse(record.exists())
        code, saved, _ = self.call(pairs, "--save-record", str(record))
        self.assertEqual(code, 2)
        code, checked, _ = self.call(pairs, "--check-record", str(record), saved["recordSha256"])
        self.assertEqual((code, checked["recordAction"], checked["status"]), (2, "MATCHED", "NEEDS_REVIEW"))
        pairs[0][0].unlink()
        self.assertEqual(self.call(pairs, "--check-record", str(record), saved["recordSha256"])[1]["recordAction"],
                         "INCOMPLETE")

    def test_follow_up_web_and_cli_agree_on_pins_versions_and_bounded_inputs(self):
        pairs = [self.pair(self.good), self.pair(self.later)] * 4
        self.args = self.base(self.good)
        form = dict(handoff=self.handoff.read_text(), intent=uploaded(self.intent_file.read_bytes())["bytes"],
                    snapshot=uploaded(Path(self.args[-1]).read_bytes())["bytes"],
                    followUps=[uploaded(path.read_bytes()) for path, _ in pairs])
        def check(**changes):
            return verify_upload(json.dumps(form | changes).encode())
        result = check()
        self.assertEqual(result, self.call(pairs)[1])
        self.assertEqual(result["rows"][2]["currentVersion"], "9007199254740993")
        for changes in (dict(intent=str(self.intent_file)), dict(snapshot=None), dict(handoff="bad"),
                        dict(followUps=form["followUps"] + [{}]), dict(followUps=[]), dict(requestNumber="other")):
            self.assertEqual(check(**changes)["status"], "REJECTED")
        self.assertEqual(verify_upload(b" " * 90001)["reason"], "FILE_TOO_LARGE")
        form["followUps"][1]["bytes"] = "!"
        result = check()
        self.assertEqual(result["issues"][0], {"slot": 2, "reason": "MALFORMED_EVIDENCE"})
        self.assertEqual(result["status"], "NEEDS_REVIEW")
        self.assertNotIn("snapshotSha256", result["rows"][2])

    def reception(self, snapshots, filename="record.json"):
        pairs = list(map(self.pair, snapshots))
        path = self.folder / filename
        _, saved, _ = self.call(pairs, "--save-record", str(path))
        return [saved["recordSha256"], self.args[4]], [path, self.handoff, self.intent_file, *(p for p, _ in pairs)]

    def receive_files(self, pins, files, *options):
        args = ["--receive", *pins, *options, *(["--files", *map(str, files)] if files else [])]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = save_followup.main(args)
        return code, json.loads(out.getvalue()), err.getvalue()

    def request_output(self, pins, files, *options, side="A", locale="zh-CN"):
        args = ["--receive", *pins, "--print-request", side, locale, *options]
        if files:
            args.extend(["--files", *map(str, files)])
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = save_followup.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_terminal_request_merges_all_snapshot_references_without_exposing_local_names(self):
        self.args = self.base(self.good)
        pins, files = self.reception([self.later, self.good, self.later], "private-调查.json")
        extra = self.folder / "private-note.txt"
        extra.write_bytes(b"unused")
        scope = sha256(":".join(pins).encode()).hexdigest()
        original = sha256(files[4].read_bytes()).hexdigest()
        later = sha256(files[3].read_bytes()).hexdigest()
        expected = (f"RunProof · B · 请按指纹各补交一份原件 (SHA-256)\n待补 原意图 · {self.intent_pin}\n"
                    f"待补 原快照 #0 · 补件 #2 · {original}\n待补 补件 #1 · 补件 #3 · {later}\n调查标识 · {scope}\n")
        selected = [extra, files[1], files[0]]
        self.assertEqual(self.request_output([p.upper() for p in pins], selected, side="B"), (2, expected, ""))
        selected.append(files[5])
        expected = expected.replace(f"待补 补件 #1 · 补件 #3 · {later}\n", "")
        self.assertEqual(self.request_output(pins, selected, side="B"), (2, expected, ""))

    def test_terminal_request_only_lists_pinned_anchors_until_both_are_present(self):
        pins, files = self.reception([self.good])
        scope = sha256(":".join(pins).encode()).hexdigest()
        first = "RunProof · A · Please send these files first (SHA-256)\n"
        record = "Needed Review record · " + pins[0] + "\n"
        handoff = "Needed Handoff · " + pins[1] + "\n"
        end = "Review ID · " + scope + "\n"
        for selected, lines in (([], record + handoff), (files[:1], handoff), (files[1:], record)):
            self.assertEqual(self.request_output(pins, selected, locale="en-US"), (2, first + lines + end, ""))
        other = ["f" * 64, pins[1]]
        _, changed, _ = self.request_output(other, [], locale="en-US")
        self.assertNotIn(scope, changed)
        self.assertNotIn(self.intent_pin, changed)

    def test_terminal_request_never_prints_a_list_for_invalid_complete_or_extra_only_selections(self):
        pins, files = self.reception([self.good])
        conflict, disputed = self.reception([self.good, self.undo], "disputed.json")
        for expected, args, chosen in ((0, pins, files), (2, conflict, disputed),
                                       (2, pins, [*files, files[0]]), (3, [pins[0], pins[0]], files),
                                       (3, ["not-a-pin", pins[1]], [])):
            code, text, note = self.request_output(args, chosen)
            self.assertEqual((code, text), (expected, ""))
            self.assertIn("--summary", note)
        files[0].write_bytes(b"{}")
        invalid = [sha256(files[0].read_bytes()).hexdigest(), pins[1]]
        self.assertEqual(self.request_output(invalid, files)[:2], (3, ""))

    def test_terminal_request_checks_folder_stability_and_disallows_ambiguous_or_writing_options(self):
        pins, files = self.reception([self.good])
        files[2].unlink()
        folder = ("--folder", str(self.folder))
        self.assertEqual(self.request_output(pins, [], *folder), self.request_output(pins, files[:2] + files[3:]))
        original = save_followup.receive
        def interrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            self.assertTrue(result["missing"])
            files[2].write_bytes(b"late file")
            return result
        with patch.object(save_followup, "receive", side_effect=interrupt) as received:
            self.assertEqual(self.request_output(pins, [], *folder)[:2], (3, ""))
            received.assert_called_once()
        for extra in [("--summary", "zh-CN"), ("--print-request", "A", "zh-CN"),
                      ("--append-snapshot", str(files[3]), "b"*64, "--save-as", str(self.folder / "new"))]:
            with self.assertRaises(SystemExit):
                self.request_output(pins, [], *extra)
        for side, locale in (("A B", "en-US"), ("C", "zh-CN"), ("A", "zh")):
            with self.assertRaises(SystemExit):
                self.request_output(pins, [], side=side, locale=locale)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            save_followup.main(["--print-request", "B", "zh-CN"])
        self.assertFalse((self.folder / "new").exists())

    def test_receive_config_record_rebuilds_order_and_reuses_one_copy(self):
        pins, files = self.reception([self.good, self.later, self.later])
        selected = files[:-1][::-1]
        seen = []
        def read(path, maximum):
            self.assertNotIn(path, seen)
            seen.append(path)
            return path.read_bytes()
        result = save_followup.receive(*pins, selected, read_bytes=read)
        self.assertEqual(seen, selected)
        self.assertEqual(result["recordAction"], "MATCHED")
        self.assertEqual([m["position"] for m in result["matched"]], [5, 4, 3, 2, 1, 1])
        self.assertEqual(result["rows"], json.loads(files[0].read_bytes())["rows"])
        self.assertEqual(self.receive_files([p.upper() for p in pins], files)[0], 0)
        self.assertEqual(self.receive_files(pins, selected)[1], result)

    def test_receive_config_record_locates_missing_and_unrelated_files_without_verdict(self):
        pins, files = self.reception([self.good, self.later, self.later])
        other, _ = self.pair(self.undo)
        code, result, human = self.receive_files(pins, [*files[:2], files[3], other, files[3],
                                                       self.folder / "missing"], "--summary", "zh-CN")
        self.assertEqual((code, result["recordAction"]), (2, "INCOMPLETE"))
        self.assertEqual([(e["role"], e.get("slot")) for e in result["missing"]],
                         [("intent", None), ("followUp", 2), ("followUp", 3)])
        self.assertEqual([e["reason"] for e in result["unexpected"]],
                         ["FILE_NOT_LISTED", "EXTRA_COPY", "FILE_UNAVAILABLE"])
        self.assertIn("缺少 补件 #2", human)
        self.assertNotIn("CONFIRMED", str(result) + human)
        self.assertNotIn("rows", result)
        self.assertNotIn(str(self.folder), str(result))
        self.assertEqual(self.receive_files(pins, files + [other])[0], 2)

    def test_receive_config_record_authenticates_both_anchors_before_disclosing_requirements(self):
        pins, files = self.reception([self.good])
        for index, role in enumerate(("record", "handoff")):
            changed = pins.copy()
            changed[index] = "f"*64
            code, result, _ = self.receive_files(changed, files)
            self.assertEqual(code, 2)
            self.assertEqual(result["reason"], "MISSING_ANCHORS")
            self.assertEqual(result["missing"], [{"role": role, "sha256": "f"*64}])
            self.assertNotIn(self.intent_pin, str(result))
        self.assertEqual(self.receive_files(pins, [])[1]["matched"], [])
        self.assertEqual(self.receive_files([pins[0]] * 2, files)[0], 3)
        self.assertEqual(self.receive_files(pins, files * 5)[1]["reason"], "TOO_MANY_FILES")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            save_followup.main([*self.args, "--receive", *pins])

    def test_receive_config_record_rejects_forged_record_and_wrong_original(self):
        pins, files = self.reception([self.good, self.later])
        record = json.loads(files[0].read_bytes())
        for field, value in (("slot", True), ("snapshotSha256", []), ("currentVersion", "9")):
            forged = deepcopy(record)
            forged["rows"][1][field] = value
            new = write_json(files[0], forged)
            code, result, _ = self.receive_files([new, pins[1]], files)
            self.assertEqual(code, 3)
            self.assertNotIn("rows", result)
        other = write_json(files[0], record | {"requestNumber": "unrelated"})
        self.assertEqual(self.receive_files([other, pins[1]], files[:2])[1]["reason"], "RECORD_HANDOFF_MISMATCH")

    def test_receive_config_record_preserves_original_slot_and_dispute(self):
        self.args = self.base(self.good)
        pins, files = self.reception([self.good, self.undo])
        partial = self.receive_files(pins, files[:3])[1]
        self.assertEqual([r["slot"] for r in partial["missing"]], [0, 1, 2])
        code, received, _ = self.receive_files(pins, files[::-1])
        self.assertEqual((code, received["recordAction"]), (2, "MATCHED"))
        self.assertEqual(received["rows"][1]["duplicateOf"], 0)
        self.assertEqual(received["issues"][0], {"slot": 2, "against": 0, "reason": "CONTRADICTORY_EVIDENCE"})

    def test_append_rechecks_each_input_once_and_keeps_duplicates_and_conflicts(self):
        pins, files = self.reception([self.good, self.later, self.later])
        selected = files[:-1][::-1]
        late = self.pair(self.undo)
        seen = []
        def read(path, maximum):
            seen.append(path)
            return path.read_bytes()
        result = save_followup.receive(*pins, selected, append=late, read_bytes=read)
        self.assertEqual(seen, [*selected, late[0]])
        self.assertEqual(result["previous"], self.receive_files(pins, selected)[1])
        self.assertEqual(result["previous"]["status"], "CONFIRMED_COMMITTED")
        self.assertEqual(result["record"]["rows"][:-1], result["previous"]["rows"])
        self.assertEqual(result["record"]["rows"][3]["duplicateOf"], 2)
        self.assertEqual(result["record"]["issues"][0],
                         {"slot": 4, "against": 1, "reason": "CONTRADICTORY_EVIDENCE"})
        self.assertEqual((result["recordAction"], result["status"]), ("EXTENDED", "NEEDS_REVIEW"))

    def test_append_saves_a_portable_record_without_replacing_any_original(self):
        pins, files = self.reception([self.undo, self.good])
        incoming = self.folder / "旧 记录"
        incoming.mkdir()
        for path in files:
            (incoming / path.name).write_bytes(path.read_bytes())
        old = {p: p.read_bytes() for p in incoming.iterdir()}
        path, pin = self.pair(self.good)
        new = self.folder / "new record.json"
        def extend(out):
            return self.receive_files(pins, [], "--folder", str(incoming), "--append-snapshot",
                                      str(path), pin.upper(), "--save-as", str(out), "--summary", "zh-CN")
        self.assertEqual(extend(incoming / new.name)[1]["reason"], "OUTPUT_IN_RECEIVE_FOLDER")
        code, result, summary = extend(new)
        self.assertEqual((code, result["recordAction"]), (2, "SAVED"))
        self.assertIn("追加前 → 追加后", summary)
        self.assertEqual(result["record"]["rows"][-1]["duplicateOf"], 2)
        self.assertEqual(result["record"]["issues"][0], result["previous"]["issues"][0])
        self.assertEqual(extend(new)[1]["reason"], "RECORD_ALREADY_EXISTS")
        self.assertEqual({p: p.read_bytes() for p in incoming.iterdir()}, old)
        self.assertEqual(sha256(new.read_bytes()).hexdigest(), result["recordSha256"])
        self.assertEqual(json.loads(new.read_bytes()), result["record"])
        code, replay, _ = self.receive_files([result["recordSha256"], pins[1]], [new, *files[1:]])
        self.assertEqual((code, replay["recordAction"]), (2, "MATCHED"))
        self.assertEqual(result["record"], {k: replay[k] for k in result["record"]})

    def test_append_requires_original_recomputation_before_opening_the_new_file(self):
        pins, files = self.reception([self.good])
        late = self.pair(self.later)
        def read(path, maximum):
            self.assertNotEqual(path, late[0])
            return path.read_bytes()
        partial = save_followup.receive(*pins, files[:-1], append=late, read_bytes=read)
        self.assertEqual(partial["recordAction"], "INCOMPLETE")
        record = json.loads(files[0].read_bytes())
        record["rows"][1]["currentVersion"] = "9"
        forged = write_json(files[0], record)
        with self.assertRaisesRegex(save_followup.InvalidEvidence, "RECORD_RECOMPUTATION_MISMATCH"):
            save_followup.receive(forged, pins[1], files, append=late, read_bytes=read)

    def test_append_rejects_unrelated_missing_or_untrusted_files_without_saving(self):
        pins, files = self.reception([self.good])
        wrong = self.pair(self.good | {"operation": self.good["operation"] | {"number": "another"}})
        target = self.pair(self.good | {"target": self.good["target"] | {"id": "f"*32}})
        out = self.folder / "forbidden"
        for (path, pin), reason in [(wrong, "ORIGINAL_REQUEST_MISMATCH"), (target, "TARGET_MISMATCH"),
                                    ((files[-1], "b"*64), "FILE_DIGEST_MISMATCH"),
                                    ((out, "a"*64), "READBACK_UNAVAILABLE")]:
            code, result, _ = self.receive_files(pins, files, "--append-snapshot", str(path), pin,
                                                 "--save-as", str(out))
            self.assertEqual((code, result["reason"]), (3, reason))
            self.assertNotIn("record", result)
            self.assertFalse(out.exists())

    def test_append_respects_the_eight_readback_limit(self):
        pins, files = self.reception([self.good] * 8)
        out = self.folder / "ninth"
        code, result, _ = self.receive_files(pins, files, "--append-snapshot", "absent", "b"*64,
                                             "--save-as", str(out))
        self.assertEqual((code, result["reason"]), (3, "FOLLOW_UP_LIMIT"))
        self.assertFalse(out.exists())

    def test_receive_folder_rechecks_the_same_directory_after_each_change(self):
        pins, files = self.reception([self.good, self.later, self.later])
        root = self.folder / "incoming 证据"
        root.mkdir()
        def check():
            return self.receive_files(pins, [], "--folder", str(root), "--summary", "zh-CN")
        for index, path in enumerate(files[:4]):
            (root / f"{9-index}.data").write_bytes(path.read_bytes())
        self.assertEqual([e["slot"] for e in check()[1]["missing"]], [2, 3])
        receipt = root / "one file"
        receipt.write_bytes(files[4].read_bytes())
        before = {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in root.iterdir()}
        code, result, _ = check()
        self.assertEqual((code, result["recordAction"]), (0, "MATCHED"))
        self.assertEqual(before, {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in root.iterdir()})
        receipt.write_bytes(b"changed")
        code, result, text = check()
        self.assertEqual(code, 2)
        self.assertNotIn("rows", result)
        self.assertIn("one file", text)
        self.assertNotIn(str(root), str(result) + text)
        receipt.write_bytes(b" " * 32769)
        self.assertEqual(check()[1]["unexpected"][0]["reason"], "FILE_TOO_LARGE")

    def test_receive_folder_rejects_mixed_mode_nested_linked_and_excess_inputs(self):
        pins, files = self.reception([self.good])
        def check(root):
            return self.receive_files(pins, [], "--folder", str(root))[1]["reason"]
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.receive_files(pins, files, "--folder", str(self.folder))
        self.assertEqual(check(self.intent_file), "INVALID_RECEIVE_FOLDER")
        root = self.folder / "flat"
        root.mkdir()
        self.assertEqual(check(self.folder), "INVALID_FOLDER_ENTRY")
        (root / "linked").hardlink_to(self.intent_file)
        self.assertEqual(check(root), "INVALID_FOLDER_ENTRY")
        many = self.folder / "many"
        many.mkdir()
        for i in range(17):
            (many / str(i)).write_bytes(b".")
        self.assertEqual(check(many), "TOO_MANY_FILES")

    def test_receive_folder_discards_a_result_if_the_file_set_changes_during_read(self):
        pins, _ = self.reception([self.good])
        original = save_followup.receive
        def add_file(*args, **kwargs):
            result = original(*args, **kwargs)
            self.assertEqual(result["recordAction"], "MATCHED")
            (self.folder / "new.json").write_bytes(b"new")
            return result
        with patch.object(save_followup, "receive", side_effect=add_file):
            code, result, _ = self.receive_files(pins, [], "--folder", str(self.folder))
            self.assertEqual((code, result["reason"]), (3, "RECEIVE_FOLDER_CHANGED"))
            self.assertNotIn("rows", result)

    def test_receive_upload_replays_the_exact_same_files_without_accepting_paths(self):
        pins, files = self.reception([self.undo, self.good])
        files = files[::-1]
        encoded = [uploaded(p.read_bytes())["bytes"] for p in files]
        def check(values, **extra):
            return verify_upload(json.dumps(dict(receive=dict(recordSha256=pins[0],
                handoffSha256=pins[1], files=values), **extra)).encode())
        with patch.object(Path, "open", side_effect=AssertionError):
            matched = check(encoded)
            partial = check(encoded[1:])
            invalid = check([str(files[0]), *encoded[1:]])
        self.assertEqual(matched, self.receive_files(pins, files)[1])
        self.assertEqual((matched["recordAction"], matched["status"]), ("MATCHED", "NEEDS_REVIEW"))
        self.assertEqual(partial, self.receive_files(pins, files[1:])[1])
        self.assertEqual(invalid["recordAction"], "INCOMPLETE")
        self.assertNotIn("rows", invalid)
        self.assertEqual(check(encoded, snapshot={})["status"], "REJECTED")
        self.assertEqual(check([""] * 17)["reason"], "TOO_MANY_FILES")
        self.assertEqual(check("not files")["reason"], "MALFORMED_EVIDENCE")

    def review_folder(self, name, snapshots):
        pins, files = self.reception(snapshots, name + ".record.json")
        folder = self.folder / name
        folder.mkdir()
        for i, file in enumerate(files):
            (folder / f"{i}.data").write_bytes(file.read_bytes())
        return pins[0], folder

    def compare_reviews(self, before, after, *options):
        args = ["--handoff-sha256", self.args[4], "--before", *map(str, before), "--after", *map(str, after)]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = review_diff.main([*args, *options])
        return code, json.loads(out.getvalue()), err.getvalue()

    def paired_request(self, before, after, *options, locale="zh-CN"):
        args = ["--handoff-sha256", self.args[4].upper(), "--before", before[0].upper(), str(before[1]),
                "--after", after[0].upper(), str(after[1]), "--print-request", locale, *options]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = review_diff.main(args)
        return code, out.getvalue(), err.getvalue()

    def assert_request_status(self, module, args, expected):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = module.main(list(map(str, args)))
        saved_or_current = expected == "REQUEST_CURRENT" or expected.startswith("REQUEST_SAVED ")
        self.assertEqual((code, out.getvalue(), err.getvalue()), (2 if saved_or_current else 3, expected + "\n", ""))

    def test_saved_request_tracks_only_current_missing_roles_and_accepted_text_encodings(self):
        pins, files = self.reception([self.good, self.good])
        note = self.folder / "private 清单.txt"
        args = ["--receive", *pins, "--check-request", "A", note, "--files", *files[:2]]
        for locale in ("zh-CN", "en-US"):
            _, text, _ = self.request_output(pins, files[:2], locale=locale)
            for enc in ("utf-8", "utf-8-sig", "utf-16", "utf-16-be"):
                raw = ("\t" + text.replace("\n", "\r\n") + "\u3000").encode(enc)
                if enc == "utf-16-be":
                    raw = b"\xfe\xff" + raw
                note.write_bytes(raw)
                self.assert_request_status(save_followup, args, "REQUEST_CURRENT")
                self.assertEqual(note.read_bytes(), raw)
        extra = self.folder / "unrelated"
        extra.write_bytes(b"file not on the list")
        self.assert_request_status(save_followup, [*args, extra], "REQUEST_CURRENT")
        for added in ([files[2]], [files[3]], files[2:4]):
            self.assert_request_status(save_followup, [*args, *added], "REQUEST_NOT_CURRENT")
        self.assert_request_status(save_followup, ["--receive", *pins, "--check-request", "B", note,
                                                   "--files", *files[:2]], "REQUEST_NOT_CURRENT")

    def test_saved_request_rejects_injected_changed_or_rescoped_text_even_if_names_still_match(self):
        pins, files = self.reception([self.good, self.good])
        note = self.folder / "old.txt"
        args = ["--receive", *pins, "--files", *files[:2], "--check-request", "A", note]
        _, text, _ = self.request_output(pins, files[:2])
        lines = text.splitlines()
        for old in ("", "private text\n" + text, "\x1c" + text, text.replace(" · 补件 #2", ""),
                    text.replace("原意图", "Intent"), text.replace("#1", "#2"), text.replace("\n", "\r"),
                    "\n".join([lines[0], lines[2], lines[1], lines[3]]), text + "REQUEST_CURRENT"):
            self.assertNotEqual(old, text)
            note.write_bytes(old.encode())
            self.assert_request_status(save_followup, args, "REQUEST_NOT_CURRENT")
        _, anchors, _ = self.request_output(pins, files[:1])
        note.write_bytes(anchors.encode())
        other, _ = self.reception([self.undo], "other.json")
        # Waiting for exactly the same handoff, but on a different pinned review.
        self.assert_request_status(save_followup, ["--receive", *other, "--check-request", "A", note,
                                                   "--files", self.folder / "other.json"], "REQUEST_NOT_CURRENT")

    def test_saved_request_bounds_untrusted_input_and_does_not_follow_linked_or_invalid_files(self):
        pins, _ = self.reception([self.good])
        note = self.folder / "private.txt"
        args = ["--receive", *pins, "--check-request", "B", note]
        _, text, _ = self.request_output(pins, [], side="B")
        self.assert_request_status(save_followup, args, "REQUEST_UNAVAILABLE")
        self.assert_request_status(save_followup, [*args[:-1], self.folder], "REQUEST_UNAVAILABLE")
        boundary = text.ljust(2048, "\u3000")
        for raw in (b"\xff", b"\xff\xfeA", boundary.encode() + b" ", b"x" * 10000):
            note.write_bytes(raw)
            self.assert_request_status(save_followup, args, "REQUEST_UNAVAILABLE")
        note.write_bytes(boundary.encode())
        self.assert_request_status(save_followup, args, "REQUEST_CURRENT")
        (self.folder / "link").hardlink_to(note)
        self.assert_request_status(save_followup, args, "REQUEST_UNAVAILABLE")
        self.assert_request_status(save_followup, ["--receive", pins[0], pins[0], *args[3:]], "EVIDENCE_REJECTED")

    def test_saved_paired_request_changes_group_after_the_first_folder_is_complete(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.good, self.undo])
        note = self.folder / "check.txt"
        args = ["--handoff-sha256", self.args[4], "--before", *a, "--after", *b, "--check-request", note]
        for _, folder in (a, b):
            (folder / "2.data").unlink()
        note.write_bytes(self.paired_request(a, b)[1].encode())
        self.assert_request_status(review_diff, args, "REQUEST_CURRENT")
        (a[1] / "2.data").write_bytes(self.intent_file.read_bytes())
        self.assert_request_status(review_diff, args, "REQUEST_NOT_CURRENT")
        note.write_bytes(self.paired_request(a, b, locale="en-US")[1].encode())
        self.assert_request_status(review_diff, args, "REQUEST_CURRENT")
        self.assert_request_status(review_diff, [*args[:2], "--before", *b, "--after", *a, *args[-2:]],
                                   "REQUEST_NOT_CURRENT")
        (b[1] / "2.data").write_bytes(self.intent_file.read_bytes())
        self.assert_request_status(review_diff, args, "REQUEST_NOT_CURRENT")
        self.assertEqual(self.compare_reviews(a, b)[1]["status"], "NEEDS_REVIEW")
        (a[1] / "nested").mkdir()
        self.assert_request_status(review_diff, args, "EVIDENCE_REJECTED")

    def test_saved_request_cannot_write_or_combine_modes(self):
        target = self.folder / "no-write"
        a = self.review_folder("a", [self.good])
        one = ["--receive", a[0], self.args[4], "--check-request", "A", target]
        pair = ["--handoff-sha256", self.args[4], "--before", *a, "--after", *a, "--check-request", target]
        for module, base, options in (
            (save_followup, one, [["--check-request", "B", target], ["--print-request", "A", "en-US"],
                                  ["--append-snapshot", target, a[0], "--save-as", target]]),
            (review_diff, pair, [["--check-request", target], ["--print-request", "en-US"],
                                 ["--save-report", target], ["--check-report", target, a[0]]]),
        ):
            for option in [*options, ["--summary", "zh-CN"]]:
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    module.main(list(map(str, [*base, *option])))
        for args in (one[3:], [*one[:4], "C", target]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                save_followup.main(list(map(str, args)))
        self.assertFalse(target.exists())

    def test_save_request_writes_exact_browser_text_once_and_cannot_truncate_when_complete(self):
        pins, files = self.reception([self.good, self.good])
        for locale in ("zh-CN", "en-US"):
            note = self.folder / ("保存 " + locale + ".txt")
            args = ["--receive", *pins, "--save-request", "B", locale, note, "--files", *files[:2]]
            raw = self.request_output(pins, files[:2], side="B", locale=locale)[1].encode("utf-8")
            self.assert_request_status(save_followup, args, "REQUEST_SAVED " + sha256(raw).hexdigest())
            stamp = note.stat().st_mtime_ns
            self.assert_request_status(save_followup, args, "REQUEST_ALREADY_EXISTS")
            self.assert_request_status(save_followup, [*args, *files[2:4]], "NO_REQUEST")
            self.assert_request_status(save_followup, [*args, *files[2:]], "NO_REQUEST")
            self.assertEqual((note.read_bytes(), note.stat().st_mtime_ns), (raw, stamp))

    def test_save_request_refuses_missing_selected_paths_and_failed_writes(self):
        pins, files = self.reception([self.good])
        note = self.folder / "missing.txt"
        args = ["--receive", *pins, "--save-request", "A", "en-US", note]
        self.assert_request_status(save_followup, [*args, "--files", *files[:2], note], "REQUEST_OUTPUT_CONFLICT")
        self.assert_request_status(save_followup, ["--receive", "unknown", *args[2:]], "EVIDENCE_REJECTED")
        self.assert_request_status(save_followup, [*args[:-1], note / "new.txt"], "REQUEST_WRITE_FAILED")
        self.assertFalse(note.exists())
        with patch.object(save_followup, "read_saved_file", return_value=b"different"):
            self.assert_request_status(save_followup, args, "REQUEST_WRITE_FAILED")
        self.assertTrue(note.read_bytes().startswith(b"RunProof"))
        self.assert_request_status(save_followup, args, "REQUEST_ALREADY_EXISTS")

    def test_save_paired_request_keeps_the_file_outside_both_inputs_and_tracks_the_actual_side(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.later])
        (b[1] / "2.data").unlink()
        note = self.folder / "saved.txt"
        args = ["--handoff-sha256", self.args[4], "--before", *a, "--after", *b, "--save-request", "zh-CN"]
        for _, folder in (a, b):
            bad = folder / "output.txt"
            self.assert_request_status(review_diff, [*args, bad], "OUTPUT_IN_RECEIVE_FOLDER")
            self.assertFalse(bad.exists())
        single = ["--receive", b[0], self.args[4], "--folder", b[1], "--save-request", "B", "zh-CN"]
        self.assert_request_status(save_followup, [*single, b[1] / "out.txt"], "OUTPUT_IN_RECEIVE_FOLDER")
        raw = self.paired_request(a, b)[1].encode()
        self.assertIn(" · B · ".encode(), raw)
        self.assert_request_status(review_diff, [*args, note], "REQUEST_SAVED " + sha256(raw).hexdigest())
        self.assert_request_status(review_diff, [*args, note], "REQUEST_ALREADY_EXISTS")
        (a[1] / "changed").mkdir()
        self.assert_request_status(review_diff, [*args, note], "EVIDENCE_REJECTED")
        self.assertEqual(note.read_bytes(), raw)

    def test_save_request_requires_one_action_and_does_not_write_after_folder_change(self):
        a = self.review_folder("a", [self.good])
        (a[1] / "2.data").unlink()
        note = self.folder / "no-write"
        single = ["--receive", a[0], self.args[4], "--folder", a[1], "--save-request", "A", "zh-CN", note]
        pair = ["--handoff-sha256", self.args[4], "--before", *a, "--after", *a, "--save-request", "en-US", note]
        for module, args, extra in (
            (save_followup, single, [["--append-snapshot", note, a[0]], ["--check-request", "B", note],
                                     ["--print-request", "B", "zh-CN"], single[-4:]]),
            (review_diff, pair, [["--save-report", note], ["--check-request", note],
                                 ["--print-request", "zh-CN"], pair[-3:]]),
        ):
            invalid = [[*args, *item] for item in [*extra, ["--summary", "zh-CN"]]]
            for command in [*invalid, [*args[:-2], "fr", note]]:
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    module.main(list(map(str, command)))
        original = save_followup.receive
        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            (a[1] / "late").write_bytes(b"late")
            return result
        with patch.object(save_followup, "receive", side_effect=change):
            self.assert_request_status(save_followup, single, "EVIDENCE_REJECTED")
        self.assertFalse(note.exists())

    def test_paired_request_follows_the_first_incomplete_set_even_with_shared_material(self):
        a = self.review_folder("private-a", [self.good])
        b = self.review_folder("private-b", [self.good, self.later, self.later])
        for _, folder in (a, b):
            (folder / "2.data").unlink()
        for name in ("4.data", "5.data"):
            (b[1] / name).unlink()
        def single(group, side, locale):
            return self.request_output([group[0], self.args[4]], list(group[1].iterdir()), side=side, locale=locale)
        first = self.paired_request(a, b)
        self.assertEqual(first, single(a, "A", "zh-CN"))
        self.assertIn("待补 原意图 · " + self.intent_pin, first[1])
        self.assertNotIn("补件", first[1])
        (a[1] / "2.data").write_bytes(self.intent_file.read_bytes())
        second = self.paired_request(a, b, locale="en-US")
        self.assertEqual(second, single(b, "B", "en-US"))
        self.assertIn("Needed Intent · " + self.intent_pin, second[1])
        self.assertIn("Needed Follow-up #2 · Follow-up #3 · ", second[1])
        self.assertNotIn("private", second[1])
        self.assertEqual(self.paired_request(b, a), single(b, "A", "zh-CN"))

    def test_paired_request_binds_the_correct_scope_even_with_the_same_missing_file(self):
        a = self.review_folder("a", [self.good])
        b = self.review_folder("b", [self.later])
        (b[1] / "1.data").unlink()
        first = self.paired_request(a, b)
        self.assertEqual(first[0], 2)
        self.assertIn("RunProof · B · 请先补交", first[1])
        self.assertIn("待补 交接说明 · " + self.args[4], first[1])
        self.assertNotIn("原意图", first[1])
        (a[1] / "1.data").unlink()
        second = self.paired_request(b, a)
        self.assertIn("RunProof · A · 请先补交", second[1])
        third = self.paired_request(a, b)
        self.assertEqual(third[1].splitlines()[:-1], second[1].splitlines()[:-1])
        self.assertNotEqual(third[1], second[1])
        self.assertEqual(first[1].replace(" · B · ", " · A · "), second[1])

    def test_paired_request_omits_complete_held_extra_only_and_rejected_results(self):
        a = self.review_folder("a", [self.good])
        b = self.review_folder("b", [self.good, self.undo])
        for left, right, code in ((a, a, 0), (a, b, 2), (a, ("bad", b[1]), 3)):
            status, text, notice = self.paired_request(left, right)
            self.assertEqual((status, text), (code, ""))
            self.assertIn("--summary", notice)
        (a[1] / "private").write_bytes(b"unexpected")
        (b[1] / "0.data").unlink()
        self.assertEqual(self.paired_request(a, b)[:2], (2, ""))
        (b[1] / "nested").mkdir()
        self.assertEqual(self.paired_request(a, b)[:2], (3, ""))

    def test_paired_request_rechecks_both_folders_and_disallows_report_or_summary_options(self):
        a = self.review_folder("a", [self.good])
        b = self.review_folder("b", [self.later])
        (b[1] / "0.data").unlink()
        original = review_diff.receive
        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            if args[0] == b[0]:
                (a[1] / "late").write_bytes(b"change")
            return result
        with patch.object(review_diff, "receive", side_effect=changed) as received:
            self.assertEqual(self.paired_request(a, b)[:2], (3, ""))
            self.assertEqual(received.call_count, 2)
        destination = self.folder / "no-report"
        with patch.object(review_diff, "compare_folders", side_effect=AssertionError):
            for extra in (("--save-report", str(destination)), ("--check-report", str(destination), "f"*64),
                          ("--summary", "zh-CN"), ("--print-request", "en-US")):
                with self.assertRaises(SystemExit):
                    self.paired_request(a, b, *extra)
        self.assertFalse(destination.exists())

    def test_review_diff_locates_the_only_replaced_snapshot_despite_equal_final_bytes(self):
        a = self.review_folder("baseline", [self.good, self.later, self.later, self.undo, self.later])
        b = self.review_folder("received", [self.good, self.later, self.later, self.later, self.later])
        code, result, summary = self.compare_reviews(a, b, "--summary", "zh-CN")
        report = result["report"]
        self.assertEqual((code, result["status"]), (2, "NEEDS_REVIEW"))
        self.assertEqual((report["firstDifference"], report["differentSlots"]), (4, [4]))
        self.assertEqual(report["relation"], "CHANGED")
        self.assertEqual(report["before"]["status"], "NEEDS_REVIEW")
        self.assertEqual(report["after"]["status"], "CONFIRMED_COMMITTED")
        self.assertEqual(report["after"]["rows"][4]["duplicateOf"], 2)
        for marker in ("首次不同 #4", "#4 ↔ #1", "#4 A · 已确认回滚", "重复 #2", "暂停写入"):
            self.assertIn(marker, summary)
        self.assertNotIn(str(self.folder), str(result))

    def test_review_diff_preserves_order_counts_and_original_under_both_directions(self):
        self.args = self.base(self.good)
        g, h = self.good, self.later
        a = self.review_folder("A", [g, g, h])
        for i, (rows, forward, backward, slots) in enumerate([
            ([g, g, h], "SAME", "SAME", []),
            ([g, g, h, h], "APPENDED", "TRUNCATED", [4]),
            ([g, h], "REMOVED", "INSERTED", [2, 3]),
            ([g, h, g], "REORDERED", "REORDERED", [2, 3]),
            ([g, h, h], "CHANGED", "CHANGED", [2]),
        ]):
            b = self.review_folder(str(i), rows)
            for x, y, relation in ((a, b, forward), (b, a, backward)):
                code, result, summary = self.compare_reviews(x, y, "--summary", "en-US")
                report = result["report"]
                self.assertEqual((report["relation"], report["differentSlots"]), (relation, slots))
                self.assertEqual(report["firstDifference"], slots[0] if slots else None)
                self.assertEqual(code, 0 if relation in ("SAME", "APPENDED") else 2)
                if code:
                    self.assertIn("Pause writes", summary)
                self.assertEqual(report["before"]["rows"][1]["duplicateOf"], 0)

    def test_review_diff_counts_occurrences_instead_of_differing_positions(self):
        a = self.review_folder("held", [self.good, self.later, self.later, self.undo, self.later])
        b = self.review_folder("short", [self.good, self.later, self.undo, self.later])
        code, result, zh = self.compare_reviews(a, b, "--summary", "zh-CN")
        self.assertEqual((code, result["report"]["differentSlots"]), (2, [3, 4, 5]))
        self.assertIn("3 个位置不同。按指纹统计补件，B 比 A 少 1 次，多 0 次", zh)
        self.assertIn("仅 A 有的指纹 0 个，仅 B 有的指纹 0 个", zh)
        pin = result["report"]["before"]["rows"][2]["snapshotSha256"]
        self.assertIn(pin + " · A (3) #2, #3, #5 · B (2) #2, #4", zh)
        self.assertIn("仅凭位置无法区分相同副本", zh)
        self.assertEqual(result, self.compare_reviews(a, b)[1])
        self.assertIn("0 fewer, 1 more", self.compare_reviews(b, a, "--summary", "en-US")[2])

    def test_review_diff_counts_distinct_and_repeated_replacements_separately(self):
        a = self.review_folder("held", [self.undo, self.later])
        b = self.review_folder("save", [self.later, self.later])
        for first, second, expected in [(a, b, "only in A: 1, only in B: 0"),
                                        (b, a, "only in A: 0, only in B: 1")]:
            code, result, summary = self.compare_reviews(first, second, "--summary", "en-US")
            self.assertEqual((code, result["report"]["relation"]), (2, "CHANGED"))
            self.assertIn("1 fewer, 1 more", summary)
            self.assertIn(expected, summary)
            self.assertIn("Manual review still required for", summary)
        self.assertIn("A (1) #1 · B (0) —", self.compare_reviews(a, b, "--summary", "zh-CN")[2])

    def test_review_diff_counts_only_supplements_even_when_identical_to_the_handoff(self):
        self.args = self.base(self.good)
        a = self.review_folder("base", [self.good, self.good])
        b = self.review_folder("extra", [self.good, self.good, self.later])
        for other, more in [(a, 0), (b, 1)]:
            code, result, summary = self.compare_reviews(a, other, "--summary", "en-US")
            self.assertEqual(code, 0)
            self.assertIn(f"0 fewer, {more} more", summary)
            self.assertIn("A (2) #1, #2 · B (2) #1, #2", summary)
            self.assertNotIn("A (3) #0", summary)
            self.assertEqual(result["report"]["before"]["rows"][1]["duplicateOf"], 0)

    def test_review_diff_reordering_keeps_counts_and_exposes_both_sets_of_positions(self):
        a = self.review_folder("first", [self.good, self.later])
        b = self.review_folder("second", [self.later, self.good])
        code, _, summary = self.compare_reviews(a, b, "--summary", "zh-CN")
        self.assertEqual(code, 2)
        self.assertIn("2 个位置不同。按指纹统计补件，B 比 A 少 0 次，多 0 次", summary)
        self.assertIn("A (1) #1 · B (1) #2", summary)
        self.assertIn("A (1) #2 · B (1) #1", summary)

    def test_review_diff_explains_a_hold_between_confirmed_sets_and_omits_unverified_counts(self):
        a = self.review_folder("saved", [self.good, self.later])
        b = self.review_folder("same final", [self.later])
        code, result, zh = self.compare_reviews(a, b, "--summary", "zh-CN")
        self.assertEqual((code, result["report"]["relation"]), (2, "REMOVED"))
        self.assertIn("两组各自已有结论", zh)
        self.assertIn("暂停写入", zh)
        for bad_pin, code in [("b"*64, 2), ("bad", 3)]:
            actual, missing, text = self.compare_reviews(a, (bad_pin, b[1]), "--summary", "zh-CN")
            self.assertEqual(actual, code)
            self.assertNotIn("report", missing)
            self.assertNotIn("按指纹统计", text)

    def test_review_diff_never_clears_a_hold_for_an_append_or_equal_sequence(self):
        a = self.review_folder("earlier", [self.undo, self.good])
        b = self.review_folder("later", [self.undo, self.good, self.later])
        for other, relation in ((a, "SAME"), (b, "APPENDED")):
            code, result, _ = self.compare_reviews(a, other)
            self.assertEqual((code, result["report"]["relation"]), (2, relation))
            self.assertEqual(result["report"]["before"]["issues"][0]["against"], 1)

    def test_review_diff_needs_both_originals_and_rejects_a_rehashed_claim(self):
        a = self.review_folder("a", [self.good])
        b = self.review_folder("b", [self.good, self.later])
        for left, right, side in ((("0"*64, a[1]), b, "before"), (a, (a[0], b[1]), "after")):
            code, result, _ = self.compare_reviews(left, right)
            self.assertEqual((code, result["side"], result["status"]), (2, side, "INCOMPLETE"))
            self.assertNotIn("report", result)
        file = b[1] / "0.data"
        record = json.loads(file.read_bytes())
        record["rows"][1]["currentVersion"] = "6"
        forged = write_json(file, record)
        code, result, _ = self.compare_reviews(a, (forged, b[1]))
        self.assertEqual((code, result["reason"], result["side"]), (3, "RECORD_RECOMPUTATION_MISMATCH", "after"))
        self.assertNotIn("report", result)
        self.args = self.base(self.good)
        other = self.review_folder("different note", [self.good])
        self.assertEqual(self.compare_reviews(a, other)[1]["reason"], "MISSING_ANCHORS")

    def test_review_diff_recomputes_the_exact_saved_report_even_after_rehashing(self):
        a = self.review_folder("original", [self.undo, self.good])
        b = self.review_folder("new", [self.good, self.good])
        out = self.folder / "comparison.json"
        code, saved, _ = self.compare_reviews(a, b, "--save-report", str(out))
        self.assertEqual((code, saved["reportAction"]), (2, "SAVED"))
        raw = out.read_bytes()
        pin = sha256(raw).hexdigest()
        self.assertEqual(pin, saved["reportSha256"])
        check = ("--check-report", str(out), pin.upper())
        code, verified, summary = self.compare_reviews(a, b, *check, "--summary", "en-US")
        self.assertEqual((code, verified), (2, saved | {"reportAction": "MATCHED"}))
        self.assertIn("Pause writes", summary)
        self.assertEqual(self.compare_reviews(b, a, *check)[1]["reason"], "REPORT_RECOMPUTATION_MISMATCH")
        for altered in (raw + b" ", raw.replace(b'"firstDifference":1', b'"firstDifference":true'),
                        raw.replace(b"NEEDS_REVIEW", b"CONSISTENT")):
            self.assertNotEqual(raw, altered)
            out.write_bytes(altered)
            with patch.object(review_diff, "compare_folders", side_effect=AssertionError):
                self.assertEqual(self.compare_reviews(a, b, *check)[1]["reason"], "REPORT_FILE_DIGEST_MISMATCH")
            updated = sha256(altered).hexdigest()
            code, rejected, _ = self.compare_reviews(a, b, "--check-report", str(out), updated)
            self.assertEqual((code, rejected["reason"]), (3, "REPORT_RECOMPUTATION_MISMATCH"))
            self.assertNotIn("report", rejected)

    def test_receive_summary_explains_flat_folder_and_locates_bad_comparison_side(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.later])
        (b[1] / "nested").mkdir()
        for locale, hint in (("zh-CN", "单层目录"), ("en-US", "flat folder")):
            code, result, message = self.receive_files([b[0], self.args[4]], [], "--folder", str(b[1]),
                                                      "--summary", locale)
            self.assertEqual((code, result), (3, {"status": "REJECTED", "reason": "INVALID_FOLDER_ENTRY"}))
            self.assertIn(hint, message)
            self.assertIn("--folder", message)
            for left, right, side in ((a, b, "B"), (b, a, "A")):
                status, rejection, summary = self.compare_reviews(left, right, "--summary", locale)
                self.assertEqual((status, rejection), (code, result))
                self.assertIn(side + " INVALID_FOLDER_ENTRY", summary)
                self.assertIn(hint, summary)
                self.assertIn("difference.json", summary)
                self.assertNotIn(str(self.folder), summary)

    def test_review_diff_summary_names_unlisted_and_duplicate_files_without_path_or_control_text(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.good, self.later])
        (b[1] / "z-copy").write_bytes((b[1] / "2.data").read_bytes())
        (b[1] / "x\u202e.json").write_bytes(b"unlisted")
        (b[1] / "large").write_bytes(b"x" * (save_followup.MAX_ARTIFACT_BYTES + 1))
        plain = self.compare_reviews(a, b)
        self.assertEqual((plain[0], plain[1]["side"], plain[2]), (2, "after", ""))
        for locale, hint in (("zh-CN", "副本过多"), ("en-US", "Too many copies")):
            code, result, summary = self.compare_reviews(a, b, "--summary", locale)
            self.assertEqual((code, result), plain[:2])
            self.assertNotIn("name", result["unexpected"][0])
            self.assertIn(hint, summary)
            for item in ('"z-copy" · EXTRA_COPY', '"large" · FILE_TOO_LARGE', r'"x\u202e.json" · FILE_NOT_LISTED'):
                self.assertIn(item, summary)
            self.assertNotIn(str(self.folder), summary)
            self.assertNotIn("\u202e", summary)

    def test_review_diff_summary_keeps_missing_slots_and_stops_at_unverified_anchors(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.later, self.later])
        missing = sha256((b[1] / "3.data").read_bytes()).hexdigest()
        (b[1] / "3.data").write_bytes(b"other")
        (b[1] / "4.data").unlink()
        code, result, summary = self.compare_reviews(a, b, "--summary", "zh-CN")
        self.assertEqual((code, result["reason"]), (2, "INCOMPLETE_FILES"))
        for slot in (1, 2):
            self.assertIn(f"缺少 补件 #{slot} · {missing}", summary)
        self.assertIn('"3.data" · FILE_NOT_LISTED', summary)
        _, result, summary = self.compare_reviews((a[0], b[1]), (b[0], a[1]), "--summary", "zh-CN")
        self.assertEqual(result["reason"], "MISSING_ANCHORS")
        self.assertIn("--before", summary)
        self.assertNotIn(missing, summary)
        self.assertNotIn("反向", summary)

    def test_review_diff_summary_proves_reversal_only_from_complete_canonical_bytes(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.good, self.later])
        out = self.folder / "difference.json"
        _, saved, _ = self.compare_reviews(a, b, "--save-report", str(out))
        raw = out.read_bytes()
        check = ("--check-report", str(out), saved["reportSha256"])
        for locale, hint in (("zh-CN", "反向重算"), ("en-US", "reverse order")):
            with patch.object(review_diff, "receive", wraps=review_diff.receive) as receive:
                code, result, message = self.compare_reviews(b, a, *check, "--summary", locale)
                self.assertEqual(receive.call_count, 2)
            self.assertEqual((code, result), (3, {"status": "REJECTED", "reason": "REPORT_RECOMPUTATION_MISMATCH"}))
            self.assertIn(hint, message)
            self.assertIn("--after", message)
            self.assertNotIn(hint, self.compare_reviews(a, a, *check, "--summary", locale)[2])
            self.assertEqual(out.read_bytes(), raw)
        out.write_bytes(raw + b" ")
        code, result, message = self.compare_reviews(b, a, "--check-report", str(out),
                                                     sha256(out.read_bytes()).hexdigest(), "--summary", "zh-CN")
        self.assertEqual((code, result["reason"]), (3, "REPORT_RECOMPUTATION_MISMATCH"))
        self.assertNotIn("反向", message)
        self.assertIn("报告来源", message)

    def test_review_diff_summary_stops_before_folders_for_unavailable_or_wrong_report(self):
        a = self.review_folder("left", [self.good])
        b = self.review_folder("right", [self.later])
        for path, reason, hint in ((self.folder / "absent", "REPORT_UNAVAILABLE", "Cannot read"),
                                   (self.intent_file, "REPORT_FILE_DIGEST_MISMATCH", "independently")):
            with patch.object(review_diff, "compare_folders", side_effect=AssertionError):
                code, result, message = self.compare_reviews(a, b, "--check-report", str(path), "0"*64,
                                                             "--summary", "en-US")
            self.assertEqual((code, result), (3, {"status": "REJECTED", "reason": reason}))
            self.assertIn(hint, message)
            self.assertNotIn("reverse order", message)
            self.assertNotIn(str(path), message)

    def test_review_diff_preserves_input_folders_and_rechecks_missing_material(self):
        a = self.review_folder("first", [self.good])
        b = self.review_folder("second", [self.good, self.later])
        out = self.folder / "new.json"
        for _, folder in (a, b):
            invalid = folder / out.name
            code, rejected, _ = self.compare_reviews(a, b, "--save-report", str(invalid))
            self.assertEqual((code, rejected["reason"]), (3, "OUTPUT_IN_RECEIVE_FOLDER"))
            self.assertFalse(invalid.exists())
        code, saved, _ = self.compare_reviews(a, b, "--save-report", str(out))
        self.assertEqual((code, saved["report"]["relation"]), (0, "APPENDED"))
        raw = out.read_bytes()
        self.assertEqual(self.compare_reviews(b, a, "--save-report", str(out))[1]["reason"], "REPORT_ALREADY_EXISTS")
        (a[1] / "3.data").rename(self.folder / "retained")
        code, incomplete, _ = self.compare_reviews(a, b, "--check-report", str(out), saved["reportSha256"])
        self.assertEqual((code, incomplete["side"], incomplete["status"]), (2, "before", "INCOMPLETE"))
        self.assertNotIn("reportAction", incomplete)
        self.assertEqual(raw, out.read_bytes())

    def test_review_diff_rechecks_the_first_directory_after_reading_the_second(self):
        a = self.review_folder("a", [self.good])
        b = self.review_folder("b", [self.later])
        original = review_diff.receive
        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            if args[0] == b[0]:
                (a[1] / "added").write_bytes(b"new")
            return result
        with patch.object(review_diff, "receive", side_effect=change):
            code, result, _ = self.compare_reviews(a, b)
        self.assertEqual((code, result["reason"]), (3, "RECEIVE_FOLDER_CHANGED"))
        self.assertNotIn("report", result)

    def test_review_diff_upload_uses_both_selections_and_never_opens_a_local_path(self):
        a = self.review_folder("held", [self.good, self.undo])
        b = self.review_folder("updated", [self.good, self.later])
        expected = self.compare_reviews(a, b)[1]
        def selection(pair):
            return dict(recordSha256=pair[0], files=[uploaded(p.read_bytes())["bytes"] for p in pair[1].iterdir()])
        first, second = selection(a), selection(b)
        def check(after, **extra):
            form = dict(compare=dict(handoffSha256=self.args[4], before=first, after=after), **extra)
            return verify_upload(json.dumps(form).encode())
        with patch.object(Path, "open", side_effect=AssertionError):
            self.assertEqual(check(second), expected)
            for files in (second["files"][1:], [*second["files"], str(self.intent_file)]):
                result = check(second | {"files": files})
                self.assertEqual((result["status"], result["side"]), ("INCOMPLETE", "after"))
                self.assertNotIn("report", result)
            for changed in ({"folder": str(b[1])}, {"files": "path"}, {"files": [""] * 17},
                            {"recordSha256": None}):
                self.assertEqual(check(second | changed)["status"], "REJECTED")
            self.assertEqual(check(second, receive=first)["status"], "REJECTED")

    def test_review_diff_upload_handles_eight_conflicting_readbacks_per_side_within_limit(self):
        a = self.review_folder("full", [self.good, self.undo] * 4)
        b = self.review_folder("other", [self.undo, self.good] * 4)
        def selection(pair):
            return dict(recordSha256=pair[0], files=[uploaded(p.read_bytes())["bytes"] for p in pair[1].iterdir()])
        form = dict(compare=dict(handoffSha256=self.args[4], before=selection(a), after=selection(b)))
        result = verify_upload(json.dumps(form).encode())
        self.assertEqual(result["report"]["relation"], "REORDERED")
        self.assertLess(len(json.dumps(result, sort_keys=True).encode()) + 1, 16 * 1024)

    def test_receive_upload_appends_only_pinned_bytes_and_rechecks_the_old_record(self):
        pins, files = self.reception([self.good])
        late, pin = self.pair(self.undo)
        entry = uploaded(late.read_bytes())
        originals = [uploaded(p.read_bytes())["bytes"] for p in files]
        def check(extra, selected=originals):
            return verify_upload(json.dumps(dict(receive=dict(recordSha256=pins[0],
                handoffSha256=pins[1], files=selected, append=extra))).encode())
        expected = self.receive_files(pins, files, "--append-snapshot", str(late), pin)[1]
        with patch.object(Path, "open", side_effect=AssertionError):
            self.assertEqual(check(entry), expected)
            self.assertEqual(check(entry, originals[:-1])["recordAction"], "INCOMPLETE")
            for extra in (None, entry | {"path": str(late)}, entry | {"bytes": str(late)},
                          entry | {"sha256": []}, entry | {"sha256": "0"*64}):
                rejected = check(extra)
                self.assertEqual(rejected["status"], "REJECTED")
                self.assertNotIn("record", rejected)

    def test_single_save_cli_refuses_silent_replacement_of_a_snapshot_or_pin(self):
        for flag in ("--additional-snapshot", "--additional-snapshot-sha256", "--snapshot", "--handoff"):
            with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as failure:
                main([*self.args, flag, "first", flag, "last"], investigate=True)
            self.assertEqual(failure.exception.code, 2)
            self.assertIn("--follow-up", err.getvalue())


class ConfigReviewPracticeTests(unittest.TestCase):
    def setUp(self):
        from integrations.config_center import review_practice
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(review_practice, "ROOT", self.root))
        self.practice = review_practice.main
        self.output = self.root / ".local" / "two reviews"
        self.kit = self.root / "web/src/features/effectwitness/seriesPractice.json"
        self.kit.parent.mkdir(parents=True)
        self.kit.write_bytes((Path(__file__).resolve().parents[1] / "web/src/features/effectwitness/seriesPractice.json").read_bytes())

    def exercise(self, mode="--run", code=2, *, path=None, locale="zh-CN"):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            result = self.practice([mode, str(path or self.output), "--summary", locale])
        self.assertEqual(result, code, err.getvalue())
        data = json.loads(out.getvalue())
        if code == 3:
            self.assertEqual(data["status"], "REJECTED")
            self.assertNotIn("report", data)
            self.assertNotIn("MATCHED", err.getvalue())
        return data, err.getvalue()

    def contents(self, folder):
        return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}

    def test_config_practice_recomputes_the_only_different_snapshot_and_finds_a_repeated_success(self):
        actual, zh = self.exercise()
        self.assertEqual((actual["status"], actual["reportAction"]), ("NEEDS_REVIEW", "SAVED"))
        self.assertEqual(actual["reportSha256"], "3da42c8948fb79e80af7435fb98509118370b306e9bd7724f559c7fc5b2e3247")
        report = actual["report"]
        self.assertEqual((report["requestNumber"], report["differentSlots"]), ("CHECKOUT-71", [1]))
        before, after = report["before"], report["after"]
        self.assertEqual((before["reason"], after["status"]), ("CONTRADICTORY_EVIDENCE", "CONFIRMED_COMMITTED"))
        self.assertEqual(before["rows"][-1]["snapshotSha256"], after["rows"][-1]["snapshotSha256"])
        self.assertEqual(after["rows"][-1]["duplicateOf"], 1)
        items = self.contents(self.output)
        self.assertEqual(len(items), 10)
        self.assertEqual(items["A/follow-up-2.json"], items["B/follow-up-1.json"])
        self.assertEqual(sha256(items["difference.json"]).hexdigest(), actual["reportSha256"])
        checked, en = self.exercise("--verify", locale="en-US")
        self.assertEqual(checked, actual | {"reportAction": "MATCHED"})
        for msg in (zh, en):
            for pin in (actual["reportSha256"], before["recordSha256"], after["recordSha256"], report["handoffSha256"]):
                self.assertIn(pin, msg)
        self.assertIn("暂停", zh)
        self.assertIn("Pause", en)
        second = self.output.with_name("again")
        self.exercise(path=second)
        self.assertEqual(self.contents(second), items)
        for side, group in (("A", before), ("B", after)):
            replay = save_followup.receive_folder(group["recordSha256"], report["handoffSha256"], self.output / side)
            self.assertEqual((replay["recordAction"], replay["status"]), ("MATCHED", group["status"]))

    def test_config_practice_never_repairs_tampering_or_accepts_substituted_reviews(self):
        self.exercise()
        original = self.contents(self.output)
        for name in ("difference.json", "A/follow-up-1.json", "B/record.json"):
            member = self.output / name
            member.write_bytes(original[name] + b" ")
            self.exercise("--verify", 3)
            self.assertEqual(member.read_bytes(), original[name] + b" ")
            member.unlink()
            self.exercise("--verify", 3)
            self.assertFalse(member.exists())
            member.write_bytes(original[name])
        for directory in (self.output, self.output / "A", self.output / "B"):
            extra = directory / "extra"
            extra.mkdir()
            self.exercise("--verify", 3)
            extra.rmdir()
        a = self.output / "A"
        a.rename(self.output.with_name("kept"))
        a.mkdir()
        for f in (self.output / "B").iterdir():
            (a / f.name).write_bytes(f.read_bytes())
        self.exercise("--verify", 3)

    def test_config_practice_stops_on_shared_files_and_changes_during_recheck(self):
        from integrations.config_center import review_practice
        self.exercise()
        report = self.output / "difference.json"
        first = report.read_bytes()
        link = self.output.parent / "another-report"
        link.hardlink_to(report)
        self.exercise("--verify", 3)
        self.assertEqual(link.read_bytes(), first)
        link.unlink()
        reader = review_practice.read_saved_file

        def change_after_read(path, maximum):
            content = reader(path, maximum)
            if path == report:
                report.write_bytes(content + b" ")
            return content

        with patch.object(review_practice, "read_saved_file", change_after_read):
            response, _ = self.exercise("--verify", 3)
            self.assertEqual(response["reason"], "RECEIVE_FOLDER_CHANGED")
        self.assertEqual(report.read_bytes(), first + b" ")

    def test_config_practice_rejects_wrong_locations_changed_exercise_and_reuse(self):
        self.exercise("--verify", 3)
        self.assertFalse(self.output.parent.exists())
        self.exercise(code=3, path=self.root / "other")
        self.assertFalse((self.root / "other").exists())
        self.exercise()
        first = self.contents(self.output)
        self.exercise(code=3)
        self.exercise("--verify", 3, path=self.output / "A")
        self.kit.write_bytes(self.kit.read_bytes().replace(b"CHECKOUT-71", b"CHECKOUT-72", 1))
        new = self.output.with_name("fresh")
        self.exercise(code=3, path=new)
        self.exercise("--verify", 3)
        self.assertFalse(new.exists())
        self.assertEqual(self.contents(self.output), first)


class ConfigCenterMCPHandoffTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(__file__).resolve().parents[1] / ".local" / "rpf-263"
        scratch.mkdir(parents=True, exist_ok=True)
        self.folder = Path(self.enterContext(TemporaryDirectory(dir=scratch)))
        self.handoff_file = self.folder / "handoff.txt"
        self.intent_file = self.folder / "intent.json"
        self.snapshot_file = self.folder / "snapshot.json"
        self.intent, self.snapshot = mysql_observations()
        self.request = "save.7"
        for evidence in (self.intent, self.snapshot):
            evidence["operation"]["number"] = self.request
        self.snapshot["current"] = state(2**53 + 1, "3")
        self.intent_pin = write_json(self.intent_file, self.intent)
        self.snapshot_pin = write_json(self.snapshot_file, self.snapshot)
        self.note = verified_handoff(inspect_save(self.intent, self.snapshot), 1, self.intent_pin, self.snapshot_pin)
        self.anchor = self.write_note(self.note)

    def write_note(self, note):
        raw = (handoff_text(note) + "\n").encode("ascii")
        self.handoff_file.write_bytes(raw)
        return sha256(raw).hexdigest()

    def inspect(self, *, request=None, selected=None, anchor=None, additional_pin=None):
        with (patch("socket.socket", side_effect=AssertionError("offline handoff")),
              patch("sqlite3.connect", side_effect=AssertionError("saved evidence only")),
              patch("subprocess.Popen", side_effect=AssertionError("saved evidence only"))):
            return config_save.inspect(self.folder, selected or self.request, request or self.request,
                                       anchor or self.anchor, additional_snapshot_sha256=additional_pin)

    def test_mcp_recomputes_the_handoff_and_keeps_exact_versions(self):
        before = {file.name: (file.read_bytes(), file.stat().st_mtime_ns) for file in self.folder.iterdir()}
        result = self.inspect()
        self.assertEqual(result, self.note | {"handoffSha256": self.anchor, "handoffVerification": "VERIFIED_ANCHORED",
                                             "next": "REVIEW_SAVED_EVIDENCE"})
        self.assertEqual((result["status"], result["originalVersion"], result["currentVersion"]),
                         ("CONFIRMED_COMMITTED", "2", "9007199254740993"))
        self.assertEqual(before, {file.name: (file.read_bytes(), file.stat().st_mtime_ns) for file in self.folder.iterdir()})

    def test_mcp_needs_review_without_a_registered_snapshot(self):
        note = verified_handoff(inspect_save(self.intent), 1, self.intent_pin, None)
        self.anchor = self.write_note(note)
        with patch.object(config_save, "read_saved_file", wraps=config_save.read_saved_file) as read:
            result = self.inspect()
        self.assertEqual([call.args[0].name for call in read.call_args_list], ["handoff.txt", "intent.json"])
        self.assertEqual((result["handoffVerification"], result["status"], result["reason"], result["next"]),
                         ("VERIFIED_ANCHORED", "NEEDS_REVIEW", "READBACK_UNAVAILABLE", "MANUAL_REVIEW_NO_REPLAY"))
        self.assertIsNone(result["snapshotSha256"])

    def test_mcp_rejects_wrong_requests_before_opening_their_originals(self):
        with patch.object(config_save, "read_saved_file") as read:
            result = self.inspect(request="other.request", additional_pin=self.snapshot_pin)
            read.assert_not_called()
        self.assertEqual(result, {"status": "REQUEST_NOT_AVAILABLE", "next": "MANUAL_REVIEW_NO_REPLAY"})
        with patch.object(config_save, "read_saved_file", wraps=config_save.read_saved_file) as read:
            self.assertEqual(self.inspect(request="other.request", selected="other.request"), result)
            self.assertEqual([call.args[0].name for call in read.call_args_list], ["handoff.txt"])
        wrong_intent = self.intent | {"operation": self.intent["operation"] | {"number": "another"}}
        wrong_pin = write_json(self.intent_file, wrong_intent)
        self.assertEqual(self.inspect(anchor=self.write_note(self.note | {"intentSha256": wrong_pin}))["reason"],
                         "REQUEST_NUMBER_MISMATCH")

    def test_mcp_rejects_changed_handoff_and_recomputes_even_with_new_pin(self):
        changed = self.write_note(self.note | {"originalVersion": "1"})
        result = self.inspect()
        self.assertEqual((result["status"], result["reason"]), ("REJECTED", "HANDOFF_DIGEST_MISMATCH"))
        result = self.inspect(anchor=changed)
        self.assertEqual((result["status"], result["reason"], result["next"]),
                         ("REJECTED", "HANDOFF_RESULT_MISMATCH", "MANUAL_REVIEW_NO_REPLAY"))
        self.assertNotIn("originalVersion", result)

    def test_mcp_refuses_replaced_or_missing_registered_snapshot(self):
        write_json(self.snapshot_file, self.snapshot | {"current": state(3, "4")})
        self.assertEqual(self.inspect()["reason"], "FILE_DIGEST_MISMATCH")
        self.snapshot_file.unlink()
        result = self.inspect()
        self.assertEqual((result["status"], result["reason"], result["next"]),
                         ("REJECTED", "HANDOFF_SNAPSHOT_UNAVAILABLE", "MANUAL_REVIEW_NO_REPLAY"))

    def test_mcp_rejects_snapshot_from_another_database_or_operation(self):
        cases = (("target", {"database": "rpf_fixture_another"}, "TARGET_MISMATCH"),
                 ("operation", {"number": "other.request"}, "ORIGINAL_REQUEST_MISMATCH"))
        for field, values, reason in cases:
            with self.subTest(field=field):
                wrong = self.snapshot | {field: self.snapshot[field] | values}
                pin = write_json(self.snapshot_file, wrong)
                anchor = self.write_note(self.note | {"snapshotSha256": pin})
                result = self.inspect(anchor=anchor)
                self.assertEqual((result["status"], result["reason"], result["handoffVerification"], result["next"]),
                                 ("NEEDS_REVIEW", reason, "REJECTED", "MANUAL_REVIEW_NO_REPLAY"))

    def test_mcp_rejects_linked_original_even_with_correct_digest(self):
        retained = self.intent_file.replace(self.folder / "linked-input.json")
        try:
            os.link(retained, self.intent_file)
        except OSError:
            self.skipTest("hard links unavailable on this filesystem")
        self.assertEqual(self.inspect()["reason"], "ORIGINAL_INTENT_UNAVAILABLE")

    def test_mcp_compares_pinned_additional_snapshot_without_original_readback(self):
        original = verified_handoff(inspect_save(self.intent), 1, self.intent_pin, None)
        self.anchor = self.write_note(original)
        additional = self.folder / "additional-snapshot.json"
        pin = write_json(additional, self.snapshot)
        result = self.inspect(additional_pin=pin)
        self.assertTrue(result["comparable"])
        self.assertEqual(result["original"], original)
        self.assertEqual(result["additional"], self.note)
        self.assertEqual((result["status"], result["originalVersion"], result["currentVersion"]),
                         ("CONFIRMED_COMMITTED", "2", "9007199254740993"))
        self.assertEqual((result["handoffSha256"], result["handoffVerification"]), (self.anchor, "VERIFIED_ANCHORED"))

    def test_mcp_keeps_original_when_registered_supplement_is_missing_or_replaced(self):
        extra = self.folder / "additional-snapshot.json"
        pin = write_json(extra, self.snapshot | {"current": state(2**53 + 2, "4")})
        result = self.inspect(additional_pin=pin)
        self.assertEqual((result["original"]["currentVersion"], result["additional"]["currentVersion"]),
                         ("9007199254740993", "9007199254740994"))
        write_json(extra, self.snapshot)
        for reason in ("FILE_DIGEST_MISMATCH", "READBACK_UNAVAILABLE"):
            result = self.inspect(additional_pin=pin)
            self.assertFalse(result["comparable"])
            self.assertEqual(result["original"], self.note)
            self.assertEqual(result["additional"]["reason"], reason)
            self.assertEqual(result["next"], "MANUAL_REVIEW_NO_REPLAY")
            extra.unlink(missing_ok=True)

    def test_mcp_rejects_additional_snapshot_from_another_target_or_request(self):
        extra = self.folder / "additional-snapshot.json"
        for field, values, reason in (("target", {"database": "rpf_fixture_another"}, "TARGET_MISMATCH"),
                                      ("operation", {"number": "other.request"}, "ORIGINAL_REQUEST_MISMATCH")):
            with self.subTest(field=field):
                pin = write_json(extra, self.snapshot | {field: self.snapshot[field] | values})
                result = self.inspect(additional_pin=pin)
                self.assertFalse(result["comparable"])
                self.assertEqual(result["original"], self.note)
                self.assertEqual(result["additional"], {"status": "NEEDS_REVIEW", "reason": reason})


class ConfigSavePreparationTests(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parents[1] / ".local" / "rpf-264"
        base.mkdir(parents=True, exist_ok=True)
        self.checkout = Path(self.enterContext(TemporaryDirectory(dir=base)))
        inputs = self.checkout / "original files"
        inputs.mkdir()
        self.scope = "test-handoff"
        self.prepared = self.checkout / ".local" / self.scope / "jiuwenswarm"
        self.intent_file = inputs / "原意图.json"
        self.snapshot_file = inputs / "received snapshot.json"
        self.note_file = inputs / "saved handoff.txt"
        self.intent, self.snapshot = mysql_observations()
        self.intent_pin = write_json(self.intent_file, self.intent)
        self.snapshot_pin = write_json(self.snapshot_file, self.snapshot)
        self.note = verified_handoff(inspect_save(self.intent, self.snapshot), 1, self.intent_pin, self.snapshot_pin)
        self.anchor = self.write_note(self.note)

    def write_note(self, note):
        raw = (handoff_text(note).replace("\n", "\r\n") + "\r\n").encode("utf-8-sig")
        self.note_file.write_bytes(raw)
        return sha256(raw).hexdigest()

    def call(self, *, anchor=None, snapshot=True, scope=None, additional=None, additional_pin=None, save_entry=False):
        out, errors = StringIO(), StringIO()
        args = [str(self.note_file), str(self.intent_file), "--handoff-sha256", anchor or self.anchor,
                "--scope", scope or self.scope]
        if snapshot:
            args += ["--snapshot", str(self.snapshot_file)]
        if additional is not None:
            args += ["--additional-snapshot", str(additional)]
        if additional_pin is not None:
            args += ["--additional-snapshot-sha256", additional_pin]
        if save_entry:
            args.append("--save-entry")
        with (patch.object(prepare_config_save, "ROOT", self.checkout),
              patch("socket.socket", side_effect=AssertionError("configuration preparation is offline")),
              patch("sqlite3.connect", side_effect=AssertionError("configuration preparation uses saved files")),
              redirect_stdout(out), redirect_stderr(errors)):
            code = prepare_config_save.main(args)
        return code, out.getvalue(), errors.getvalue()

    def assert_rejected(self, reason, **args):
        code, output, stderr = self.call(**args)
        self.assertEqual((code, output, json.loads(stderr)), (3, "", {"status": "REJECTED", "reason": reason}))

    def test_prepare_copies_exact_verified_files_and_uses_the_note_request(self):
        paths = {"handoff.txt": self.note_file, "intent.json": self.intent_file, "snapshot.json": self.snapshot_file}
        originals = {role: (path.read_bytes(), path.stat().st_mtime_ns) for role, path in paths.items()}
        code, output, error = self.call(anchor=self.anchor.upper())
        self.assertEqual((code, error), (0, ""))
        entry = json.loads(output)
        owner = Path(entry["cwd"])
        self.assertEqual(owner.parent, self.prepared)
        self.assertEqual((entry["command"], entry["transport"], entry["enabled"]), (sys.executable, "stdio", True))
        self.assertEqual(entry["args"], ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--request-id=original",
                                         "--config-handoff-sha256", self.anchor])
        self.assertEqual({entry["env"][key] for key in OWNER_ENV_KEYS}, {str(owner)})
        self.assertFalse((owner / "entry.json").exists())
        for role, (raw, mtime) in originals.items():
            self.assertEqual((owner / role).read_bytes(), raw)
            self.assertEqual((paths[role].read_bytes(), paths[role].stat().st_mtime_ns), (raw, mtime))

    def test_prepare_copies_original_and_additional_snapshots_with_separate_pins(self):
        additional = self.snapshot_file.with_name("supplement with spaces.json")
        pin = write_json(additional, self.snapshot | {"current": state(3, "3")})
        code, output, error = self.call(additional=additional, additional_pin=pin.upper(), save_entry=True)
        self.assertEqual((code, error), (0, ""))
        entry = json.loads(output)
        owner = Path(entry["cwd"])
        self.assertEqual(entry["args"][-4:], ["--config-handoff-sha256", self.anchor,
                                              "--config-additional-snapshot-sha256", pin])
        self.assertEqual(json.loads((owner / "entry.json").read_bytes()), entry)
        self.assertEqual((owner / "handoff.txt").read_bytes(), self.note_file.read_bytes())
        self.assertEqual((owner / "snapshot.json").read_bytes(), self.snapshot_file.read_bytes())
        self.assertEqual((owner / "additional-snapshot.json").read_bytes(), additional.read_bytes())

    def test_prepare_refuses_unanchored_or_nonmatching_additional_snapshot(self):
        additional = self.snapshot_file.with_name("supplement.json")
        wrong = self.snapshot | {"operation": self.snapshot["operation"] | {"number": "another"}}
        pin = write_json(additional, wrong)
        self.assert_rejected("ADDITIONAL_SNAPSHOT_AND_SHA256_REQUIRED", additional=additional)
        self.assert_rejected("ADDITIONAL_SNAPSHOT_AND_SHA256_REQUIRED", additional_pin=pin)
        self.assert_rejected("FILE_DIGEST_MISMATCH", additional=additional, additional_pin="0" * 64)
        self.assert_rejected("ORIGINAL_REQUEST_MISMATCH", additional=additional, additional_pin=pin)
        anchor = self.write_note(self.note | {"currentVersion": "9"})
        with patch.object(prepare_config_save, "recheck_additional_snapshot") as check:
            self.assert_rejected("HANDOFF_RESULT_MISMATCH", anchor=anchor, additional=additional, additional_pin=pin)
            check.assert_not_called()
        self.assertFalse(self.prepared.exists())

    def test_prepare_uses_a_new_directory_for_supplements_and_other_requests(self):
        incomplete = verified_handoff(inspect_save(self.intent), 1, self.intent_pin, None)
        code, output, _ = self.call(anchor=self.write_note(incomplete), snapshot=False)
        self.assertEqual(code, 0)
        first = json.loads(output)
        first_owner = Path(first["cwd"])
        before = {item.name: item.read_bytes() for item in first_owner.iterdir()}
        self.assertEqual(set(before), {"handoff.txt", "intent.json"})
        code, output, _ = self.call(anchor=self.write_note(self.note))
        self.assertEqual(code, 0)
        second = json.loads(output)
        new_number = "-another.request"
        for evidence in (self.intent, self.snapshot):
            evidence["operation"]["number"] = new_number
        changed_intent = write_json(self.intent_file, self.intent)
        changed_snapshot = write_json(self.snapshot_file, self.snapshot)
        other = verified_handoff(inspect_save(self.intent, self.snapshot), 1, changed_intent, changed_snapshot)
        code, output, _ = self.call(anchor=self.write_note(other))
        self.assertEqual(code, 0)
        third = json.loads(output)
        self.assertEqual(len({first["cwd"], second["cwd"], third["cwd"]}), 3)
        self.assertIn("--request-id=" + new_number, third["args"])
        self.assertEqual(before, {item.name: item.read_bytes() for item in first_owner.iterdir()})
        self.assertIn("--request-id=original", second["args"])

    def test_prepare_refuses_missing_unlisted_or_mixed_snapshots_before_creating_an_entry(self):
        self.assert_rejected("HANDOFF_SNAPSHOT_REQUIRED", snapshot=False)
        incomplete = verified_handoff(inspect_save(self.intent), 1, self.intent_pin, None)
        self.assert_rejected("HANDOFF_SNAPSHOT_UNEXPECTED", anchor=self.write_note(incomplete))
        self.anchor = self.write_note(self.note)
        wrong = self.snapshot | {"operation": self.snapshot["operation"] | {"number": "another"}}
        changed = write_json(self.snapshot_file, wrong)
        self.assert_rejected("FILE_DIGEST_MISMATCH")
        self.assert_rejected("ORIGINAL_REQUEST_MISMATCH", anchor=self.write_note(self.note | {"snapshotSha256": changed}))
        self.assertFalse(self.prepared.exists())

    def test_prepare_needs_the_trusted_digest_and_recomputes_the_declared_result(self):
        self.assert_rejected("INVALID_HANDOFF_SHA256", anchor="missing-anchor")
        changed = self.write_note(self.note | {"originalVersion": "1"})
        self.assert_rejected("HANDOFF_DIGEST_MISMATCH")
        self.assert_rejected("HANDOFF_RESULT_MISMATCH", anchor=changed)
        self.assertFalse(self.prepared.exists())

    def test_prepare_refuses_out_of_scope_and_non_directory_output_locations(self):
        self.assert_rejected("INVALID_MCP_SCOPE", scope="../elsewhere")
        self.assertFalse((self.checkout / ".local").exists())
        self.prepared.parent.mkdir(parents=True)
        self.prepared.write_bytes(b"existing operator file")
        self.assert_rejected("MCP_PREPARATION_FAILED")
        self.assertEqual(self.prepared.read_bytes(), b"existing operator file")

    def test_prepare_cleans_the_incomplete_directory_without_disturbing_previous_entries(self):
        code, output, _ = self.call()
        self.assertEqual(code, 0)
        existing = Path(json.loads(output)["cwd"])
        retained = {item.name: item.read_bytes() for item in existing.iterdir()}
        opened = Path.open

        def write_failure(path, mode="r", *args, **kwargs):
            if mode == "xb" and path.name == failing_file:
                raise OSError("simulated full evidence directory")
            return opened(path, mode, *args, **kwargs)

        for failing_file in ("snapshot.json", "entry.json"):
            with self.subTest(failing_file=failing_file), patch.object(Path, "open", write_failure):
                self.assert_rejected("MCP_PREPARATION_FAILED", save_entry=True)
            self.assertEqual(list(self.prepared.iterdir()), [existing])
            self.assertEqual(retained, {item.name: item.read_bytes() for item in existing.iterdir()})


if __name__ == "__main__":
    unittest.main()
