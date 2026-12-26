"""Choose a refund from a trusted handoff, never from the receipt under investigation."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ci import test_refund_origin as fixtures, test_timeout_experiment as sessions
from ci.test_refund_ledger import checked, edit_file
from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from demo import refund_origin as cli
from integrations.openjiuwen.inquiry import imports, refund_origin as origin, ticket
from integrations.openjiuwen.inquiry.samples import sample
from integrations.openjiuwen.inquiry.sources import canonical, digest


class RefundIntakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = sessions.CompetitionStartupTests()
        cls.addClassCleanup(fixture.doCleanups)
        cls.folder, cls.pin = fixtures.seal(fixture)
        cls.selected = origin.identify(cls.folder, cls.pin, 2, 2500)
        cls.source, cls.ref = imports.refund(cls.folder, cls.pin, 2)
        cls.aligned, cls.disputed = origin.controls(cls.selected, 1)

    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory(prefix="Refund intake ")))
        self.common = ["--session", self.folder, "--expect-manifest-sha256", self.pin]
        self.cap = ["--cap-minor", 2500]
        self.original = self.packet(self.source, self.ref)
        self.by_request = ["--request-id", self.selected.expected[1]]
        self.by_events = ["--events-sha256", self.ref["events_sha256"]]
        self.sdk = ["--sdk-python", sys.executable]

    def packet(self, source, ref):
        raw = canonical(ticket.issue(source, origin=ref))
        key = ledger.digest(raw)
        path = self.tmp / (key + ".json")
        path.write_bytes(raw)
        return ["--ticket", path, key]

    def call(self, code, mode, *args):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(list(map(str, [mode, *self.common, *args]))), code, out.getvalue())
        result = json.loads(out.getvalue())
        self.assertFalse(result["writes_authorized"])
        self.assertIn(result["status"], {0: {"CHECKED", "LOCATED", "TERMS_ONLY"},
                                         2: {"REVIEW_REQUIRED", "REFERENCE_REQUIRED"}, 3: {"INVALID"}}[code])
        return result

    def exports(self, raw, name="incoming"):
        folder = self.tmp / name
        folder.mkdir()
        for slot, data in raw.items():
            (folder / (slot + ".json")).write_bytes(data)
        return ["--source", folder, "--expect-register-sha256", ledger.digest(raw["register"])]

    def test_weak_clues_ask_for_the_original_without_printing_choices_or_using_tools(self):
        amount = ["--amount-minor", 2500, "--currency", "CNY"]
        order = ["--order", self.selected.expected[2]]
        with patch.object(finance, "evaluate") as evaluate, patch.object(cli.native, "session") as launch:
            for clues in (amount, order, order + amount):
                result = self.call(2, "locate", *clues)
                self.assertEqual(result["candidate_count"], 3)
                self.assertEqual(result["next"], "ASK_FOR_ORIGINAL")
                self.assertIn("原工单", result["question"])
                self.assertEqual(set(result), {"status", "candidate_count", "next", "question",
                                               "provider_requests", "writes_authorized"})
                for private in [self.ref["events_sha256"], *self.selected.expected[:3], *self.selected.owner]:
                    self.assertNotIn(private, json.dumps(result))
            miss = self.call(2, "locate", "--amount-minor", 2499, "--currency", "CNY")
            self.assertEqual((miss["candidate_count"], miss["next"]), (0, "RECHECK_SCOPE"))
            evaluate.assert_not_called()
            launch.assert_not_called()

    def test_a_single_candidate_is_still_only_a_clue(self):
        batch = origin.batch(self.folder, self.pin)
        batch.requests[1][-1] = 4900
        with patch.object(origin, "batch", return_value=batch):
            got = self.call(2, "locate", "--amount-minor", 4900, "--currency", "CNY")
        self.assertEqual(got["candidate_count"], 1)
        self.assertNotIn("turn", got)

    def test_three_independent_anchors_resolve_the_same_turn_but_receipt_is_not_a_request(self):
        for selector in (self.original, self.by_request, self.by_events):
            result = self.call(0, "locate", *selector, "--amount-minor", 2500, "--currency", "CNY")
            self.assertEqual(result, {"status": "LOCATED", "turn": 2, "provider_requests": 0,
                                      "writes_authorized": False})
            self.assertEqual(self.call(0, "terms", *selector, *self.cap)["terms"], self.selected.terms)
            self.assertEqual(self.call(3, "locate", *selector, "--order", "OTHER")["reason"], "REFERENCE_CONFLICT")
        for selector in (["--request-id", self.selected.by_turn[1][0]], ["--events-sha256", "0" * 64]):
            self.assertEqual(self.call(3, "locate", *selector)["reason"], "REFERENCE_NOT_FOUND")

    def test_incomplete_weak_clues_and_duplicate_or_mixed_identifiers_fail(self):
        for clues in ([], ["--currency", "CNY"], ["--amount-minor", 2500],
                      ["--amount-minor", 0, "--currency", "CNY"], ["--amount-minor", 2500, "--currency", "cny"]):
            self.call(3, "locate", *clues)
        for args in (self.original * 2, self.original + self.by_events, self.by_request + ["--turn", 1],
                     self.by_request * 2, self.by_events * 2, ["--receipt", self.selected.expected[0]]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                cli.main(list(map(str, ["terms", *self.common, *self.cap, *args])))
            self.assertEqual(exc.exception.code, 3)

    def test_a_reissued_packet_must_still_match_both_event_and_original_projection(self):
        alternative, _ = imports.refund(self.folder, self.pin, 1)
        config = sample("config", 1)
        other = {"kind": "config", "intent_sha256": "a" * 64, "snapshot_sha256": "b" * 64,
                 "source_sha256": digest(config), "reason": "ORIGINAL_RECEIPT_AND_HISTORY_MATCH"}
        for source, identity, reason in (
            (config, other, "REFUND_TICKET_REQUIRED"), (self.source, None, "REFUND_TICKET_REQUIRED"),
            (self.source, dict(self.ref, manifest_sha256="b" * 64), "TICKET_SESSION"),
            (self.source, dict(self.ref, events_sha256="c" * 64), "TICKET_ORIGINAL"),
            (self.source, dict(self.ref, turn=1), "TICKET_ORIGINAL"),
            (alternative, dict(self.ref, source_sha256=digest(alternative)), "TICKET_ORIGINAL"),
        ):
            self.assertEqual(self.call(3, "locate", *self.packet(source, identity))["reason"], reason)
        self.assertEqual(self.call(3, "locate", "--ticket", self.original[1], "0" * 64)["reason"], "WRONG_TICKET")

    def test_wrong_target_or_budget_stops_before_launch_and_produces_no_handoff(self):
        target = self.tmp / "never"
        args = self.exports(self.disputed)
        wrong = self.packet(*imports.refund(self.folder, self.pin, 1))
        other = [*self.original, *self.cap, "--ledger", "OTHER", "--window", "LATER"]
        with patch.object(cli.native, "session") as launch, patch.object(finance, "evaluate") as evaluate:
            for selection in (wrong + self.cap, self.original + ["--cap-minor", 2499], other):
                got = self.call(3, "inspect", *selection, *args, *self.sdk, "--out", target)
                self.assertEqual(got["reason"], "WRONG_SESSION_TERMS")
            for i, (column, value) in enumerate(((0, "REQUEST"), (1, "ORDER"), (2, "USD"), (3, 2499))):
                raw = dict(self.disputed)
                edit_file(raw, "register", lambda reg: reg["requests"][0].__setitem__(column, value))
                got = self.call(3, "inspect", *self.original, *self.cap, *self.exports(raw, str(i)),
                                *self.sdk, "--out", target)
                self.assertEqual(got["reason"], "WRONG_SESSION_TERMS")
            self.call(3, "inspect", *self.original, *self.cap, *args[:-1], "f" * 64, *self.sdk, "--out", target)
            self.call(3, "inspect", *self.original, *self.cap, *args, *self.sdk, "--out", args[1] / "inside")
            launch.assert_not_called()
            evaluate.assert_not_called()
            self.assertFalse(target.exists())

    def test_missing_originals_limit_work_and_agent_only_gets_redacted_finance_input(self):
        expected = [item[1] for item in ledger.TOOLS.values()]
        for missing, count in (("current", 1), ("previous", 3), (None, 4)):
            raw = {key: data for key, data in self.aligned.items() if key != missing}
            with patch.object(cli.native, "session", return_value=nullcontext(object())), \
                    patch.object(cli.native, "run_session", side_effect=lambda _, case: ledger.replay(case)) as run:
                result = self.call(2, "inspect", *self.original, *self.cap, *self.sdk,
                                   *self.exports(raw, f"in-{count}"), "--out", self.tmp / f"out-{count}")
            run.assert_called_once()
            sent = run.call_args.args[1]
            self.assertEqual(sent, ledger.load_case(raw, ledger.digest(raw["register"])))
            for token in (self.pin, self.original[2], self.ref["events_sha256"], self.ref["source_sha256"]):
                self.assertNotIn(token, json.dumps(sent))
            self.assertEqual(result["calls"], expected[:count])
            self.assertTrue(result["original_hold"])
            self.assertEqual(result["statements"][0]["issues"],
                             [] if not missing else [{"slot": missing, "reason": "EXPORT_MISSING", "rows": []}])

    def test_direct_review_matches_retained_proof_byte_for_byte_and_verifies_with_other_anchor(self):
        proof = self.tmp / "proof"
        report = checked(self.disputed)
        finance.write_proof(proof, self.disputed, report)
        expected = ["--expect-report-sha256", ledger.digest(ledger.encode(report))]
        legacy = self.call(2, "receive", "--turn", 2, *self.cap, "--proof", proof, *expected, "--out", self.tmp / "old")
        direct = self.call(2, "inspect", *self.original, *self.cap, *self.exports(self.disputed),
                           "--portable", "--out", self.tmp / "direct")
        self.assertEqual(direct["ticket_sha256"], self.original[2])
        self.assertEqual(direct["link_sha256"], legacy["link_sha256"])
        self.assertEqual(direct["statements"], legacy["statements"])
        self.assertEqual([i["rows"] for i in direct["statements"][0]["issues"]], [[1], [1, 2]])

        def originals(folder):
            return {p.relative_to(folder): p.read_bytes() for p in Path(folder).rglob("*") if p.is_file()}

        self.assertEqual(originals(legacy["folder"]), originals(direct["folder"]))
        args = [*self.cap, "--folder", direct["folder"], "--expect-link-sha256", direct["link_sha256"]]
        self.assertEqual(self.call(2, "verify", *args, *self.by_events, *expected)["turn"], 2)
        self.assertEqual(self.call(3, "verify", *args, *self.original)["reason"], "FINANCE_PIN")
        self.call(3, "verify", *args, "--request-id", self.selected.by_turn[1][1], *expected)

    def test_changed_inputs_and_failed_execution_never_publish_a_handoff(self):
        args = self.exports(self.aligned)
        check = finance.evaluate
        for path, reason in ((args[1] / "current.json", "EXPORT_CHANGED"), (self.original[1], "TICKET_CHANGED")):
            original = path.read_bytes()

            def change(*values, **options):
                report = check(*values, **options)
                path.write_bytes(original + b" ")
                return report

            out = self.tmp / reason
            with patch.object(finance, "evaluate", side_effect=change):
                result = self.call(3, "inspect", *self.original, *self.cap, *args, "--portable", "--out", out)
            self.assertEqual(result["reason"], reason)
            self.assertFalse((out / "handoff").exists())
            path.write_bytes(original)
        with patch.object(cli.native, "session", return_value=nullcontext(object())), \
                patch.object(cli.native, "run_session", return_value=[]):
            out = self.tmp / "failed"
            got = self.call(3, "inspect", *self.original, *self.cap, *args, *self.sdk, "--out", out)
            self.assertEqual(got["reason"], "NATIVE_REPLAY_MISMATCH")
            self.assertFalse((out / "handoff").exists())


if __name__ == "__main__":
    unittest.main()
