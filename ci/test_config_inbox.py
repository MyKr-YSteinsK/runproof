"""Four interrupted saves. Identify later files by bytes, then ask about effects only where possible."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from community.openjiuwen import evidence as desk
from demo import config_inbox as cli, config_save_case as case, config_save_fixture as fixture
from integrations.openjiuwen.inquiry import config_inbox as inbox, policy
from integrations.openjiuwen.inquiry.sources import canonical, digest, strict


def invoke(*args):
    output = StringIO()
    with redirect_stdout(output):
        code = cli.main([*map(str, args), "--json"])
    return code, json.loads(output.getvalue())


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def capture(path):
    return inbox.Capture.parse(path.read_bytes())


class ConfigInboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory())).resolve()
        cls.enterClassContext(patch.object(case, "ROOT", root))
        cls.local = root / ".local"
        with patch.object(fixture, "change", wraps=fixture.change) as changed:
            cls.code, cls.start = invoke("practice", "--out", cls.local / "exercise")
            cls.changes = changed.call_args_list
        cls.base = Path(cls.start["received"])
        cls.report = strict((Path(cls.start["folder"]) / "report.json").read_bytes())
        cls.cases, cls.register, early, later = cli._exercise_inputs(
            cls.base, cls.report["case_pins"], cls.report["register_sha256"])
        cls.files = early + later
        cls.a, cls.b, _, cls.conflict, cls.c = map(capture, cls.files)
        cls.foreign = capture(cls.local / "exercise/source-04/custodian/snapshot.json")
        cls.held = cli._cases(cls.cases)
        cls.lookup = inbox.request(cls.held)
        cls.enterClassContext(patch.object(fixture, "change", side_effect=AssertionError("no further writes")))

    def make(self, registered, now=(), late=(), allowed=(1, 2, 3)):
        raw, _, _ = inbox.offer(self.lookup, allowed, registered)
        return inbox.prepare(self.held, raw, desk.digest(raw), now, late)

    def test_exercise_is_four_separate_saves_without_a_retry(self):
        self.assertEqual(self.code, 2)
        self.assertEqual(len(self.changes), 8)
        self.assertEqual(len({call.args[1] for call in self.changes}), 8)
        self.assertEqual([call.args[2] for call in self.changes], [1, 2] * 4)
        self.assertEqual(self.report["engine"], policy.ADAPTIVE)
        self.assertFalse(self.report["writes_authorized"])
        self.assertFalse(self.report["issuer_verified"])
        self.assertEqual(self.report["provider_requests"], 0)

    def test_complete_inventory_is_not_a_decision_about_a_save(self):
        first, last = self.report["rounds"]
        self.assertEqual([len(first["missing"]), first["copies"], first["confirmed"]], [2, 1, 1])
        self.assertEqual(first["rows"][1]["reason"], "MISSING_CAPTURE")
        self.assertEqual(first["rows"][1]["missing"], [self.conflict.pin])
        self.assertTrue(last["evidence"]["complete"])
        self.assertFalse(last["evidence"]["review"])
        self.assertEqual([r["reason"] for r in last["rows"]], [
            "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", "VERSION_CONTENT_CONFLICT",
            "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", "NO_GRANT"])
        self.assertEqual([last["confirmed"], last["pending"]], [2, 2])
        shots = {o["sha256"]: o for o in last["rows"][1]["observations"]}
        self.assertEqual(shots[self.conflict.pin]["version"], "3")
        self.assertEqual(shots[self.b.pin]["status"], "CONFIRMED_COMMITTED")
        self.assertIsNone(last["rows"][1]["ticket"])

    def test_only_newly_eligible_rows_enter_the_inquiry(self):
        first, last = self.report["rounds"]
        self.assertEqual([first["queried"], last["queried"]], [[1], [3]])
        self.assertEqual(first["rows"][0]["ticket"], last["rows"][0]["ticket"])
        self.assertEqual(last["rows"][2]["observations"][0]["settings"], "BEFORE")
        self.assertEqual(last["rows"][2]["steps"], ["state", "receipts", "confirmed"])
        for slot in [1, 3]:
            raw = (Path(self.start["folder"]) / f"ticket-{slot:02}.json").read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), last["rows"][slot - 1]["ticket"])
            self.assertEqual(strict(raw)["entries"][0], self.held[slot - 1].packet["entries"][0])

    def test_request_has_only_opaque_keys_and_initial_pins(self):
        doc = self.lookup
        self.assertEqual(doc["basis"], digest(self.report["case_pins"]))
        self.assertEqual(set(doc), {"schema", "basis", "rows", "writes_authorized"})
        for row, held in zip(doc["rows"], self.held):
            self.assertEqual(set(row), {"key", "original"})
            self.assertEqual(row["original"], sha256(held.snapshot).hexdigest())
            self.assertNotIn(held.request_id.encode(), canonical(doc))
        self.assertNotIn(b"BANNER-", canonical(doc))
        self.assertNotIn(b"settingsSha256", canonical(doc))

    def test_custodian_keeps_selection_notes_and_rejects_an_out_of_scope_request(self):
        copy = inbox.Capture.parse(self.held[0].snapshot)
        raw, files, notes = inbox.offer(self.lookup, [1], [self.foreign, self.a, self.a, copy, self.c])
        self.assertEqual(files, {self.a.pin: self.a.raw})
        self.assertEqual([n["result"] for n in notes], ["OUTSIDE", "SELECTED", "COPY", "ORIGINAL", "OUTSIDE"])
        for pin in (self.foreign.pin, self.c.pin):
            self.assertNotIn(pin.encode(), raw)
        for n, grants in enumerate(([], [True], [2, 2], [-1], [5])):
            with self.subTest(i=n), self.assertRaisesRegex(ValueError, "ROW_SCOPE"):
                inbox.offer(self.lookup, grants, [])

    def test_bad_grant_is_rejected_before_opening_candidates(self):
        request = self.local / "exercise/request.json"
        with patch.object(cli, "_file", wraps=cli._file) as opened:
            with self.assertRaisesRegex(ValueError, "ROW_SCOPE"):
                cli._offer((request, pin(request)), [5], [(self.files[0], self.a.pin)], self.local / "bad")
        self.assertEqual(opened.call_count, 1)
        self.assertFalse((self.local / "bad").exists())

    def test_limits_repetition_and_bad_inputs(self):
        for raw in (b'{}', b'null', b'{"target":1,"target":2}', b'x' * 32769):
            with self.assertRaises(ValueError):
                inbox.Capture.parse(raw)
        with self.assertRaisesRegex(ValueError, "REPEATED_CASE"):
            inbox.request(self.held * 2)
        with self.assertRaisesRegex(ValueError, "CASE_COUNT"):
            inbox.validate_request(self.lookup | {"rows": self.lookup["rows"] * 3})
        with self.assertRaisesRegex(ValueError, "FILE_COUNT"):
            self.make([self.a], [self.a] * 23, [self.a] * 2)
        with self.assertRaisesRegex(ValueError, "REGISTER_LIMIT"):
            self.make([inbox.Capture.parse(self.a.raw + b" " * i) for i in range(13)])

    def test_registration_order_and_full_case_list_bound_even_with_a_new_digest(self):
        raw, _ = self.register
        book = strict(raw.read_bytes())["references"]
        for rows in (book[1:], book[::-1], [book[0], *book[:-1]]):
            changed = desk.encode({"references": rows})
            with self.assertRaises(ValueError):
                inbox.register(self.lookup, changed, desk.digest(changed))
        with self.assertRaisesRegex(ValueError, "CHANGED_SCOPE"):
            inbox.prepare(self.held[::-1], raw.read_bytes(), pin(raw), [])

    def test_old_pin_cannot_move_or_disappear_and_no_grant_cannot_offer_a_file(self):
        raw, _ = self.register
        for action in ("clear", "claim", "repeat", "swap"):
            rows = strict(raw.read_bytes())["references"]
            if action == "clear":
                rows[0][2] = []
            elif action == "claim":
                rows[3][3].append(self.foreign.pin)
            elif action == "repeat":
                rows[3][1] = inbox.HOLDER
                rows[3][3].append(self.a.pin)
            else:
                rows[0][2][0], rows[0][3][0] = self.b.pin, self.b.pin
            changed = desk.encode({"references": rows})
            with self.subTest(action=action), self.assertRaises(ValueError):
                inbox.register(self.lookup, changed, desk.digest(changed))

    def test_wrong_late_assignment_fails_before_allocating_worker_or_output(self):
        doc = strict(self.register[0].read_bytes())
        rows = doc["references"]
        rows[0][3][1], rows[2][3][1] = self.c.pin, self.a.pin
        wrong = self.local / "reassigned.json"
        wrong.write_bytes(desk.encode(doc))
        out = self.local / "must-not-exist"
        with patch.object(cli.native, "session", side_effect=AssertionError), self.assertRaisesRegex(
                ValueError, "MISASSIGNED_CAPTURE"):
            cli._run(self.cases, (wrong, pin(wrong)), self.files[1:2], self.files[-1:], output=out, sdk="unused")
        self.assertFalse(out.exists())

    def test_grants_precede_matching_and_old_copies_are_not_new_evidence(self):
        original = inbox.Capture.parse(self.held[0].snapshot)
        batch = self.make([original, self.foreign], [self.foreign, original], allowed=[1])
        report, tickets = inbox.review(batch)
        s = report["rounds"][0]
        self.assertEqual([s["copies"], s["outside"], s["queried"]], [1, 1, []])
        self.assertEqual(s["rows"][0]["reason"], "NO_NEW_CAPTURE")
        self.assertEqual(s["rows"][3]["reason"], "NO_GRANT")
        self.assertEqual(s["rows"][3]["outside"], [1])
        self.assertFalse(tickets)

    def test_unknown_same_request_can_revoke_current_decision_without_removing_history(self):
        batch = self.make([self.a, self.b], [self.a, self.b], [self.conflict])
        report, tickets = inbox.review(batch)
        first, last = report["rounds"]
        self.assertEqual([first["confirmed"], last["confirmed"]], [2, 1])
        self.assertEqual(last["rows"][1]["reason"], "UNREGISTERED_CAPTURE")
        self.assertEqual([last["rows"][1]["outside"], last["queried"]], [[3], []])
        self.assertEqual(first["rows"][1]["ticket"], digest(tickets[2]))
        self.assertIsNone(last["rows"][1]["ticket"])
        self.assertEqual(last["rows"][0]["ticket"], first["rows"][0]["ticket"])

    def test_new_bytes_are_neither_a_known_copy_nor_a_chronology(self):
        formatted = inbox.Capture.parse(self.a.raw + b"\n")
        batch = self.make([self.a, formatted], [formatted, self.a])
        report, tickets = inbox.review(batch)
        self.assertEqual(report["rounds"][0]["rows"][0]["reason"], "MULTIPLE_CAPTURES")
        self.assertFalse(tickets)

    def test_changed_target_is_not_accepted_by_shared_operation_number(self):
        data = strict(self.a.raw)
        data["target"] = strict(self.c.raw)["target"]
        wrong = inbox.Capture.parse(canonical(data))
        raw, files, _ = inbox.offer(self.lookup, [1, 3], [wrong])
        self.assertNotIn(wrong.pin.encode(), raw)
        self.assertFalse(files)
        report, _ = inbox.review(self.make([self.a], [wrong]))
        current = report["rounds"][0]
        self.assertEqual(current["outside"], 1)
        self.assertEqual(current["missing"], [self.a.pin])
        self.assertEqual(current["queried"], [])

    def test_missing_receipt_even_when_new_bytes_arrive(self):
        same = inbox.Capture.parse(self.held[0].snapshot + b"\n")
        report, tickets = inbox.review(self.make([same], [same]))
        self.assertEqual(report["rounds"][0]["rows"][0]["reason"], "ORIGINAL_RECEIPT_MISSING")
        self.assertFalse(tickets)

    def test_missing_or_different_sdk_answer_never_falls_back_to_a_success(self):
        batch = self.make([self.a], [self.a])
        seen = []

        def disagree(view):
            seen.append(view)
            desk.check_projection(view)
            return []

        with self.assertRaisesRegex(ValueError, "SDK_DISAGREEMENT"):
            inbox.review(batch, engine=policy.FIXTURE, dispatch=disagree, inquire=lambda *_: self.fail())
        self.assertEqual(len(seen), 1)
        self.assertNotIn(self.held[0].request_id.encode(), canonical(seen))
        self.assertNotIn(b"settingsSha256", canonical(seen))
        with self.assertRaisesRegex(ValueError, "SDK_INQUIRY_MISSING"):
            inbox.review(batch, engine=policy.FIXTURE, inquire=lambda *_: None)
        with self.assertRaisesRegex(ValueError, "ENGINE"):
            inbox.review(batch, engine=policy.FIXTURE)

    def test_scope_shares_only_selected_captures_and_no_case_directory(self):
        selected = self.cases[:2]
        flags = [part for p, h in selected for part in ("--case", p, h)]
        ask = self.local / "request"
        offer = self.local / "offered"
        code, query = invoke("ask", *flags, "--out", ask)
        self.assertEqual((code, query["cases"], query["sent"]), (0, 2, False))
        candidates = [part for p in self.files for part in ("--candidate", p, pin(p))]
        code, response = invoke("offer", "--request", ask / "request.json", query["request_sha256"],
                                "--allow-row", 1, *candidates, "--out", offer)
        self.assertEqual(code, 0)
        self.assertFalse(response["sent"])
        self.assertEqual((response["copies"], response["excluded"]), (1, 3))
        self.assertEqual({p.name for p in offer.iterdir()}, {"register.json", "capture-01.json"})
        self.assertEqual((offer / "capture-01.json").read_bytes(), self.a.raw)
        self.assertEqual(pin(offer / "register.json"), response["register_sha256"])

    def test_review_check_works_without_sdk_or_database_and_detects_reordered_input(self):
        path = self.local / "review"
        reg = path.with_suffix(".json")
        selected = self.cases[:2]
        raw, _, _ = inbox.offer(inbox.request(self.held[:2]), [1, 2], [self.a, self.b])
        reg.write_bytes(raw)
        flags = [part for p, h in selected for part in ("--case", p, h)] + ["--register", reg, pin(reg)]
        originals = ["--file", self.files[1], "--file", self.files[0]]
        code, out = invoke("review", *flags, *originals, "--out", path)
        self.assertEqual((code, out["confirmed"], out["pending"]), (0, 2, 0))
        check = ["--check", out["folder"], out["report_sha256"]]
        with patch.object(cli.native, "session", side_effect=AssertionError):
            code, result = invoke("review", *flags, *originals, *check)
            self.assertEqual((code, result["checked_only"]), (0, True))
            self.assertEqual(invoke("review", *flags, *originals, *check, "--sdk-python", "unused")[0], 3)
            self.assertEqual(invoke("review", *flags, *originals[2:], *originals[:2], *check)[0], 3)

    def test_recompute_after_moving_all_fifty_files_without_reopening_an_original(self):
        copied = self.local / "另一位接班人"
        shutil.copytree(self.base, copied)
        seen = []

        def observe(path, limit):
            seen.append(path)
            return original(path, limit)

        original = cli.read_saved_file
        with patch.object(cli.native, "session", side_effect=AssertionError), \
                patch.object(cli, "read_saved_file", side_effect=observe):
            code, result = invoke("verify", copied, self.start["report_sha256"])
        self.assertEqual(code, 2)
        self.assertTrue(result["checked_only"])
        self.assertTrue(all(p.is_relative_to(copied) for p in seen))
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(sum(p.is_file() for p in copied.rglob("*")), 50)

    def test_extra_same_named_capture_or_file_in_an_envelope_invalidates_copy(self):
        for i, extra in enumerate(("file-06/snapshot.json", "catalog/old.json", "file-05/old.json",
                                   "review/ticket-02.json", "case-04/memo", "review/result/extra")):
            with self.subTest(extra=extra):
                base = self.local / f"extra-{i}"
                shutil.copytree(self.base, base)
                path = base / extra
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(self.conflict.raw)
                code, bad = invoke("verify", base, self.start["report_sha256"])
                self.assertEqual((code, bad["status"]), (3, "INVALID"))
                self.assertNotIn("confirmed", bad)

    def test_altered_file_ticket_page_or_summary_cannot_pass_replay(self):
        for i, name in enumerate(("file-02/snapshot.json", "review/result/index.html",
                                  "review/result/ticket-01.json", "case-01/intent.json",
                                  "catalog/register.json", "review/result/report.json")):
            with self.subTest(name=name):
                base = self.local / f"changed-{i}"
                shutil.copytree(self.base, base)
                path = base / name
                path.write_bytes(self.a.raw if i == 0 else path.read_bytes() + b"\n")
                self.assertEqual(invoke("verify", base, self.start["report_sha256"])[0], 3)

    def test_rehashed_report_cannot_hide_a_pending_request(self):
        base = self.local / "claim"
        shutil.copytree(self.base, base)
        path = base / "review/result/report.json"
        claim = strict(path.read_bytes())
        claim["rounds"][-1].update(confirmed=4, pending=0)
        path.write_bytes(canonical(claim))
        code, result = invoke("verify", base, pin(path))
        self.assertEqual((code, result["reason"]), (3, "REPORT_MISMATCH"))

    def test_never_write_inside_existing_evidence_or_reuse_destination(self):
        for dest in [self.base / "nested", self.base / "file-01/nested", self.base / "case-02/nested",
                     self.base / "review/result/nested", self.local.parent / "nested"]:
            with self.subTest(dest=dest), self.assertRaises(ValueError):
                cli._fresh(dest)
            self.assertFalse(dest.exists())
        self.assertEqual(invoke("practice", "--out", self.local / "exercise")[0], 3)


if __name__ == "__main__":
    unittest.main()
