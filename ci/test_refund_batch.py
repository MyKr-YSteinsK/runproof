"""A finance handoff must account for every upstream request, including requests with no submission."""
from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_refund_origin as fixtures, test_timeout_experiment as sessions
from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from demo import refund_batch as cli, refund_batch_view, refund_origin as single
from integrations.openjiuwen.inquiry import refund_origin as origin, roster
from integrations.openjiuwen.inquiry.sources import digest


def common(folder, pin, cap=2500):
    return ["--session", folder, "--expect-manifest-sha256", pin, "--cap-minor", cap]


def incoming(rows):
    return [arg for row in rows for arg in ("--item", row["ticket"], row["ticket_sha256"],
                                             row["exports"], row["register_sha256"])]


def expected(rows):
    return [arg for row in rows for arg in ("--expected", row["ticket_sha256"], row["register_sha256"],
                                             row["report_sha256"])]


def raw_call(code, *args):
    out = StringIO()
    with redirect_stdout(out):
        actual = cli.main(list(map(str, args)))
    result = json.loads(out.getvalue())
    if actual != code or result["writes_authorized"] or result["provider_requests"]:
        raise AssertionError((code, actual, result))
    return result


def sample(args, folder, variant="wrong"):
    return raw_call(0, "sample", *args, "--variant", variant, "--out", folder)["items"]


def inspect(args, rows, out, exit_code=2):
    return raw_call(exit_code, "inspect", *args, *incoming(rows), "--portable", "--out", out)


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in Path(folder).rglob("*") if p.is_file()}


class RefundBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(cls.fixture.doCleanups)
        cls.session, cls.pin = fixtures.seal(cls.fixture)
        cls.args = common(cls.session, cls.pin)
        cls.rows = sample(cls.args, cls.session.parent / "inbox")
        cls.checked = inspect(cls.args, cls.rows, cls.session.parent / "checked")
        cls.folder = Path(cls.checked["folder"])
        cls.doc = json.loads((cls.folder / "batch.json").read_bytes())
        cls.sdk = ["--sdk-python", sys.executable]

    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory(prefix="Receipt inbox ")))
        self.out = self.tmp / "output"

    def verify(self, code, folder, *, key=None, rows=None):
        return raw_call(code, "verify", *self.args, "--folder", folder,
                        "--expect-batch-sha256", key or self.checked["batch_sha256"],
                        *expected(rows if rows is not None else self.checked["received"]))

    def test_inventory_missing_submission_and_original_hold_are_independent(self):
        stock, _ = roster.prepare((self.session, self.pin), [])
        self.assertEqual(self.doc["roster_sha256"], digest(stock))
        self.assertEqual(self.doc["counts"], dict(total=3, received=2, clear=1, review=1, missing=1))
        first, second, third = self.doc["items"]
        self.assertEqual([r["ticket_sha256"] for r in self.doc["items"]], [r["ticket"] for r in stock["items"]])
        self.assertEqual([r["status"] for r in [first, second, third]], ["CHECKED", "REVIEW_REQUIRED", "NOT_RECEIVED"])
        self.assertEqual((second["other_turns"], second["ledger_holds"], second["finding_at_decision"]),
                         ([1], [], "UNRESOLVED"))
        self.assertNotIn("calls", third)
        self.assertFalse((self.folder / "turn-03").exists())
        self.assertEqual(self.checked["calls"], 8)
        self.assertEqual(self.verify(2, self.folder, rows=self.checked["received"][::-1]), self.checked)

    def test_reversed_submissions_recreate_the_same_batch_and_standalone_proofs(self):
        checked = inspect(self.args, self.rows[::-1], self.out)
        self.assertEqual(files(checked["folder"]), files(self.folder))
        for turn, row in enumerate(self.rows, 1):
            cmd = list(map(str, ["inspect", *self.args, "--turn", turn, "--source", row["exports"], "--portable",
                                 "--expect-register-sha256", row["register_sha256"], "--out", self.tmp / str(turn)]))
            alone = single.run(single.arguments().parse_args(cmd))
            self.assertEqual(files(alone["folder"]), files(self.folder / f"turn-{turn:02}"))

    def test_partial_exports_are_received_but_missing_requests_are_not_counted_as_checked(self):
        rows = sample(self.args, self.tmp / "partial", "missing")
        got = inspect(self.args, [rows[1]], self.out)
        self.assertEqual(got["counts"], dict(total=3, received=1, missing=2, review=1, clear=0))
        self.assertEqual(got["calls"], 1)
        doc = json.loads((Path(got["folder"]) / "batch.json").read_bytes())
        self.assertEqual(doc["items"][1]["missing_exports"], ["current"])
        self.assertIn("请补交本期导出", Path(got["html"]).read_text("utf8"))
        got = inspect(self.args, [self.rows[0]], self.tmp / "only-first")
        self.assertEqual(got["counts"], dict(total=3, received=1, missing=2, review=0, clear=1))
        self.assertEqual(got["status"], "REVIEW_REQUIRED")

    def test_empty_exports_after_rollback_are_distinct_from_a_conflicting_receipt_and_a_missing_file(self):
        rollback = origin.identify(self.session, self.pin, 3, 2500)
        claim = ["T1", *rollback.terms["requests"][0]]
        for previous, current, text in (([], [], "两版都没有入账行"), ([], [claim], "回滚后仍列出回执"),
                                        (None, [], "请补交上次导出")):
            check = origin.reconcile(rollback, [fixtures.report_for(rollback, previous, current)])
            row = cli.row_for(3, self.doc["items"][2]["ticket_sha256"], rollback, check)
            self.assertEqual(row["status"], "REVIEW_REQUIRED")
            message = refund_batch_view.reason(row)
            self.assertIn(text, message)
            self.assertNotIn("请求不符", message)
            self.assertEqual("两版都没有入账行" in message, previous == current == [])

    def test_an_aligned_second_receipt_does_not_clear_the_unknown_decision(self):
        rows = sample(self.args, self.tmp / "aligned", "aligned")
        got = inspect(self.args, rows, self.out)
        second = json.loads((Path(got["folder"]) / "batch.json").read_bytes())["items"][1]
        self.assertEqual(second["origin_issues"], 0)
        self.assertEqual(second["ledger_holds"], [])
        self.assertEqual(second["status"], "REVIEW_REQUIRED")
        self.assertIn("事后找到回执", Path(got["html"]).read_text("utf8"))

    def test_complete_cohort_needs_every_original_and_the_explicit_cap(self):
        folder = self.session.parent / "both-confirmed"
        code, result = self.fixture.interactive(folder, "A follow\nA follow\nfinish\n")
        self.assertEqual(code, 0)
        for cap, code in [(2500, 0), (2499, 2)]:
            args = common(folder, result[-1]["manifest_sha256"], cap)
            rows = sample(args, self.tmp / f"in-{cap}", "aligned")
            got = inspect(args, rows, self.tmp / f"out-{cap}", code)
            self.assertEqual(got["counts"]["clear"], 2 if code == 0 else 0)
            self.assertEqual(got["counts"]["review"], 0 if code == 0 else 2)
            check = raw_call(code, "verify", *args, "--folder", got["folder"],
                             "--expect-batch-sha256", got["batch_sha256"], *expected(got["received"]))
            self.assertEqual(check, got)
            wrong = dict(self.rows[1], ticket=rows[1]["ticket"], ticket_sha256=rows[1]["ticket_sha256"])
            bad = raw_call(3, "inspect", *self.args, *incoming([self.rows[0], wrong]), "--out", self.out, *self.sdk)
            self.assertEqual((bad["input_number"], bad["reason"]), (2, "TICKET_OUTSIDE_SESSION"))

    def test_late_invalid_or_duplicate_submissions_never_start_the_first_tool(self):
        one, two = self.rows
        mixed = dict(two, exports=one["exports"], register_sha256=one["register_sha256"])
        other = sample(self.args, self.tmp / "another", "aligned")[1]
        self.assertNotEqual(other["register_sha256"], two["register_sha256"])
        with patch.object(cli.native, "session") as launch, patch.object(finance, "evaluate") as evaluate:
            for first, last, reason in (
                (one, one, "REPEATED_REQUEST"), (two, other, "REPEATED_REQUEST"),
                (one, mixed, "WRONG_SESSION_TERMS"), (one, dict(two, ticket=one["ticket"]), "WRONG_TICKET"),
                (one, dict(two, register_sha256="0" * 64), "WRONG_REGISTER"),
            ):
                bad = raw_call(3, "inspect", *self.args, *incoming([first, last]), *self.sdk, "--out", self.out)
                self.assertEqual((bad["input_number"], bad["reason"]), (2, reason))
            self.assertFalse(self.out.exists())
            launch.assert_not_called()
            evaluate.assert_not_called()

    def test_one_worker_two_isolated_invocations_with_no_original_ticket_or_business_paths(self):
        marker = object()
        with patch.object(cli.native, "session", return_value=nullcontext(marker)) as launch, \
                patch.object(cli.native, "run_session", side_effect=lambda _, case: ledger.replay(case)) as run:
            got = raw_call(2, "inspect", *self.args, *incoming(self.rows[::-1]), *self.sdk, "--out", self.out)
        launch.assert_called_once()
        self.assertEqual(run.call_count, 2)
        for call, row in zip(run.call_args_list, self.rows, strict=True):
            self.assertIs(call.args[0], marker)
            raw = finance.folder_bytes(Path(row["exports"]))
            self.assertEqual(call.args[1], ledger.load_case(raw, row["register_sha256"]))
            self.assertNotIn(row["ticket_sha256"], json.dumps(call.args[1]))
        self.assertEqual(files(got["folder"]), files(self.folder))
        html = Path(got["html"]).read_text("utf8")
        self.assertNotIn(str(self.tmp), html)
        self.assertNotIn(str(self.session), html)

    def test_bad_second_dispatch_and_failed_final_audit_leave_no_successful_handoff(self):
        @contextmanager
        def fail_close():
            yield object()
            raise ValueError("SDK_BOUNDARY")

        with patch.object(cli.native, "session", return_value=nullcontext(object())), \
                patch.object(cli.native, "run_session", side_effect=lambda _, case: (
                    ledger.replay(case) if case["register"]["window"] == "AFTER-1" else [])):
            got = raw_call(3, "inspect", *self.args, *incoming(self.rows[::-1]), *self.sdk, "--out", self.out)
        self.assertEqual((got["input_number"], got["reason"]), (1, "NATIVE_REPLAY_MISMATCH"))
        with patch.object(cli.native, "session", return_value=fail_close()), \
                patch.object(cli.native, "run_session", side_effect=lambda _, case: ledger.replay(case)):
            got = raw_call(3, "inspect", *self.args, *incoming(self.rows), *self.sdk, "--out", self.tmp / "audit")
        self.assertEqual(got["reason"], "SDK_BOUNDARY")
        for out in (self.out, self.tmp / "audit"):
            self.assertFalse((out / "handoff").exists())
            self.assertFalse((out / "run.json").exists())

    def test_replacing_the_first_original_during_the_last_check_invalidates_every_item(self):
        rows = sample(self.args, self.tmp / "other")
        path = Path(rows[0]["exports"]) / "current.json"
        original = finance.evaluate

        def change(raw, case, **options):
            result = original(raw, case, **options)
            if case["register"]["window"] == "AFTER-2":
                path.write_bytes(path.read_bytes() + b" ")
            return result

        with patch.object(finance, "evaluate", side_effect=change):
            got = inspect(self.args, rows, self.out, 3)
        self.assertEqual((got["reason"], got["input_number"]), ("EXPORT_CHANGED", 1))
        self.assertFalse((self.out / "handoff").exists())

    def test_receiver_needs_all_independent_pins_even_if_an_altered_index_is_rehashed(self):
        one, two = self.checked["received"]
        for rows in ([one], [two, two], [one, dict(two, report_sha256=one["report_sha256"])],
                     [one, dict(two, register_sha256=one["register_sha256"])]):
            self.verify(3, self.folder, rows=rows)
        changed = copytree(self.folder, self.tmp / "altered")
        doc = json.loads((changed / "batch.json").read_bytes())
        doc["counts"]["missing"] = 0
        doc["items"][2]["status"] = "CHECKED"
        raw = ledger.encode(doc)
        (changed / "batch.json").write_bytes(raw)
        self.assertEqual(self.verify(3, changed)["reason"], "WRONG_BATCH")
        self.assertEqual(self.verify(3, changed, key=ledger.digest(raw))["reason"], "BATCH_CHANGED")

    def test_receiver_refuses_missing_originals_changed_pages_and_extra_paths(self):
        for i, name in enumerate(("index.html", "turn-02/index.html", "turn-01/ledger-1/current.json",
                                  "turn-02/ledger-1/index.html", "extra.txt", "turn-01/ledger-1/unrelated")):
            folder = copytree(self.folder, self.tmp / str(i))
            file = folder / name
            file.write_bytes((file.read_bytes() if file.exists() else b"") + b" ")
            self.verify(3, folder)
        folder = copytree(self.folder, self.tmp / "lost")
        (folder / "turn-02/ledger-1/current.json").unlink()
        self.verify(3, folder)

    def test_receiver_rechecks_earlier_attachments_when_later_items_finish(self):
        folder = copytree(self.folder, self.tmp / "later")
        original = single.verify

        def change(where, *args):
            check = original(where, *args)
            if where.name == "turn-02":
                (folder / "turn-01/link.json").write_bytes(b"changed")
            return check

        with patch.object(single, "verify", side_effect=change):
            self.assertEqual(self.verify(3, folder)["reason"], "HANDOFF_CHANGED")

    def test_repeated_limits_duplicate_flags_unsafe_outputs_and_oversize_batches_fail(self):
        for extra, path in ((["--portable"], self.out), (["--ledger", "X"], self.out),
                            ([], Path(self.rows[0]["exports"]) / "nested"), ([], self.tmp)):
            raw_call(3, "inspect", *self.args, *incoming(self.rows), "--portable", *extra, "--out", path)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exit_code:
            cli.main(list(map(str, ["sample", *self.args, "--cap-minor", 1, "--variant", "wrong", "--out", self.out])))
        self.assertEqual(exit_code.exception.code, 3)
        self.assertEqual(inspect(self.args, self.rows * 19, self.out, 3)["reason"], "INTAKE_SIZE")
        self.assertFalse(self.out.exists())


def browser_sample(dest):
    fixture = sessions.CompetitionStartupTests()
    try:
        folder, pin = fixtures.seal(fixture)
        args = common(folder, pin)
        rows = sample(args, dest / "in")
        print(json.dumps(inspect(args, rows[::-1], dest / "checked")))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--browser":
        browser_sample(Path(sys.argv[2]))
    else:
        unittest.main()
