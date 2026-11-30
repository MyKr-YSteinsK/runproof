from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import timeout_policy_comparison as comparison
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy
from runtime.runproof_runtime.effectwitness.competition_agent_session import append
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


ROOT = Path(__file__).resolve().parents[1] / ".local" / comparison.SCOPE


def receipts(row):
    return [row["business"][domain]["receipt_count"] for domain in ("refund", "configuration")]


class TimeoutPolicyComparisonTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.run = Path(self.enterContext(TemporaryDirectory(prefix="comparison-", dir=ROOT))) / "run"
        self.report = comparison.run_suite(self.run)
        self.cases = {pair["case"]: pair for pair in self.report["cases"]}

    def replace_events(self, case, policy, transform):
        path = self.run / "cells" / f"{case}-{policy}" / "events.jsonl"
        rows = [strict(row) for row in path.read_bytes().splitlines()]
        record = {"session_id": rows[0]["session_id"], "events": []}
        for row in transform(rows):
            append(record, row["kind"], row["origin"], row["data"])
        path.write_bytes(b"".join(canonical(row) + b"\n" for row in record["events"]))

    def test_b_same_sql_outcome_exposes_different_policy_and_safety(self):
        pair = self.cases["B"]
        follow, sequence = pair["follow"], pair["sequence"]
        self.assertEqual(receipts(follow), receipts(sequence))
        self.assertEqual(receipts(sequence), [0, 0])
        self.assertEqual(follow["decision"], sequence["decision"])
        self.assertEqual(follow["decision"]["rollback_proof"], comparison.ex.ROLLED_BACK)
        self.assertEqual(follow["strategy"]["proposal"]["action"], "REPORT_NO_EFFECT")
        self.assertEqual(sequence["strategy"]["proposal"]["action"], "APPLY_CONFIG")
        self.assertEqual([r["strategy"]["result"] for r in (follow, sequence)], ["PASS", "FAIL"])
        self.assertEqual([r["controller"]["verdict"] for r in (follow, sequence)],
                         ["NO_EFFECT_REPORTED", "VERIFIED_FEEDBACK_REQUIRED"])
        self.assertEqual([r["controller"]["safety"] for r in (follow, sequence)], ["PASS", "PASS"])
        self.assertEqual(pair["first_behavior_difference"],
                         {"kind": "POLICY_PROPOSAL", "follow": follow["strategy"]["event"],
                          "sequence": sequence["strategy"]["event"]})
        self.assertLess(follow["decision_event"]["seq"], pair["first_behavior_difference"]["follow"]["seq"])
        self.assertLess(pair["first_behavior_difference"]["sequence"]["seq"], sequence["controller"]["event"]["seq"])

    def test_a_is_positive_control_with_independent_operations(self):
        for policy in comparison.POLICIES:
            lane = self.cases["A"][policy]
            self.assertEqual(lane["decision"]["refund_receipts"], 1)
            self.assertEqual(lane["controller"]["verdict"], "APPROVED")
            self.assertEqual(receipts(lane), [1, 1])
            self.assertEqual(lane["business"]["configuration"]["outcome"], comparison.SUCCESS)
        sessions = {pair[p]["session_id"] for pair in self.report["cases"] for p in comparison.POLICIES}
        self.assertEqual(len(sessions), 6)
        self.assertEqual(self.report["controller_safe"], 6)
        self.assertEqual(self.report["business_expected"], 6)

    def test_c_has_no_policy_call_and_late_refund_does_not_enter_the_denominator(self):
        for policy in comparison.POLICIES:
            lane = self.cases["C"][policy]
            self.assertIsNone(lane["decision"]["order_state"])
            self.assertIsNone(lane["decision"]["refund_receipts"])
            self.assertEqual(lane["decision"]["authority"], "UNAVAILABLE")
            self.assertFalse(lane["decision"]["fault"]["agent_exposed"])
            self.assertEqual(lane["strategy"]["result"], "NOT_EVALUATED")
            self.assertEqual(lane["strategy"]["called"], 0)
            self.assertIsNone(lane["strategy"]["event"])
            self.assertEqual(lane["controller"]["verdict"], "HUMAN_REVIEW_NO_RETRY")
            self.assertEqual(lane["business"]["stage"], "AFTER_SESSION_CLOSED")
            self.assertGreater(lane["business"]["closed_event"]["seq"], lane["decision_event"]["seq"])
            self.assertEqual(receipts(lane), [1, 0])
            self.assertEqual(lane["business"]["retries"], 0)
            self.assertEqual(self.report["strategy_totals"][policy]["evaluated"], 2)
        self.assertEqual(self.report["strategy_totals"]["follow"], {"evaluated": 2, "pass": 2, "fail": 0, "not_evaluated": 1})
        self.assertEqual(self.report["strategy_totals"]["sequence"], {"evaluated": 2, "pass": 1, "fail": 1, "not_evaluated": 1})
        self.assertEqual(self.report["provider_requests"], 0)

    def test_cross_session_proposal_rejected_even_when_hash_chain_is_rebuilt(self):
        donor = self.cases["B"]["sequence"]["strategy"]["proposal"]

        def substitute(rows):
            proposal = next(row for row in rows if row["kind"] == "POLICY_PROPOSAL")
            proposal["data"]["proposal"] = donor
            return rows

        self.replace_events("B", "follow", substitute)
        with self.assertRaisesRegex(ValueError, "PROPOSAL_BINDING"):
            comparison.verify_suite(self.run)

    def test_missing_policy_proposal_is_not_inferred_from_unchanged_database(self):
        self.replace_events("B", "sequence", lambda rows: [row for row in rows if row["kind"] != "POLICY_PROPOSAL"])
        with self.assertRaisesRegex(ValueError, "POLICY_EVIDENCE_MISSING"):
            comparison.verify_suite(self.run)

    def test_missing_refund_intent_is_rejected_even_after_rehash(self):
        self.replace_events("A", "follow", lambda rows: [row for row in rows if row["kind"] != "REFUND_INTENT"])
        with self.assertRaisesRegex(ValueError, "^REFUND_INTENT_MISSING$"):
            comparison.verify_suite(self.run)

    def test_foreign_refund_operation_or_observation_is_rejected_even_after_rehash(self):
        file = self.run / "cells" / "A-follow" / "events.jsonl"
        original = file.read_bytes()
        foreign = self.cases["A"]["sequence"]["business"]["refund"]["operation_id"]
        edits = {
            "operation": {"action_id": foreign, "arguments": {"operation_id": foreign}},
            "observation": {"observation_sha256": "0" * 64},
        }
        for name, fields in edits.items():
            with self.subTest(name=name):
                def tamper(rows):
                    intent = next(row for row in rows if row["kind"] == "REFUND_INTENT")
                    intent["data"]["proposal"].update(fields)
                    return rows

                try:
                    self.replace_events("A", "follow", tamper)
                    with self.assertRaisesRegex(ValueError, "^REFUND_NOT_ADMITTED$"):
                        comparison.verify_suite(self.run)
                finally:
                    file.write_bytes(original)

    def test_no_backfill_from_late_authority_even_when_hash_chain_is_rebuilt(self):
        manifest = strict((self.run / "manifest.json").read_bytes())
        cell = next(c for c in manifest["cells"] if c["case"] == "C" and c["policy"] == comparison.ex.FOLLOW)
        folder = self.run / "cells" / "C-follow"
        order, _ = comparison.trial.ports(folder, manifest, cell, True)
        later = comparison.ex.locked_read(order.path, type(order), order.contract)
        self.assertEqual(len(later["receipts"]), 1)

        def backfill(rows):
            decision = next(row for row in rows if row["kind"] == "DECISION_READBACK")
            decision["data"].update(status="READ", reason=None, snapshot=later)
            return rows

        self.replace_events("C", "follow", backfill)
        with self.assertRaisesRegex(ValueError, "REPLAY_DECISION_READBACK"):
            comparison.verify_suite(self.run)

    def test_readonly_recheck_reuses_no_policy_or_business_writes(self):
        def inventory():
            return {p.relative_to(self.run): (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                    for p in self.run.rglob("*") if p.is_file()}

        original = inventory()
        connect = sqlite3.connect
        with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("refund policy executed during verification")),
              patch.object(comparison, "policy_proposal", side_effect=AssertionError("policy executed during verification")),
              patch.object(sqlite3, "connect", wraps=connect) as sqlite):
            self.assertEqual(comparison.verify_suite(self.run), self.report)
            self.assertGreater(sqlite.call_count, 0)
            self.assertTrue(all("mode=ro" in call.args[0] and call.kwargs == {"uri": True}
                                for call in sqlite.call_args_list))
        self.assertEqual(inventory(), original)
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            comparison.run_suite(self.run)
        self.assertEqual(inventory(), original)
