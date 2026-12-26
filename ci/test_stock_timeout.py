"""Exercise recovery and independent handoff after an ambiguous stock write."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import stock_timeout as timeout
from demo.prepare_openjiuwen import child_env, local
from integrations.openjiuwen.inquiry.session import write_new


class StockTimeoutTests(unittest.TestCase):
    def setUp(self):
        local_root = local(timeout.ROOT, ".local")
        local_root.mkdir(exist_ok=True)
        temp = self.enterContext(TemporaryDirectory(prefix="stock-timeout-test-", dir=local_root))
        self.root = Path(temp)
        self.cases = timeout.rehearse(self.root / "source")["cases"]

    def recover(self, label, name, *, folder=None):
        case = self.cases[label]
        return timeout.recover(Path(folder or case["folder"]), case["registration_sha256"], self.root / name)

    def copy_case(self, label, name):
        return shutil.copytree(self.cases[label]["folder"], self.root / name)

    def edit_db(self, folder, query):
        with closing(sqlite3.connect(folder / timeout.DB_NAME)) as db, db:
            return db.execute(query).fetchall()

    def file_state(self, folder):
        return {file.name: (sha256(file.read_bytes()).hexdigest(), file.stat().st_mtime_ns)
                for file in folder.iterdir()}

    def assert_hold(self, result, reason):
        self.assertEqual((result["status"], result["reason"]), ("NEEDS_REVIEW", reason))
        self.assertFalse(result["writes_authorized"])
        self.assertEqual(result["provider_requests"], 0)

    def test_three_identical_client_timeouts_have_distinct_business_results(self):
        observations = set()
        inventories = []
        by_label = {
            "expired": ("RESERVED_THEN_EXPIRED", [20, 17, 20]),
            "rolled-back": ("NO_COMMITTED_RESERVATION", [20, 20, 20]),
            "missing-terminal": ("NEEDS_REVIEW", [20, 20, 20]),
        }
        for label, (expected, trace) in by_label.items():
            with self.subTest(label=label):
                source = Path(self.cases[label]["folder"])
                observations.add((source / "client.json").read_bytes())
                result = self.recover(label, label)
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["writes_authorized"])
                self.assertEqual(self.cases[label]["fixture_available"], trace)
                snapshot = json.loads((Path(result["folder"]) / timeout.READBACK).read_bytes())
                inventories.append(snapshot["inventory"])
                self.assertEqual(timeout.verify(Path(result["folder"]), result["index_sha256"]),
                                 {key: value for key, value in result.items() if key != "folder"})
        self.assertEqual(len(observations), 1)
        client = json.loads(observations.pop())
        self.assertEqual((client["status"], client["attempts"]), ("UNKNOWN_OUTCOME", 1))
        self.assertEqual(client["fault"], {"kind": "RESPONSE_WITHHELD", "planned": True, "triggered": True,
                                          "observed": True, "agent_exposed": False})
        self.assertEqual(inventories[0], inventories[1])
        self.assertEqual(inventories[1], inventories[2])
        self.assertEqual(inventories[0]["available"], 20)

    def test_queries_read_only_snapshot_and_repeated_collection_keeps_originals(self):
        folder = Path(self.cases["expired"]["folder"])
        before = self.file_state(folder)
        connect = sqlite3.connect
        statements = []

        def traced(*args, **kwargs):
            self.assertEqual(args, ((folder / timeout.DB_NAME).as_uri() + "?mode=ro",))
            self.assertEqual(kwargs, {"uri": True, "timeout": 0.5})
            db = connect(*args, **kwargs)
            db.set_trace_callback(statements.append)
            return db

        with patch.object(timeout.sqlite3, "connect", side_effect=traced) as opened:
            first = self.recover("expired", "first")
            second = self.recover("expired", "second")
        self.assertEqual(opened.call_count, 2)
        self.assertIn("PRAGMA query_only=ON", statements)
        self.assertEqual(statements.count("BEGIN"), 2)
        self.assertEqual(first["index_sha256"], second["index_sha256"])
        self.assertEqual(self.file_state(folder), before)
        terminal = first["terminal_receipt"]
        release, = first["release_records"]
        self.assertEqual((release["request_id"], release["reservation_id"]),
                         (terminal["request_id"], terminal["reservation_id"]))
        self.assertEqual((release["units"], release["reason"], release["tick"]), (3, "EXPIRED", 40))

    def test_independent_verifier_does_not_open_either_a_database_or_a_client_log(self):
        result = self.recover("expired", "collect")
        handoff = shutil.copytree(result["folder"], self.root / "received handoff")
        self.assertEqual(set(self.file_state(handoff)), {"index.json", timeout.REGISTRATION, timeout.READBACK})
        with patch.object(timeout.sqlite3, "connect", side_effect=AssertionError("verifier accessed database")):
            checked = timeout.verify(handoff, result["index_sha256"])
        self.assertEqual(checked["status"], "RESERVED_THEN_EXPIRED")

    def test_bad_registration_pin_is_rejected_before_database_access(self):
        case = self.cases["expired"]
        with patch.object(timeout.sqlite3, "connect", side_effect=AssertionError("database opened before registration")):
            result = timeout.recover(Path(case["folder"]), self.cases["rolled-back"]["registration_sha256"],
                                     self.root / "output")
        self.assertEqual((result["status"], result["reason"], result["file"]),
                         ("REJECTED", "WRONG_FILE", timeout.REGISTRATION))
        self.assertFalse((self.root / "output").exists())

    def test_same_request_and_inventory_from_another_source_do_not_match(self):
        mixed = self.copy_case("expired", "mixed")
        shutil.copyfile(Path(self.cases["rolled-back"]["folder"]) / timeout.DB_NAME, mixed / timeout.DB_NAME)
        before = self.file_state(mixed)
        self.assert_hold(self.recover("expired", "refused", folder=mixed), "SOURCE_BINDING_MISMATCH")
        self.assertFalse((self.root / "refused").exists())
        self.assertEqual(self.file_state(mixed), before)

    def test_release_and_stock_cannot_replace_missing_terminal_receipt(self):
        source = self.copy_case("expired", "no-terminal")
        self.edit_db(source, "DELETE FROM terminal")
        reading = self.recover("expired", "held", folder=source)
        self.assert_hold(reading, "ORIGINAL_OUTCOME_MISSING")
        self.assertEqual(len(reading["release_records"]), 1)
        self.assertIsNone(reading["terminal_receipt"])

    def test_terminal_must_name_the_registered_request_and_intent(self):
        source = self.copy_case("expired", "bad-terminal")
        self.edit_db(source, "UPDATE terminal SET registration_sha256=printf('%064d', 0)")
        reading = self.recover("expired", "held", folder=source)
        self.assert_hold(reading, "TERMINAL_BINDING_MISMATCH")
        self.assertEqual(reading["snapshot_available"], 20)

    def test_release_requires_same_request_and_reservation(self):
        for name, edit in (("order", "UPDATE releases SET reservation_id='HOLD-OTHER'"),
                           ("request", "UPDATE releases SET request_id='REQ-OTHER'")):
            with self.subTest(name=name):
                source = self.copy_case("expired", name)
                reading = self.recover_after_edit(source, name, edit)
                self.assert_hold(reading, "RELEASE_BINDING_MISMATCH")

    def recover_after_edit(self, source, name, edit):
        self.edit_db(source, edit)
        return self.recover("expired", "out-" + name, folder=source)

    def test_release_requires_quantity_cause_and_time(self):
        controls = (
            ("absent", "DELETE FROM releases", "EXPIRY_UNCONFIRMED"),
            ("partial", "UPDATE releases SET units=2", "RELEASE_QUANTITY_MISMATCH"),
            ("cancelled", "UPDATE releases SET reason='MANUAL-CANCEL'", "RELEASE_CAUSE_UNCONFIRMED"),
            ("early", "UPDATE releases SET tick=39", "EXPIRY_TIMING_MISMATCH"),
            ("future", "UPDATE releases SET tick=51", "HISTORY_TIME_MISMATCH"),
        )
        for name, edit, reason in controls:
            with self.subTest(name=name):
                source = self.copy_case("expired", name)
                result = self.recover_after_edit(source, name, edit)
                self.assert_hold(result, reason)
                self.assert_hold(timeout.verify(Path(result["folder"]), result["index_sha256"]), reason)

    def test_repeated_release_and_release_after_rollback_keep_request_on_hold(self):
        repeated = self.copy_case("expired", "duplicate-release")
        self.assert_hold(self.recover_after_edit(repeated, "duplicated", "INSERT INTO releases SELECT * FROM releases"),
                         "CONFLICTING_RELEASES")
        rolled_back = self.copy_case("rolled-back", "contradictory")
        self.edit_db(rolled_back, "INSERT INTO releases VALUES ('REQ-STOCK-1','HOLD-EXTRA',3,'EXPIRED',40)")
        self.assert_hold(self.recover("rolled-back", "held", folder=rolled_back), "CONFLICTING_RELEASES")

    def test_wal_and_existing_companion_are_refused_before_open(self):
        wal = self.copy_case("expired", "wal")
        self.assertEqual(self.edit_db(wal, "PRAGMA journal_mode=WAL"), [("wal",)])
        companion = self.copy_case("expired", "companion")
        (companion / (timeout.DB_NAME + "-journal")).write_bytes(b"synthetic companion sentinel")
        for name, source, reason in (("wal", wal, "SQLITE_WAL_UNSUPPORTED"),
                                     ("companion", companion, "SOURCE_COMPANION_FILES")):
            with self.subTest(name=name):
                before = self.file_state(source)
                with patch.object(timeout.sqlite3, "connect", side_effect=AssertionError("opened unsupported source")):
                    self.assert_hold(self.recover("expired", name + "-out", folder=source), reason)
                self.assertEqual(self.file_state(source), before)
                self.assertFalse((self.root / (name + "-out")).exists())

    def test_missing_or_untyped_database_keeps_request_on_hold(self):
        source = self.root / "no-database"
        source.mkdir()
        shutil.copyfile(Path(self.cases["expired"]["folder"]) / timeout.REGISTRATION, source / timeout.REGISTRATION)
        self.assert_hold(self.recover("expired", "missing", folder=source), "SOURCE_UNAVAILABLE")
        with closing(sqlite3.connect(source / timeout.DB_NAME)) as db, db:
            db.execute("CREATE TABLE other (id INTEGER PRIMARY KEY)")
        self.assert_hold(self.recover("expired", "wrong-type", folder=source), "SOURCE_FORMAT")

    def test_malformed_terminal_is_rejected_without_publishing_a_handoff(self):
        source = self.copy_case("expired", "malformed")
        self.edit_db(source, "UPDATE terminal SET registration_sha256=x'4100'")
        report = self.recover("expired", "no-output", folder=source)
        self.assertEqual((report["status"], report["reason"]), ("REJECTED", "TERMINAL_FINGERPRINT"))
        self.assertFalse((self.root / "no-output").exists())

    def test_wrong_or_reindexed_mixed_evidence_is_rejected(self):
        good = self.recover("expired", "good")
        other = self.recover("rolled-back", "other")
        mixed = shutil.copytree(good["folder"], self.root / "mixed")
        bad_body = (Path(other["folder"]) / timeout.READBACK).read_bytes()
        (mixed / timeout.READBACK).write_bytes(bad_body)
        self.assertEqual(timeout.verify(mixed, good["index_sha256"])["reason"], "WRONG_FILE")
        repinned = self.root / "new-index"
        repinned.mkdir()
        pin = write_new(repinned / timeout.REGISTRATION, json.loads((mixed / timeout.REGISTRATION).read_bytes()))
        other_pin = write_new(repinned / timeout.READBACK, json.loads(bad_body))
        index = write_new(repinned / "index.json", {"schema": timeout.SCHEMA,
                                                   "files": {timeout.REGISTRATION: pin, timeout.READBACK: other_pin}})
        checked = timeout.verify(repinned, index)
        self.assertEqual((checked["status"], checked["reason"]), ("REJECTED", "SOURCE_BINDING_MISMATCH"))
        malformed = self.root / "bad-registration"
        malformed.mkdir()
        pin = write_new(malformed / timeout.REGISTRATION, {"schema": "unknown"})
        index = write_new(malformed / "index.json", {"schema": timeout.SCHEMA,
                                                     "files": {timeout.REGISTRATION: pin, timeout.READBACK: other_pin}})
        checked = timeout.verify(malformed, index)
        self.assertEqual((checked["status"], checked["reason"], checked["file"]),
                         ("REJECTED", "FIELDS", timeout.REGISTRATION))

    def test_missing_handoff_file_reports_what_to_find_and_does_not_rewrite(self):
        result = self.recover("expired", "collected")
        source = Path(result["folder"])
        received = self.root / "received"
        received.mkdir()
        for name in ("index.json", timeout.REGISTRATION):
            shutil.copyfile(source / name, received / name)
        named = timeout.verify(received, result["index_sha256"])
        self.assert_hold(named, "MISSING_ORIGINALS")
        before = self.file_state(received)
        self.assertEqual(named["missing"], [{"file": timeout.READBACK,
                                             "sha256": sha256((source / timeout.READBACK).read_bytes()).hexdigest()}])
        self.assertEqual(self.file_state(received), before)
        only_index = self.root / "only-index"
        only_index.mkdir()
        shutil.copyfile(source / "index.json", only_index / "index.json")
        checked = timeout.verify(only_index, result["index_sha256"])
        self.assert_hold(checked, "MISSING_ORIGINALS")
        self.assertEqual([item["file"] for item in checked["missing"]], [timeout.REGISTRATION, timeout.READBACK])

    def test_cli_refuses_repeated_arguments_or_destination_and_sets_hold_exit(self):
        case = self.cases["missing-terminal"]
        args = [sys.executable, "-E", "-S", "-B", "-X", "utf8", "-m", "demo.stock_timeout", "recover",
                "--folder", case["folder"], "--expect-registration-sha256", case["registration_sha256"],
                "--out", str(self.root / "output"), "--summary", "zh-CN"]
        call = subprocess.run(args, cwd=timeout.ROOT, env=child_env(), capture_output=True, timeout=15)
        self.assertEqual(call.returncode, 2)
        self.assertIn("暂缓再次预留", call.stderr.decode("utf-8"))
        self.assert_hold(json.loads(call.stdout), "ORIGINAL_OUTCOME_MISSING")
        before = self.file_state(self.root / "output")
        repeat = subprocess.run(args, cwd=timeout.ROOT, env=child_env(), capture_output=True, timeout=15)
        self.assertEqual((repeat.returncode, json.loads(repeat.stdout)["reason"]), (3, "OUTPUT_UNAVAILABLE"))
        self.assertEqual(self.file_state(self.root / "output"), before)
        duplicate = subprocess.run(args + ["--expect-registration-sha256", case["registration_sha256"]],
                                   cwd=timeout.ROOT, env=child_env(), capture_output=True, timeout=15)
        self.assertEqual(duplicate.returncode, 2)
        self.assertIn("cannot be repeated", duplicate.stderr.decode("utf-8"))
