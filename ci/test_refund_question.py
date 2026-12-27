"""Target selection, earlier business truth, and later observations are separate checks."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_refund_origin as fixtures, test_timeout_experiment as sessions
from ci.test_inquiry_web import verify as web
from demo import refund_question as cli
from integrations.openjiuwen.inquiry import bridge, policy, question_study, refund_question as q, ticket
from integrations.openjiuwen.inquiry.sources import canonical, digest


class OfflineDouble:
    """Perform only the decision-time policy, recording exactly what the host supplied."""
    def __init__(self):
        self.calls = []

    def run(self, source):
        self.calls.append(deepcopy(source))
        trial = policy.Inquiry(source)
        while trial.proposal is None:
            trial.take(bridge.scripted(trial.view())[0])
        return trial.report(policy.FIXTURE)


def call(code, *args):
    log = StringIO()
    with redirect_stdout(log):
        actual = cli.main(list(map(str, args)))
    result = json.loads(log.getvalue())
    if actual != code or result["writes_authorized"] is not False or result["provider_requests"] != 0:
        raise AssertionError((code, actual, result))
    return result


class RefundQuestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        cls.session, cls.pin = fixtures.seal(fixture)
        cls.args = ["--session", cls.session, "--expect-manifest-sha256", cls.pin]
        cls.batch = cli.refund_origin.batch(cls.session, cls.pin)
        cls.doc = cli.project(cls.session, cls.batch)
        cls.directory = q.Directory(cls.doc)
        cls.a, cls.c, cls.b = [row["source"]["request"]["id"] for row in cls.doc["rows"]]
        cls.receipt, cls.late, _ = [row["closed_receipt"] for row in cls.doc["rows"]]
        cls.events = "events:" + cls.doc["rows"][1]["origin"]["events_sha256"]
        cls.original = ticket.issue(cls.doc["rows"][1]["source"], origin=cls.doc["rows"][1]["origin"])
        cls.note = f"昨天那笔 25 元。财务说是 {cls.receipt}，{cls.a}。能再退一次吗？"

    def setUp(self):
        self.out = Path(self.enterContext(TemporaryDirectory(prefix="Question "))) / "out"
        self.web = {"op": "refund_question", "note": self.note, "originals": [],
                    "suggestion": None, "raw": canonical(self.doc).decode(), "pin": digest(self.doc)}
        self.ask = ["--note", self.note, "--original", self.c]
        self.native = ["--out", self.out, "--sdk-python", sys.executable]

    def test_amount_recognition_is_bounded_and_never_selects(self):
        for text in ["25元", "CNY 25.00, please", "帮我查25块", "￥２５．００", "25 Yuan", "25 元，25 元", "RMB　25"]:
            check, packet = self.directory.consult(text, [])
            self.assertIsNone(packet)
            self.assertEqual((check["cny_minor"], check["amount_matches"], check["status"]), (2500, 3, "ASK_INITIATOR"))
        for text in ["1,025 元", "可能是25元，也可能是24.99元", "-25 元", "25.000元", "0 元", "¥.25",
                     "USD 25元", "¥25 (JPY)", "25元或25美元"]:
            check, packet = self.directory.consult(text, [])
            self.assertTrue(check["unclear_amount"], text)
            self.assertIsNone(check["amount_matches"])
            self.assertIsNone(packet)
        for text in ["25 USD yesterday", "2026/12/25", "Order: 2500"]:
            self.assertIsNone(self.directory.consult(text, [])[0]["cny_minor"])

    def test_single_candidate_and_advice_never_leak_or_dispatch(self):
        one = deepcopy(self.doc)
        one["rows"] = one["rows"][:1]
        check, packet = q.Directory(one).consult(self.note, [], self.a)
        self.assertEqual((check["amount_matches"], check["proposal_check"], packet), (1, "UNVERIFIED", None))
        for value in (self.note, self.receipt, self.a, self.c, self.events, "turn", "ticket_sha256"):
            self.assertNotIn(value, json.dumps(check))
        with patch.object(cli.native, "session") as worker:
            result = call(2, "ask", *self.args, "--note", self.note, "--suggestion", self.a, *self.native)
            worker.assert_not_called()
        self.assertEqual(result["status"], "ASK_INITIATOR")
        self.assertFalse(result["sdk_dispatched"])
        self.assertEqual([p.name for p in self.out.iterdir()], ["answer.json"])

    def test_same_words_different_people_and_a_late_receipt(self):
        for n, ref, then, late in [(1, self.a, "confirmed", True), (2, self.c, "hold", True), (3, self.b, "rolled_back", False)]:
            result, packet = self.directory.consult(self.note, [ref])
            row = result["selected"]
            self.assertEqual((row["turn"], row["decision"], row["after_close"]), (n, then, late))
            self.assertEqual(row["discrepancies"], [] if n == 1 else ["REQUEST", "OTHER_RECEIPT"])
            self.assertEqual(result["review"], n != 1)
            self.assertEqual(row["ticket_sha256"], digest(packet))
        result, packet = self.directory.consult(self.late, [self.c, self.events, "ticket:" + digest(self.original)])
        self.assertTrue(result["review"])
        self.assertEqual(result["selected"]["discrepancies"], [])
        self.assertNotIn(self.late, canonical(packet).decode())
        self.assertEqual(packet, self.original)

    def test_mixed_amount_unknown_receipt_and_wrong_advice_remain_visible(self):
        check, packet = self.directory.consult("25.01元 T-FFFFFFFF", [self.a], self.b)
        self.assertEqual(check["selected"]["discrepancies"], ["AMOUNT", "PROPOSAL", "UNKNOWN_RECEIPT"])
        self.assertTrue(check["review"])
        self.assertEqual(packet["entries"][0]["handoff"]["status"], "ledger_confirmed")
        self.assertEqual(check["proposal_check"], "DISAGREES")
        self.assertEqual(self.directory.consult("25.01元", [])[0]["status"], "RECHECK_SCOPE")
        self.assertEqual(self.directory.consult("25元和26元", [self.a])[0]["selected"]["discrepancies"], ["AMOUNT"])

    def test_references_must_all_resolve_to_the_same_turn(self):
        with patch.object(cli.native, "session") as worker:
            for i, (other, expected) in enumerate([(self.events, "CONFLICT"), ("ticket:" + "0" * 64, "RECHECK_SCOPE")]):
                result = call(2, "ask", *self.args, "--note", self.note, "--original", self.a, "--original", other,
                              "--out", self.out / str(i), "--sdk-python", sys.executable)
                self.assertIsNone(result["selected"])
                self.assertEqual(result["status"], expected)
            worker.assert_not_called()
        for refs in [[self.a, self.a], [self.receipt], [self.a] * 4, ["1"], ["events:" + "g" * 64], [True]]:
            with self.assertRaises(ValueError):
                self.directory.consult(self.note, refs)

    def test_import_refuses_mixed_turns_reused_keys_and_changed_sources(self):
        for problem in ("manifest", "row", "repeat", "late", "truth", "currency", "encoding"):
            doc = deepcopy(self.doc)
            a, c, b = doc["rows"]
            if problem == "manifest":
                c["origin"]["manifest_sha256"] = "0" * 64
            elif problem == "row":
                doc["rows"].reverse()
            elif problem == "repeat":
                c["origin"]["events_sha256"] = a["origin"]["events_sha256"]
            elif problem == "late":
                c["closed_receipt"] = a["closed_receipt"]
            elif problem == "truth":
                a["source"]["state"]["current"] -= 1
                a["origin"]["source_sha256"] = digest(a["source"])
            elif problem == "currency":
                b["currency"] = "cny"
            raw = canonical(doc).decode() + (" " if problem == "encoding" else "")
            self.assertEqual(web(self.web | {"raw": raw, "pin": digest(doc)})["status"], "REJECTED", problem)
        for bad in [{"path": "file"}, {"pin": None}, {"note": "x" * 501}, {"note": "a\0b"}, {"originals": None},
                    {"raw": None}, {"suggestion": self.receipt}, {"sdk": "openjiuwen"}]:
            self.assertEqual(web(self.web | bad)["status"], "REJECTED")

    def test_originals_reject_a_rehashed_but_unrelated_directory(self):
        result = call(0, "export", *self.args, "--out", self.out)
        file = self.out / "directory.json"
        self.assertEqual(file.read_bytes(), canonical(self.doc))
        check = ["check-directory", *self.args, "--file", file, "--expect-sha256"]
        self.assertEqual(call(0, *check, result["directory_sha256"])["status"], "VERIFIED")
        doc = deepcopy(self.doc)
        doc["rows"][1]["closed_receipt"] = "T-FFFFFFFFFFFFFFFFFFFF"
        file.write_bytes(canonical(doc))
        self.assertEqual(call(3, *check, digest(doc))["reason"], "DIRECTORY_MISMATCH")
        self.assertEqual(call(3, *check, result["directory_sha256"])["reason"], "WRONG_FILE")
        self.assertEqual(call(3, "export", *self.args, "--out", self.out)["reason"], "OUTPUT_EXISTS")
        self.assertEqual(call(3, "export", *self.args, "--out", self.session / "new")["reason"], "OUTPUT_INSIDE_INPUT")

    def test_a_repeated_alias_needs_provenance_and_the_actual_ticket_can_disprove_it(self):
        flags = ["ask", *self.args, "--note", self.note]
        guess = call(0, *flags, "--original", self.a)
        self.assertTrue(guess["repeated_claim_only"])
        self.assertFalse(guess["issuer_verified"])
        self.assertIn("independently", guess["caution"])
        self.out.write_bytes(canonical(self.original))
        original = ["--ticket", self.out, digest(self.original)]
        conflict = call(2, *flags, "--original", self.a, *original)
        self.assertEqual((conflict["status"], conflict["selected"]), ("CONFLICT", None))
        found = call(2, *flags, *original)
        self.assertEqual(found["selected"]["turn"], 2)
        self.assertFalse(found["repeated_claim_only"])
        self.out.write_bytes(canonical(self.directory.packets[1]))
        self.assertEqual(call(3, *flags, *original)["reason"], "WRONG_TICKET")

    def test_web_answer_is_cli_verifiable_and_binds_even_an_unused_line(self):
        reply = web(self.web | {"originals": [self.c]})
        item = json.loads(reply["answer"])
        self.assertEqual(item["ticket"], canonical(self.original).decode())
        self.assertNotIn(self.note, reply["answer"])
        self.out.write_bytes(reply["answer"].encode())
        proof = ["--file", self.out, "--expect-sha256", reply["pin"]]
        self.assertTrue(call(2, "verify", *self.args, *self.ask, *proof)["recomputed"])
        original = call(2, "ask", *self.args, *self.ask)
        self.assertEqual(original["answer_sha256"], reply["pin"])
        for text, ref in [(self.note + "!", self.c), (self.note, self.events), (self.note, self.a)]:
            error = call(3, "verify", *self.args, "--note", text, "--original", ref, *proof)
            self.assertEqual(error["reason"], "ANSWER_MISMATCH")

    def test_sdk_receives_only_the_selected_projection_verify_never_dispatches(self):
        worker = OfflineDouble()
        with patch.object(cli.native, "session", return_value=nullcontext(worker)) as launch:
            result = call(2, "ask", *self.args, *self.ask, *self.native)
            self.assertTrue(result["sdk_dispatched"])
            self.assertEqual(worker.calls, [self.doc["rows"][1]["source"]])
            self.assertNotIn(self.late, str(worker.calls))
            self.assertEqual((self.out / "ticket.json").read_bytes(), canonical(self.original))
            file = self.out / "answer.json"
            args = ["verify", *self.args, *self.ask, "--file", file, "--expect-sha256"]
            checked = call(2, *args, result["answer_sha256"])
            self.assertTrue(checked["sdk_trace"])
            self.assertFalse(checked["sdk_dispatched"])
            doc = json.loads(file.read_bytes())
            for mode in ("step", "verdict", "ticket", "authority", "extra"):
                changed = deepcopy(doc)
                if mode == "step":
                    changed["agent"]["steps"][0]["result"]["snapshot"] = {"status": "ok"}
                elif mode == "verdict":
                    changed["check"]["selected"]["decision"] = "confirmed"
                elif mode == "ticket":
                    changed["ticket"] = canonical(self.directory.packets[1]).decode()
                elif mode == "authority":
                    changed["check"]["writes_authorized"] = True
                else:
                    changed["extra"] = self.note
                file.write_bytes(canonical(changed))
                call(3, *args, digest(changed))
            launch.assert_called_once()

    def test_no_success_file_if_originals_change_or_the_sdk_fails(self):
        with patch.object(cli.native, "session", side_effect=ValueError("WORKER_STOPPED")):
            self.assertEqual(call(3, "ask", *self.args, *self.ask, *self.native)["reason"], "WORKER_STOPPED")
        self.assertFalse((self.out / "answer.json").exists())
        worker = OfflineDouble()
        original = cli.verify_refunds.checked_files
        with patch.object(cli.native, "session", return_value=nullcontext(worker)), \
                patch.object(cli.verify_refunds, "checked_files", wraps=cli.verify_refunds.checked_files) as recheck:
            def fail_after_read(*args):
                if worker.calls:
                    raise ValueError("SESSION_CHANGED")
                return original(*args)
            recheck.side_effect = fail_after_read
            result = call(3, "ask", *self.args, *self.ask, "--sdk-python", sys.executable, "--out", self.out / "retry")
        self.assertEqual(result["reason"], "SESSION_CHANGED")
        self.assertFalse((self.out / "retry/answer.json").exists())

    def test_practice_is_not_an_imported_session(self):
        check = call(2, "ask", "--practice", "--note", "25元", "--original", "R-48672950")
        self.assertIsNone(check["manifest_sha256"])
        self.assertTrue(check["selected"]["after_close"])
        self.assertEqual(check["selected"]["decision"], "hold")
        practice = q.example()
        self.assertEqual(digest(practice), "39a2c52d239c9249c5556c452adb1f5eabfc9fe3b1350764def1183bcc9471e7")
        with self.assertRaises(ValueError):
            q.Directory(practice)
        for args in (["--practice", "--expect-manifest-sha256", self.pin], ["--session", self.session]):
            self.assertEqual(call(3, "ask", *args, *self.ask)["reason"], "SESSION_AND_PIN")
        for duplicate in (["--note", "25元"], ["--expect-manifest-sha256", self.pin]):
            with self.assertRaises(SystemExit) as error, redirect_stderr(StringIO()):
                cli.main(list(map(str, ["ask", *self.args, *self.ask, *duplicate])))
            self.assertEqual(error.exception.code, 3)

    def test_replay_all_arms_and_reject_recalculated_scores_or_traces(self):
        worker = OfflineDouble()
        with patch.object(cli.native, "session", return_value=nullcontext(worker)) as launch:
            got = call(0, "study", *self.args, *self.native)
            record = got["groups"]["first"]
            self.assertEqual((record["cases"], record["answerable"], record["questions_matched"]), (20, 11, 20))
            self.assertEqual(len(worker.calls), 11)
            self.assertEqual(record["totals"]["copy_mention"]["without_basis"], 10)
            self.assertEqual(record["totals"]["initial_only"]["correct_anchored"], 4)
            self.assertEqual(record["totals"]["guided_sdk"], record["totals"]["guided"])
            self.assertEqual(record["totals"]["guided_sdk"]["reads"], 17)
            self.assertEqual(record["totals"]["generic_fixed"]["reads"], 33)
            path = self.out / "study.json"
            args = ["check-study", *self.args, "--file", path, "--expect-sha256"]
            self.assertFalse(call(0, *args, got["study_sha256"])["sdk_dispatched"])
            saved = json.loads(path.read_bytes())
            page = self.out / "index.html"
            original = page.read_bytes()
            self.assertEqual(original.count(b"<details>"), 20)
            self.assertNotIn(b"<script", original)
            self.assertIn(b"openJiuwen", original)
            checked = [*args, got["study_sha256"], "--page", page]
            self.assertTrue(call(0, *checked)["page_checked"])
            page.write_bytes(original.replace(b"Booking confirmed", b"Changed decision"))
            self.assertEqual(call(3, *checked)["reason"], "PAGE_MISMATCH")
            for attack in ("totals", "decision", "missing", "extra", "foreign", "number"):
                bad = deepcopy(saved)
                group = bad["groups"]["first"]
                rows = group["trials"]
                if attack == "totals":
                    group["totals"]["guided"]["reads"] -= 1
                elif attack == "decision":
                    rows[1]["trace"]["proposal"] = "confirmed"
                elif attack == "missing":
                    rows.pop()
                elif attack == "extra":
                    rows[3]["trace"] = rows[0]["trace"]
                elif attack == "foreign":
                    rows[1]["trace"] = rows[0]["trace"]
                else:
                    rows[0]["arms"]["guided"]["turn"] = True
                path.write_bytes(canonical(bad))
                call(3, *args, digest(bad))
            launch.assert_called_once()

    def test_surplus_success_does_not_change_the_second_trio(self):
        rows, cases = [], []
        for n, i in enumerate([0, 1, 2, 0, 1, 2, 0], 1):
            row = deepcopy(self.doc["rows"][i])
            row["origin"].update(turn=n, events_sha256=digest(n))
            rows.append(row)
            cases.append(self.batch.review["cases"][i] | {"turn": n, "events_sha256": digest(n)})
        groups = dict(question_study.groups({"rows": rows}, cases))
        self.assertEqual([t[4]["turn"] for t in groups["transfer"][:3]], [4, 5, 6])
        with self.assertRaisesRegex(ValueError, "NEED_THREE_OUTCOMES"):
            list(question_study.groups({"rows": rows[:2]}, cases[:2]))


def browser_sample(out):
    fixture = sessions.CompetitionStartupTests()
    try:
        session, pin = fixtures.seal(fixture)
        result = call(0, "study", "--session", session, "--expect-manifest-sha256", pin, "--out", out)
        print(json.dumps({"html": str(out / "index.html"), "pin": result["study_sha256"]}))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser":
        browser_sample(Path(sys.argv[2]))
    else:
        unittest.main()
