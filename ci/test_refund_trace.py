"""A receipt can agree with every finance record and still belong to another request."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_timeout_experiment as sessions
from ci.test_refund_origin import seal, source
from community.openjiuwen import refund_combined as joint, refund_ledger as ledger
from demo import refund_origin as cli
from integrations.openjiuwen.inquiry import refund_origin as origin, refund_trace as trace


def anchors(pins):
    return [value for name in trace.ANCHORS for value in (f"--expect-{name}-sha256", pins[name])]


def files(path):
    return {p.relative_to(path): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def exercise(folder, pin, output):
    args = ["trace-example", *source(folder, pin), "--other-turn", "1", "--portable", "--out", str(output)]
    return cli.run(cli.arguments().parse_args(args))


class RefundTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sandbox = TemporaryDirectory(prefix="Check both originals ")
        cls.addClassCleanup(sandbox.cleanup)
        root = Path(sandbox.name)
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        cls.folder, cls.pin = seal(fixture)
        cls.target = origin.identify(cls.folder, cls.pin, 1, 2500)
        cls.scope = source(cls.folder, cls.pin, 1)
        cls.samples = trace.examples(cls.target, 2)
        cls.home, cls.partner = joint.split(*cls.samples["matched"])
        cls.match = joint.Joint(cls.home, cls.partner, cls.home.extend(joint.prepare(cls.home, cls.partner)))
        left, right = joint.split(*cls.samples["short"])
        cls.short = joint.Joint(left, right, left.extend(joint.prepare(left, right)))
        cls.original = root / "finance"
        cls.short.save(cls.original)
        cls.flags = anchors(trace.check(cls.target, cls.short)["anchors"])
        args = ["trace", *cls.scope, "--joint", str(cls.original), *cls.flags, "--out", str(root / "checked")]
        cls.received = cli.run(cli.arguments().parse_args(args))

    def setUp(self):
        self.out = Path(self.enterContext(TemporaryDirectory(prefix="Recheck trace "))) / "new"

    def call(self, expected, *args):
        with redirect_stdout(StringIO()) as output:
            code = cli.main(list(map(str, args)))
        result = json.loads(output.getvalue())
        self.assertEqual(code, expected, result)
        self.assertFalse(result["writes_authorized"])
        return result

    def test_joint_approval_gap_survives_an_otherwise_identical_origin_check(self):
        ordinary = trace.check(self.target, self.match)
        self.assertFalse(ordinary["review"])
        got = self.received["records"]["received"]
        self.assertEqual(ordinary["finance"]["report_sha256"], got["finance"]["report_sha256"])
        self.assertEqual(got["disputes"], [])
        self.assertEqual(got["finance"]["over_cap"][0]["excess_minor"], 1)
        self.assertEqual(self.received["status"], "REVIEW_REQUIRED")
        self.assertFalse(self.received["original_hold"])
        self.assertEqual(self.received["sdk_calls"], [])
        folder = Path(self.received["folder"])
        self.assertEqual(files(folder / "received"), files(self.original))
        with patch.object(cli.native, "session", side_effect=AssertionError):
            seen = self.call(2, "verify-trace", *self.scope, "--folder", folder,
                             "--expect-trace-sha256", self.received["trace_sha256"], *self.flags)
        self.assertEqual(seen, self.received)

    def test_all_three_use_the_wrong_receipt_even_though_the_ledger_and_journal_match(self):
        left, right = joint.split(*self.samples["substituted"])
        packet = joint.Joint(left, right, left.extend(joint.prepare(left, right)))
        result = trace.reconcile(self.target, {"received": packet})
        item = result["records"]["received"]
        self.assertFalse(item["finance"]["review"])
        self.assertFalse(result["original_hold"])
        self.assertTrue(result["review"])
        self.assertEqual(item["disputed_rows"], 5)
        self.assertEqual(item["disputed_ids"], [self.target.by_turn[2][0]])
        self.assertEqual([(i["slot"], i["rows"], i["belongs_to_turn"]) for i in item["disputes"]],
                         [("previous", [1], 2), ("current", [1, 2], 2), ("journal", [1, 2], 2)])
        self.assertTrue(all(i["fields"] == ["receipt"] for i in item["disputes"]))
        self.assertNotIn(self.target.by_turn[2][1], str(result))

    def test_missing_journal_is_a_request_and_not_an_invented_row_conflict(self):
        partial = joint.Joint(self.home, self.home, self.home)
        item = trace.check(self.target, partial)
        self.assertEqual(item["finance"]["missing"].keys(), {"journal"})
        self.assertEqual(item["rows"], {"previous": 1, "current": 2})
        self.assertTrue(item["review"])
        self.assertEqual((item["disputes"], item["disputed_ids"], item["disputed_rows"]), ([], [], 0))
        self.assertEqual(item["finance"]["report_sha256"], self.received["records"]["received"]["finance"]["report_sha256"])


    def test_journal_alone_can_reveal_another_turn_and_cannot_clear_missing_exports(self):
        _, right = joint.split(*self.samples["substituted"])
        item = trace.check(self.target, joint.Joint(right, right, right))
        self.assertEqual(item["finance"]["missing"].keys(), {"previous", "current"})
        self.assertEqual(item["rows"], {"journal": 2})
        self.assertEqual(item["disputed_rows"], 2)
        self.assertEqual(item["disputes"][0]["belongs_to_turn"], 2)

    def test_journal_variants_use_their_original_positions_and_are_not_collapsed_by_id(self):
        raw, journal = self.samples["matched"]
        doc = ledger.plugins.decode(journal)
        doc["entries"][1][-1] += 1
        left, right = joint.split(raw, ledger.encode(doc))
        packet = joint.Joint(left, right, left.extend(joint.prepare(left, right)))
        item = trace.check(self.target, packet)
        self.assertIn("JOURNAL_REVIEW", item["finance"]["issues"])
        self.assertEqual(item["disputed_rows"], 1)
        self.assertEqual(item["disputes"][0]["rows"], [2])
        self.assertEqual(item["disputes"][0]["reason"], "RECEIPT_FIELDS")
        self.assertEqual(item["disputes"][0]["fields"], ["minor"])

    def test_post_close_receipt_does_not_lift_hold_or_change_refused_config_proposal(self):
        selected = origin.identify(self.folder, self.pin, 2, 2500)
        left, right = joint.split(*trace.examples(selected, 1)["matched"])
        packet = joint.Joint(left, right, left.extend(joint.prepare(left, right)))
        result = trace.reconcile(selected, {"received": packet})
        self.assertFalse(result["records"]["received"]["review"])
        self.assertTrue(result["review"] and result["original_hold"])
        self.assertTrue(result["decision"]["refused_config_proposal"])
        self.assertEqual(result["decision"]["controller_verdict"], "UNKNOWN_PENDING")
        self.assertEqual(result["decision"]["refund_retries"], 0)
        self.assertFalse(result["writes_authorized"])


    def test_rollback_unknown_receipt_and_missing_entry_are_distinct(self):
        rollback = origin.identify(self.folder, self.pin, 3, 2500)
        self.assertEqual(origin.check_rows(rollback, "journal", []), [])
        rolled = origin.check_rows(rollback, "journal", [self.target.expected])[0]
        self.assertEqual((rolled["reason"], rolled["belongs_to_turn"]), ("RECEIPT_DESPITE_ROLLBACK", 1))
        unknown = ["UNREGISTERED", *self.target.expected[1:]]
        self.assertEqual(origin.check_rows(self.target, "journal", [unknown])[0]["reason"], "UNRECOGNIZED_RECEIPT")
        self.assertEqual(origin.check_rows(self.target, "journal", [])[0]["reason"], "RECEIPT_MISSING")

    def test_joint_trace_rejects_missing_exchanged_and_changed_pins(self):
        verify = ["verify-trace", *self.scope, "--folder", self.received["folder"],
                  "--expect-trace-sha256", self.received["trace_sha256"]]
        self.assertEqual(self.call(3, *verify)["reason"], "FINANCE_PINS_REQUIRED")
        self.assertEqual(self.call(3, *verify, *self.flags, "--other-turn", 2)["reason"], "UNEXPECTED_FINANCE_PINS")
        for i, reason in [(1, "HOME_WRONG_AUDIT"), (3, "HOME_WRONG_PROGRESS"),
                          (5, "PARTNER_WRONG_PROGRESS"), (7, "WRONG_COMBINED")]:
            flags = self.flags.copy()
            flags[i] = "0" * 64
            self.assertEqual(self.call(3, *verify, *flags)["reason"], reason)
        self.assertEqual(self.call(3, *verify[:-1], "0" * 64, *self.flags)["reason"], "WRONG_TRACE")

    def test_wrong_request_and_mislabelled_exercise_cannot_borrow_real_finance_records(self):
        with self.assertRaisesRegex(ValueError, "WRONG_SESSION_TERMS"):
            trace.check(origin.identify(self.folder, self.pin, 2, 2500), self.short)
        with self.assertRaisesRegex(ValueError, "EXERCISE_ORIGINALS"):
            trace.reconcile(self.target, {k: self.match for k in trace.EXERCISE}, 2)
        with self.assertRaisesRegex(ValueError, "SINGLE_HANDOFF"):
            trace.reconcile(self.target, {k: self.match for k in trace.EXERCISE})

    def test_invalid_control_and_ambiguous_threshold_stop_before_session_or_output(self):
        with patch.object(cli.native, "session", side_effect=AssertionError):
            for cap, other, reason in [(2500, 3, "CONTROL_TURN"), (2500, 1, "CONTROL_TURN"),
                                       (2499, 2, "CAP_MUST_EQUAL_REQUEST")]:
                got = self.call(3, "trace-example", *source(self.folder, self.pin, 1, cap), "--other-turn", other,
                                "--sdk-python", sys.executable, "--out", self.out)
                self.assertEqual(got["reason"], reason)
                self.assertFalse(self.out.exists())

    def test_rehashing_altered_trace_does_not_clear_approval_gap_or_edit_the_page(self):
        folder = copytree(self.received["folder"], self.out)
        doc = folder / "trace.json"
        raw = doc.read_bytes()
        altered = json.loads(raw)
        altered["records"]["received"]["finance"]["over_cap"] = []
        altered["review"] = False
        doc.write_bytes(ledger.encode(altered))
        verify = ["verify-trace", *self.scope, "--folder", folder, *self.flags, "--expect-trace-sha256"]
        # The unmodified packet was fully checked on receipt. Isolate the outer binding here.
        with patch.object(joint, "verified", return_value=self.short):
            self.assertEqual(self.call(3, *verify, ledger.digest(doc.read_bytes()))["reason"], "TRACE_MISMATCH")
            doc.write_bytes(raw)
            (folder / "index.html").write_bytes(b"OK")
            self.assertEqual(self.call(3, *verify, ledger.digest(raw))["reason"], "TRACE_PAGE")

    def test_invalid_inputs_never_overwrite_evidence_or_start_a_new_sdk_check(self):
        before = files(self.original)
        with patch.object(cli.native, "session", side_effect=AssertionError):
            for folder in [self.original / "child", self.folder / "child", self.original]:
                self.call(3, "trace", *self.scope, *self.flags, "--joint", self.original, "--out", folder)
        self.assertEqual(files(self.original), before)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
            cli.main(["trace", *self.scope, *self.flags, "--joint", "first", "--joint", "second", "--out", "out"])
        self.assertEqual(error.exception.code, 3)

    def test_changes_during_transfer_prevent_a_trace_receipt(self):
        folder = copytree(self.original, self.out)
        dest = folder.parent / "result"
        (folder / "home/index.html").write_bytes(b"Changed since read")
        with patch.object(joint, "verified", return_value=self.short):
            result = self.call(3, "trace", *self.scope, *self.flags, "--joint", folder, "--out", dest)
        self.assertEqual(result["reason"], "SOURCE_CHANGED")
        self.assertFalse((dest / "run.json").exists())
        self.assertFalse((dest / "trace/trace.json").exists())


def browser_sample(dest):
    fixture = sessions.CompetitionStartupTests()
    try:
        folder, pin = seal(fixture)
        print(json.dumps(exercise(folder, pin, dest)))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser":
        browser_sample(Path(sys.argv[2]))
    else:
        unittest.main()
