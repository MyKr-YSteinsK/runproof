"""Prove receipt ownership independently of agreement between two finance exports."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_timeout_experiment as sessions
from ci.test_refund_ledger import checked, edit_file
from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from demo import refund_origin as cli, verify_refunds
from integrations.openjiuwen.inquiry import refund_origin as origin


def seal(fixture):
    fixture.setUp()
    fixture.offline_driver()
    folder = fixture.root.parent / "rpf-462" / "original"
    code, records = fixture.interactive(folder, "A follow\nC sequence\nB follow\nfinish\n")
    fixture.assertEqual(code, 0)
    return folder, records[-1]["manifest_sha256"]


def source(folder, pin, turn=2, cap=2500):
    return ["--session", str(folder), "--expect-manifest-sha256", pin, "--turn", str(turn), "--cap-minor", str(cap)]


def pair(folder, pin, dest):
    args = ["compare", *source(folder, pin), "--portable", "--other-turn", "1", "--out", str(dest)]
    return cli.run(cli.arguments().parse_args(args))


def report_for(selected, previous, current):
    raw = {}
    register = dict(selected.terms)
    for revision, (slot, rows) in enumerate((("previous", previous), ("current", current)), 1):
        data = ledger.encode({"ledger": register["ledger"], "window": register["window"],
                              "revision": revision, "receipts": rows or []})
        register[slot] = {"revision": revision, "sha256": ledger.digest(data)}
        if rows is not None:
            raw[slot] = data
    raw["register"] = ledger.encode(register)
    return raw, checked(raw)


class RefundOriginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        cls.folder, cls.pin = seal(fixture)
        cls.selected = origin.identify(cls.folder, cls.pin, 2, 2500)
        cls.result = pair(cls.folder, cls.pin, cls.folder.parent / "source-check")
        cls.handoff = Path(cls.result["folder"])
        cls.link = json.loads((cls.handoff / "link.json").read_bytes())

    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory(prefix="Receipt ownership ")))
        self.args = source(self.folder, self.pin)

    def call(self, code, *args):
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(cli.main(list(map(str, args))), code, output.getvalue())
        result = json.loads(output.getvalue())
        self.assertFalse(result["writes_authorized"])
        self.assertIn(result["status"], {0: {"CHECKED", "TERMS_ONLY"}, 2: {"REVIEW_REQUIRED"}, 3: {"INVALID"}}[code])
        return result

    def verify_pair(self, code, folder, pin=None, *, args=None):
        return self.call(code, "verify", *(args or self.args), "--folder", folder,
                         "--expect-link-sha256", pin or self.result["link_sha256"])

    def test_delayed_receipt_does_not_rewrite_the_earlier_stop(self):
        page = self.link
        self.assertEqual(page["decision"]["readback_at_decision"], "UNAVAILABLE")
        self.assertEqual(page["decision"]["controller_verdict"], "UNKNOWN_PENDING")
        self.assertTrue(page["decision"]["refused_config_proposal"])
        self.assertEqual(page["decision"]["refund_retries"], 0)
        self.assertTrue(page["original_hold"])
        self.assertEqual(page["after_close"]["status"], "RECEIPT_FOUND")
        self.assertEqual(page["issuer"], "NOT_ESTABLISHED")
        self.assertNotIn("session_id", page["decision"])
        self.assertEqual(page["cap_source"], "OPERATOR_EXERCISE_INPUT")
        self.assertEqual(self.verify_pair(2, self.handoff), self.result)

    def test_repeated_notices_pass_both_ledger_checks_but_belong_to_another_turn(self):
        correct, wrong = self.link["statements"]
        self.assertEqual([correct["ledger_review"], wrong["ledger_review"]], [False, False])
        self.assertEqual([correct["review"], wrong["review"]], [False, True])
        self.assertEqual(correct["issues"], [])
        self.assertEqual([(i["slot"], i["rows"], i["reason"], i["belongs_to_turn"], i["fields"])
                          for i in wrong["issues"]],
                         [("previous", [1], "OTHER_TURN", 1, ["receipt"]),
                          ("current", [1, 2], "OTHER_TURN", 1, ["receipt"])])
        for pos, item in enumerate((correct, wrong), 1):
            _, report = finance.verified(self.handoff / f"ledger-{pos}", item["report_sha256"])
            self.assertEqual(report["assessment"]["repeat_notifications"], 1)
            self.assertEqual(report["assessment"]["totals"][0]["observed_minor"], 2500)
            self.assertEqual(item["calls"], [v[1] for v in ledger.TOOLS.values()])

    def test_terms_show_one_request_and_independent_cap_without_disclosing_later_receipts(self):
        result = self.call(0, "terms", *source(self.folder, self.pin, cap=2499),
                           "--ledger", "MYBOOK", "--window", "AFTER")
        self.assertEqual(result["status"], "TERMS_ONLY")
        self.assertEqual(result["terms"], dict(self.selected.terms, ledger="MYBOOK", window="AFTER",
                                               orders=[[self.selected.expected[2], "CNY", 2499]]))
        for ref in self.selected.owner:
            self.assertNotIn(ref, json.dumps(result))
        self.assertNotIn(self.selected.by_turn[1][1], json.dumps(result))
        before = verify_refunds.review(self.folder, self.pin)
        self.assertNotIn("after", before["cases"][1])
        self.assertNotIn("receipt_id", json.dumps(before))

    def test_correct_receipt_on_a_verified_turn_can_clear_without_authorizing_a_write(self):
        first = origin.identify(self.folder, self.pin, 1, 2500)
        raw, report = report_for(first, [first.expected], [first.expected] * 2)
        proof = self.tmp / "finance"
        finance.write_proof(proof, raw, report)
        key = ledger.digest(ledger.encode(report))
        common = [*source(self.folder, self.pin, 1), "--expect-report-sha256", key]
        got = self.call(0, "receive", *common, "--proof", proof, "--out", self.tmp / "received")
        self.assertEqual(got["status"], "CHECKED")
        self.assertFalse(got["original_hold"])
        other = self.call(0, "verify", *common, "--folder", got["folder"], "--expect-link-sha256", got["link_sha256"])
        self.assertEqual(other, got)
        self.assertEqual({p.name: p.read_bytes() for p in proof.iterdir()},
                         {p.name: p.read_bytes() for p in (Path(got["folder"]) / "ledger-1").iterdir()})

    def test_received_proof_needs_an_independent_pin_and_preserves_the_hold(self):
        for n, item in enumerate(self.link["statements"], 1):
            proof = self.handoff / f"ledger-{n}"
            pin = item["report_sha256"]
            dest = self.tmp / str(n)
            got = self.call(2, "receive", *self.args, "--proof", proof, "--out", dest, "--expect-report-sha256", pin)
            self.assertTrue(got["original_hold"])
            self.assertEqual(got["statements"], [self.result["statements"][n - 1]])
            verify = ["verify", *self.args, "--folder", got["folder"], "--expect-link-sha256", got["link_sha256"]]
            self.assertEqual(self.call(2, *verify, "--expect-report-sha256", pin), got)
            for extra in [[], ["--expect-report-sha256", "0" * 64]]:
                self.assertEqual(self.call(3, *verify, *extra)["reason"], "FINANCE_PIN")

    def test_cap_is_not_implied_by_the_receipt(self):
        selected = origin.identify(self.folder, self.pin, 1, 2499)
        proof = report_for(selected, [selected.expected], [selected.expected])
        result = origin.reconcile(selected, [proof])
        entry = result["statements"][0]
        self.assertTrue(result["review"])
        self.assertEqual(entry["ledger_holds"], ["limits"])
        self.assertEqual(entry["issues"], [])
        self.assertIn("订单合计待核对", cli.render(result).decode())

    def test_missing_export_differs_from_empty_export_and_unknown_receipt(self):
        selected = self.selected
        row = selected.expected
        unknown = ["T-UNKNOWN", *row[1:]]
        for old, new, expected in (
            (None, [row], [("previous", "EXPORT_MISSING")]),
            ([row], None, [("current", "EXPORT_MISSING")]),
            ([], [], [("previous", "RECEIPT_MISSING"), ("current", "RECEIPT_MISSING")]),
            ([unknown], [unknown], [("previous", "UNRECOGNIZED_RECEIPT"), ("current", "UNRECOGNIZED_RECEIPT")]),
        ):
            with self.subTest(expected=expected):
                result = origin.reconcile(selected, [report_for(selected, old, new)])
                item = result["statements"][0]
                self.assertEqual([(i["slot"], i["reason"]) for i in item["issues"]], expected)
                self.assertTrue(item["review"])
                self.assertNotIn("回执与原件相符", cli.render(result).decode())

    def test_confirmed_rollback_with_and_without_finance_claim(self):
        rollback = origin.identify(self.folder, self.pin, 3, 2500)
        self.assertIsNone(rollback.expected)
        empty = origin.reconcile(rollback, [report_for(rollback, [], [])])
        self.assertEqual(empty["after_close"], {"status": "ROLLBACK_CONFIRMED", "receipt": None})
        self.assertEqual(empty["statements"][0]["issues"], [])
        self.assertTrue(empty["review"])  # Empty history cannot be compared by the existing plugin.
        self.assertIn("原操作已回滚", cli.render(empty).decode())
        row = [self.selected.expected[0], *rollback.terms["requests"][0]]
        claim = origin.reconcile(rollback, [report_for(rollback, [row], [row])])
        for issue in claim["statements"][0]["issues"]:
            self.assertEqual((issue["reason"], issue["belongs_to_turn"]), ("RECEIPT_DESPITE_ROLLBACK", 2))
        self.assertIn("导出却列了回执", cli.render(claim).decode())

    def test_all_variants_of_one_id_are_checked_on_both_exports(self):
        row = self.selected.expected
        wrong = [row[0], "Q", "O", "USD", 2499]
        result = origin.reconcile(self.selected, [report_for(self.selected, [wrong, row], [row, wrong, wrong])])
        item = result["statements"][0]
        self.assertEqual([i["rows"] for i in item["issues"]], [[1], [2, 3]])
        for issue in item["issues"]:
            self.assertEqual(issue["fields"], ["request", "order", "currency", "minor"])
            self.assertEqual(issue["reason"], "RECEIPT_FIELDS")
        self.assertIn("USD", cli.render(result).decode())

    def test_receipt_number_alone_is_not_enough_for_a_different_ledger_window_order_or_request(self):
        raw = origin.controls(self.selected, 1)[0]
        for field, value in (("requests", [["R", "O", "CNY", 2500]]), ("orders", [["O", "CNY", 2500]])):
            modified = dict(raw)
            edit_file(modified, "register", lambda doc: doc.update({field: value}))
            with self.assertRaisesRegex(ValueError, "WRONG_SESSION_TERMS"):
                origin.reconcile(self.selected, [(modified, checked(modified))])
        for scope in (["--ledger", "WRONG", "--window", self.selected.terms["window"]],
                      ["--ledger", self.selected.terms["ledger"], "--window", "WRONG"]):
            args = ["receive", *self.args, *scope, "--proof", self.handoff / "ledger-1",
                    "--expect-report-sha256", self.link["statements"][0]["report_sha256"], "--out", self.tmp / "bad"]
            self.assertEqual(self.call(3, *args)["reason"], "WRONG_SESSION_TERMS")
        self.assertFalse((self.tmp / "bad").exists())

    def test_incompatible_turn_cap_manifest_report_or_link_stops_replay(self):
        for args in [source(self.folder, self.pin, turn=1), source(self.folder, self.pin, cap=2501),
                     source(self.folder, "0" * 64)]:
            self.verify_pair(3, self.handoff, args=args)
        self.assertEqual(self.verify_pair(3, self.handoff, "0" * 64)["reason"], "WRONG_LINK")
        result = self.call(3, "receive", *self.args, "--proof", self.handoff / "ledger-1", "--expect-report-sha256",
                           self.link["statements"][1]["report_sha256"], "--out", self.tmp / "bad")
        self.assertEqual(result["reason"], "WRONG_REPORT")
        self.assertFalse((self.tmp / "bad").exists())

    def test_swapped_valid_proofs_still_fail_after_refreshing_the_hashes(self):
        folder = copytree(self.handoff, self.tmp / "changed")
        (folder / "ledger-1").rename(folder / "swap")
        (folder / "ledger-2").rename(folder / "ledger-1")
        (folder / "swap").rename(folder / "ledger-2")
        raw = ledger.encode(dict(self.link, statements=self.link["statements"][::-1]))
        (folder / "link.json").write_bytes(raw)
        self.assertEqual(self.verify_pair(3, folder, ledger.digest(raw))["reason"], "CONTROL_BYTES")

    def test_rehashed_decisions_pages_and_embedded_reports_are_independently_rechecked(self):
        for pos, (name, raw, reason) in enumerate([
            ("link.json", ledger.encode(dict(self.link, original_hold=False)), "LINK_MISMATCH"),
            ("index.html", b"Continue", "LINK_PAGE"),
            ("ledger-1/index.html", b"Continue", "PAGE_MISMATCH"),
            ("ledger-2/report.json", b"{}", "WRONG_REPORT"),
            ("ledger-2/current.json", b"{}", "SOURCE_BYTES"),
            ("extra.txt", b"extra", "HANDOFF_CONTENTS"),
        ]):
            with self.subTest(name=name):
                folder = copytree(self.handoff, self.tmp / str(pos))
                (folder / name).write_bytes(raw)
                result = self.verify_pair(3, folder, ledger.digest((folder / "link.json").read_bytes()))
                self.assertEqual(result["reason"], reason)

    def test_alias_collision_stops_even_when_the_selected_turn_is_valid(self):
        genuine = origin.alias
        for label, reason in (("T", "AMBIGUOUS_RECEIPT"), ("R", "AMBIGUOUS_REQUEST")):
            def changed(kind, raw):
                return "DUPLICATE" if kind == label else genuine(kind, raw)
            with patch.object(origin, "alias", side_effect=changed):
                self.assertEqual(self.call(3, "terms", *self.args)["reason"], reason)

    def test_missing_final_turn_attachment_blocks_every_database_read(self):
        changed = copytree(self.folder, self.folder.parent / "incomplete")
        (changed / "turns/03/order.sqlite").unlink()
        with patch.object(verify_refunds.session, "evidence") as evidence:
            result = self.call(3, "terms", *source(changed, self.pin, turn=1))
            evidence.assert_not_called()
        self.assertEqual(result["turn"], 3)

    def test_change_during_replay_prevents_handoff(self):
        changed = copytree(self.folder, self.folder.parent / "late")
        out = self.tmp / "untrusted"
        replay = finance.verified

        def move_original(folder, pin):
            result = replay(folder, pin)
            (changed / "turns/01/events.jsonl").write_bytes(b"changed")
            return result

        with patch.object(finance, "verified", side_effect=move_original):
            result = self.call(3, "receive", *source(changed, self.pin), "--proof", self.handoff / "ledger-1",
                               "--expect-report-sha256", self.link["statements"][0]["report_sha256"], "--out", out)
        self.assertEqual(result["turn"], 1)
        self.assertFalse((out / "handoff").exists())

    def test_invalid_dispatch_does_not_fall_back_to_portable(self):
        dest = self.tmp / "sdk"
        with patch.object(cli.native, "session", return_value=nullcontext(object())), \
                patch.object(cli.native, "run_session", return_value=None) as invoke:
            result = self.call(3, "compare", *self.args, "--other-turn", 1, "--sdk-python", sys.executable, "--out", dest)
        invoke.assert_called_once()
        self.assertEqual(result["reason"], "NATIVE_REPLAY_MISMATCH")
        self.assertFalse((dest / "handoff").exists())

    def test_bad_parameters_same_turn_rollback_and_existing_output_are_refused(self):
        target = self.tmp / "never"
        for more in (["--other-turn", 3], ["--other-turn", 2], ["--other-turn", 1, "--portable"],
                     ["--other-turn", 1, "--window", "X"]):
            self.call(3, "compare", *self.args, "--portable", "--out", target, *more)
        for turn, cap in [(0, 2500), (37, 2500), (4, 2500), (1, 0)]:
            self.call(3, "terms", *source(self.folder, self.pin, turn=turn, cap=cap))
        self.assertFalse(target.exists())
        for path, reason in [(self.folder / "new", "OUTPUT_INSIDE_INPUT"), (self.tmp, "OUTPUT_EXISTS")]:
            self.assertEqual(self.call(3, "compare", *self.args, "--portable", "--other-turn", 1,
                                       "--out", path)["reason"], reason)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            cli.main(["terms", *self.args, "--turn", "1"])
        self.assertEqual(error.exception.code, 3)


def browser_sample(dest):
    fixture = sessions.CompetitionStartupTests()
    try:
        folder, pin = seal(fixture)
        print(json.dumps(pair(folder, pin, dest)))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser":
        browser_sample(Path(sys.argv[2]))
    else:
        unittest.main()
