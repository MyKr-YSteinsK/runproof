"""Run the configuration exercise in memory and check the received files without executing a save."""
from contextlib import closing, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from demo import config_save_case as case, config_save_fixture as fixture
from integrations.config_center import save_flow
from integrations.openjiuwen.inquiry.sources import canonical, digest


class ConfigCaseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.local = self.root / ".local"
        self.enterContext(patch.object(case, "ROOT", self.root))

    def start(self, name="test", after="restore", receipt="present"):
        return case.create(self.local / name, after, receipt, None)

    def invoke(self, *args):
        out = StringIO()
        with redirect_stdout(out):
            code = case.main([str(arg) for arg in args] + ["--json"])
        return code, json.loads(out.getvalue())

    def test_first_use_runs_actual_commit_and_keeps_the_uncertain_dispatch(self):
        with patch.object(fixture, "change", wraps=fixture.change) as actions:
            code, result = self.invoke("start")
        self.assertEqual(code, 0)
        self.assertEqual(actions.call_count, 2)
        a, b = [item.args for item in actions.call_args_list]
        self.assertEqual(a[1:], (result["readback"]["requestNumber"], 1, fixture.GOAL))
        self.assertNotEqual(a[1], b[1])
        self.assertEqual(b[2:], (2, fixture.START))
        self.assertEqual(result["controller"]["transport"]["state"], save_flow.UNKNOWN)
        self.assertEqual(result["controller"]["retry"]["reason"], "UNKNOWN_PENDING")
        self.assertEqual(result["settings"], "BEFORE")
        self.assertEqual(result["stages"]["initial"]["actions"], ["state", "hold"])
        self.assertEqual(result["stages"]["capture"]["actions"], ["state", "receipts", "confirmed"])
        self.assertEqual(result["readback"]["originalVersion"], 2)
        self.assertEqual(result["readback"]["currentVersion"], 3)
        self.assertFalse(result["writes_authorized"])
        self.assertFalse(result["issuer_verified"])

    def test_recheck_instruction_uses_this_case_and_only_simple_relative_paths(self):
        for en, name in ((False, "example-1"), (True, "example-2"), (False, "special $name")):
            output = StringIO()
            flags = ["--en"] if en else []
            with redirect_stdout(output):
                self.assertEqual(case.main(["start", "--out", str(self.local / name)] + flags), 0)
            text = output.getvalue()
            prefix = "python -E -S -B -X utf8 -m demo.config_save_case verify "
            if "$" in name:
                self.assertNotIn(prefix, text)
                continue
            pin = sha256((self.local / name / "case/case.json").read_bytes()).hexdigest()
            self.assertEqual(text.splitlines()[-1], prefix + f".local/{name}/case --expect-case-sha256 {pin}"
                             + (" --en" if en else ""))

    def test_only_the_receipt_changes_the_inquiry_while_only_the_pair_changes_the_match(self):
        for mode, expected in [("restore", "BEFORE"), ("keep", "TARGET"), ("value", "NEITHER"), ("note", "NEITHER")]:
            for visibility, code in [("missing", 2), ("present", 0)]:
                status, result = self.invoke("start", "--after", mode, "--receipt", visibility)
                self.assertEqual(status, code)
                self.assertEqual(result["settings"], expected)
                self.assertEqual(result["controller"]["original_sends"], 1)
                self.assertEqual(result["controller"]["retry"]["decision"], "REFUSED")
                self.assertEqual(result["stages"]["capture"]["decision"], "hold" if code else "confirmed")
                self.assertEqual(result["readback"]["originalVersion"], None if code else 2)
                self.assertEqual(result["provider_requests"], 0)

    def test_capture_uses_read_only_connection_and_never_deletes_the_hidden_receipt(self):
        with closing(sqlite3.connect(":memory:")) as db:
            intent, _ = fixture.inputs("b" * 32)
            number = intent["operation"]["number"]
            fixture.initialize(db)
            fixture.change(db, number, 1, fixture.GOAL)
            with self.assertRaisesRegex(ValueError, "VERSION_PRECONDITION"):
                fixture.change(db, "other", 1, fixture.START)
            trace = []
            db.set_trace_callback(trace.append)
            self.assertIsNone(fixture.capture(db, intent, "missing")["receipt"])
            self.assertFalse(any("receipts" in s.lower() for s in trace))
            self.assertEqual(fixture.capture(db, intent, "present")["receipt"]["result"], intent["desired"])
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("UPDATE banner SET version=4")

    def test_reopening_and_rechecking_cannot_trigger_a_write_or_an_sdk_worker(self):
        folder, pin = self.start(receipt="missing")
        copied = shutil.copytree(folder, self.local / "另一人")
        original = {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in copied.iterdir()}
        with (patch("sqlite3.connect", side_effect=AssertionError("opened database")),
              patch.object(save_flow.SaveFlow, "submit", side_effect=AssertionError("sent")),
              patch.object(case.bridge, "worker", side_effect=AssertionError("SDK launched")),
              patch("socket.socket", side_effect=AssertionError("socket"))):
            status, result = self.invoke("verify", copied, "--expect-case-sha256", pin.upper())
        self.assertEqual(status, 2)
        self.assertEqual(result["readback"]["reason"], "ORIGINAL_RECEIPT_MISSING")
        self.assertEqual(original, {f.name: (f.stat().st_mtime_ns, f.read_bytes()) for f in copied.iterdir()})

    def test_agent_inputs_do_not_include_a_business_key_or_settings(self):
        folder, _ = self.start()
        intent = json.loads((folder / "intent.json").read_bytes())
        for name in ["initial-ticket.json", "capture-ticket.json"]:
            data = json.loads((folder / name).read_bytes())["entries"][0]
            for field in ("report", "source"):
                for private in (intent["operation"]["number"], intent["desired"]["settingsSha256"],
                                intent["target"]["id"], "banner", "green", "settingsSha256"):
                    self.assertNotIn(private, json.dumps(data[field]))

    def test_wrong_fingerprint_is_checked_before_any_evidence_file(self):
        folder, pin = self.start()
        other = ("0" if pin[0] != "0" else "1") + pin[1:]
        with patch.object(case, "read_saved_file", wraps=case.read_saved_file) as read:
            code, result = self.invoke("verify", folder, "--expect-case-sha256", other)
        self.assertEqual(code, 3)
        self.assertEqual(result["reason"], "FILE_DIGEST_MISMATCH")
        self.assertEqual([x.args[0].name for x in read.call_args_list], ["case.json"])

    def test_same_label_from_another_run_does_not_establish_identity(self):
        first, fp = self.start("one")
        second, sp = self.start("two")
        self.assertNotEqual(fp, sp)
        shutil.copyfile(first / "snapshot.json", second / "snapshot.json")
        self.assertEqual(self.invoke("verify", second, "--expect-case-sha256", sp)[0], 3)
        case.verify(first, fp)

    def test_rehashed_claim_snapshot_or_agent_status_cannot_replace_the_trace(self):
        changes = {
            "original-request.json": lambda d: d.update(value="red"),
            "dispatch-claim.json": lambda d: d["proposal"].update(action="RETRY_SAVE"),
            "delivery.json": lambda d: d.update(httpStatus=200),
            "snapshot.json": lambda d: d.update(current=fixture.state(3, *fixture.GOAL)),
            "initial-ticket.json": lambda d: d["entries"][0]["report"].update(proposal="confirmed"),
            "capture-ticket.json": lambda d: d["entries"][0]["report"]["steps"].pop(1),
        }
        for name, edit in changes.items():
            folder, _ = self.start(name.removesuffix(".json"))
            data = json.loads((folder / name).read_bytes())
            edit(data)
            raw = canonical(data) + (b"\n" if name in ("delivery.json", "dispatch-claim.json") else b"")
            (folder / name).write_bytes(raw)
            document = json.loads((folder / "case.json").read_bytes())
            document["files"][name] = sha256(raw).hexdigest()
            (folder / "case.json").write_bytes(canonical(document))
            with self.subTest(name=name):
                self.assertEqual(self.invoke("verify", folder, "--expect-case-sha256", digest(document))[0], 3)

    def test_controller_counts_and_inputs_are_not_trusted_even_with_an_updated_pin(self):
        folder, _ = self.start()
        raw = (folder / "case.json").read_bytes()
        for change in ({"after": "keep"}, {"after": []}, {"receipt": "missing"}, {"extra": 4},
                       {"engine": "unknown"}, {"controller": json.loads(raw)["controller"] | {"original_sends": True}}):
            updated = json.loads(raw) | change
            (folder / "case.json").write_bytes(canonical(updated))
            self.assertEqual(self.invoke("verify", folder, "--expect-case-sha256", digest(updated))[0], 3)

    def test_bad_selection_stops_before_dispatch_and_never_overwrites_an_existing_folder(self):
        folder, pin = self.start()
        with patch.object(fixture, "exercise", side_effect=AssertionError("started a save")):
            for out in (folder.parent, self.root / "other", self.local / "missing" / "child"):
                self.assertEqual(self.invoke("start", "--out", out)[0], 3)
            self.assertEqual(self.invoke("start", "--sdk-python", "untrusted-relative")[0], 3)
        self.assertEqual(case.verify(folder, pin)["case_sha256"], pin)

    def test_missing_extra_oversized_and_malformed_inputs_leave_no_success_summary(self):
        folder, pin = self.start()
        file = folder / "capture.txt"
        original = file.read_bytes()
        for item in (None, b"x" * 32769, b"not a handoff"):
            if item is None:
                file.unlink()
            else:
                file.write_bytes(item)
            code, response = self.invoke("verify", folder, "--expect-case-sha256", pin)
            self.assertEqual(code, 3)
            self.assertNotIn("settings", response)
        file.write_bytes(original)
        (folder / "extra").write_bytes(b"")
        self.assertEqual(self.invoke("verify", folder, "--expect-case-sha256", pin)[0], 3)

    def separate(self, name, after="keep"):
        code, info = self.invoke("start", "--after", after, "--out", self.local / name, "--separate-receipt")
        self.assertEqual((code, info["status"], info["receipt"]), (2, "NEEDS_REVIEW", "missing"))
        return info, ["receive", info["folder"], "--expect-case-sha256", info["case_sha256"],
                      "--reply", info["reply"]["path"], info["reply"]["sha256"]]

    def test_separate_reader_uses_same_db_once_without_changing_original_files(self):
        with patch.object(fixture, "capture", wraps=fixture.capture) as read:
            first, args = self.separate("handover")
        self.assertEqual([call.args[-1] for call in read.call_args_list], ["missing", "present"])
        self.assertIs(read.call_args_list[0].args[0], read.call_args_list[1].args[0])
        folder = Path(first["folder"])
        shot = json.loads((folder / "snapshot.json").read_bytes())
        with_receipt = json.loads(Path(args[-2]).read_bytes())
        self.assertIsNone(shot["receipt"])
        self.assertEqual(with_receipt | {"receipt": None}, shot)
        self.assertEqual(with_receipt["receipt"]["result"], shot["originalHistory"])
        self.assertEqual(len(list(folder.iterdir())), 10)
        old = {p: p.read_bytes() for p in folder.iterdir()}
        with patch.object(sqlite3, "connect", side_effect=AssertionError("reopened")), \
                patch.object(case.bridge, "worker", side_effect=AssertionError("worker started")):
            code, got = self.invoke(*args)
            self.assertEqual((code, got["status"]), (0, "CONFIRMED_COMMITTED"))
            self.assertFalse(got["writes_authorized"] or got["issuer_verified"])
            self.assertEqual([r["settings"] for r in got["inquiry"]["observations"]], ["TARGET", "TARGET"])
            copy = self.local / "received"
            shutil.copytree(folder, copy)
            for name, path in (("custodian.json", args[-2]), ("ticket.json", got["ticket"])):
                shutil.copyfile(path, self.local / name)
            code, verified = self.invoke("receive", copy, *args[2:5], self.local / "custodian.json", args[-1],
                                         "--ticket", self.local / "ticket.json", got["inquiry"]["ticket_sha256"])
            self.assertEqual((code, verified["checked_only"], verified["inquiry"]), (0, True, got["inquiry"]))
        self.assertEqual(old, {p: p.read_bytes() for p in folder.iterdir()})

    def test_wrong_reply_wrong_prior_and_replacement_ticket_cannot_start_a_worker_or_output(self):
        first, receive = self.separate("one")
        second, other = self.separate("two")
        out = self.local / "no-result"
        right = self.invoke(*receive)[1]
        unrelated = self.invoke(*other)[1]
        wrong = [(*receive[:-1], "0" * 64), (*receive[:-2], *other[-2:]),
                 (*receive[:3], second["case_sha256"], *receive[4:])]
        with patch.object(case.bridge, "worker", side_effect=AssertionError("worker started")):
            for args in wrong:
                self.assertEqual(self.invoke(*args, "--out", out, "--sdk-python", "unused")[0], 3)
                self.assertFalse(out.exists())
            self.assertEqual(self.invoke(*receive, "--out", Path(first["folder"]) / "no")[0], 3)
            self.assertEqual(self.invoke(*receive, "--ticket", unrelated["ticket"],
                                         unrelated["inquiry"]["ticket_sha256"])[0], 3)
            self.assertEqual(self.invoke(*receive, "--ticket", right["ticket"],
                                         right["inquiry"]["ticket_sha256"], "--sdk-python", "unused")[0], 3)
            self.assertEqual(self.invoke(*receive, "--ticket", right["ticket"], "f" * 64)[0], 3)

    def test_recomputed_reply_digest_does_not_resolve_a_disagreement(self):
        _, args = self.separate("first")
        captured = json.loads(Path(args[-2]).read_bytes())
        captured["current"] = fixture.state(3, *fixture.LATER["note"])
        path = self.local / "other.json"
        path.write_bytes(canonical(captured))
        out = self.local / "no-result"
        code, info = self.invoke(*args[:-2], path, digest(captured), "--out", out)
        self.assertEqual((code, info["reason"], info["slot"], info["against"]), (2, "VERSION_CONTENT_CONFLICT", 2, 1))
        self.assertNotIn("ticket", info)
        self.assertFalse(out.exists())

    def test_wrong_exercise_choice_fails_before_initial_save(self):
        with patch.object(fixture, "exercise", side_effect=AssertionError("dispatch")):
            self.assertEqual(self.invoke("start", "--receipt", "present", "--separate-receipt")[0], 3)
        self.assertFalse(self.local.exists())

    def test_web_practice_inputs_are_derived_from_the_same_controlled_settings(self):
        path = Path(__file__).resolve().parents[1] / "web/src/features/effectwitness/bannerPractice.json"
        web = json.loads(path.read_bytes())
        self.assertEqual(web["intent"], fixture.inputs("6250" * 8)[0])
        self.assertEqual(web["later"], {name: list(pair) for name, pair in fixture.LATER.items()})


if __name__ == "__main__":
    unittest.main()
