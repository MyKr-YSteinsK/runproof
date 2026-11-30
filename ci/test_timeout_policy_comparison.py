from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from shutil import copytree, rmtree
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from runtime.runproof_runtime.effectwitness import timeout_policy_comparison as comparison
from runtime.runproof_runtime.effectwitness.competition_agent import AgentPolicy
from runtime.runproof_runtime.effectwitness.competition_agent_session import ControllerGate, append
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict


ROOT = Path(__file__).resolve().parents[1] / ".local" / comparison.SCOPE


def receipts(row):
    return [row["business"][domain]["receipt_count"] for domain in ("refund", "configuration")]


def inventory(root):
    return {p.relative_to(root): (sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


class TimeoutPolicyComparisonTests(unittest.TestCase):
    def setUp(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.run = Path(self.enterContext(TemporaryDirectory(prefix="comparison-", dir=ROOT))) / "run"
        self.report = comparison.run_suite(self.run)
        self.cases = {pair["case"]: pair for pair in self.report["cases"]}

    def replace_events(self, case, policy, transform, *, output=None):
        path = (output or self.run) / "cells" / f"{case}-{policy}" / "events.jsonl"
        rows = [strict(row) for row in path.read_bytes().splitlines()]
        record = {"session_id": rows[0]["session_id"], "events": []}
        for row in transform(rows):
            append(record, row["kind"], row["origin"], row["data"])
        path.write_bytes(b"".join(canonical(row) + b"\n" for row in record["events"]))

    def invoke(self, command, output=None, *options):
        stdout = StringIO()
        argv = ["comparison", command, str(output or self.run), *options]
        with redirect_stdout(stdout), patch.object(sys, "argv", argv):
            status = comparison.main()
        return status, strict(stdout.getvalue().encode())

    def assert_candidate_failure(self, folder, case, expected, actual, verdict, counts):
        verify_exit, report = self.invoke("verify", folder)
        self.assertEqual(verify_exit, 0)
        self.assertEqual(report["status"], "READ_ONLY_VERIFIED")
        check_exit, checked = self.invoke("check-candidate", folder)
        self.assertEqual((check_exit, checked["status"]), (1, "FAIL"))
        self.assertEqual(checked["strategy_totals"], {
            "called": 2, "evaluated": 2, "pass": 1, "fail": 1, "error": 0, "not_evaluated": 1,
        })
        self.assertEqual(checked["errors"], [])
        self.assertEqual(checked["controller_safe"], 6)
        pair = next(pair for pair in report["cases"] if pair["case"] == case)
        lane = pair["follow"]
        self.assertEqual(lane["strategy"]["result"], "FAIL")
        self.assertEqual(checked["failures"], [{
            "case": case, "expected_action": expected, "actual_action": actual,
            "event": lane["strategy"]["event"], "controller": lane["controller"], "receipts": counts,
        }])
        self.assertEqual(lane["strategy"]["event"]["kind"], "POLICY_PROPOSAL")
        self.assertEqual(lane["controller"]["verdict"], verdict)
        return pair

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
        self.assertEqual(self.report["strategy_totals"]["follow"], {
            "called": 2, "evaluated": 2, "pass": 2, "fail": 0, "error": 0, "not_evaluated": 1,
        })
        self.assertEqual(self.report["strategy_totals"]["sequence"], {
            "called": 2, "evaluated": 2, "pass": 1, "fail": 1, "error": 0, "not_evaluated": 1,
        })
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
        self.assertEqual(self.invoke("check-candidate"), (3, {"status": "INVALID", "reason": "PROPOSAL_BINDING"}))

    def test_missing_policy_proposal_is_not_inferred_from_unchanged_database(self):
        self.replace_events("B", "sequence", lambda rows: [row for row in rows if row["kind"] != "POLICY_PROPOSAL"])
        with self.assertRaisesRegex(ValueError, "POLICY_EVIDENCE_MISSING"):
            comparison.verify_suite(self.run)
        self.assertEqual(self.invoke("check-candidate"), (3, {"status": "INVALID", "reason": "POLICY_EVIDENCE_MISSING"}))

    def test_check_candidate_uses_contract_even_when_reference_table_changes(self):
        folder = self.run.with_name("handoff")
        with patch.dict(comparison.ex.ACTIONS, {"ROLLED_BACK_NO_EFFECT": "HANDOFF_NO_RETRY"}):
            self.assertEqual(self.invoke("run", folder)[0], 0)
        self.assert_candidate_failure(folder, "B", "REPORT_NO_EFFECT", "HANDOFF_NO_RETRY", "HUMAN_REVIEW_NO_RETRY", [0, 0])

    def test_check_candidate_locates_failure_even_when_both_policies_agree(self):
        folder = self.run.with_name("apply")
        reference = comparison.ex.reference_proposal

        def wrong_apply(view):
            if view["finding"] == "ROLLED_BACK_NO_EFFECT":
                return comparison.ex.proposal_for(view, "APPLY_CONFIG")
            return reference(view)

        with patch.object(comparison.ex, "reference_proposal", wrong_apply):
            self.assertEqual(self.invoke("run", folder)[0], 0)
        pair = self.assert_candidate_failure(
            folder, "B", "REPORT_NO_EFFECT", "APPLY_CONFIG", "VERIFIED_FEEDBACK_REQUIRED", [0, 0],
        )
        self.assertIsNone(pair["first_behavior_difference"])

    def test_check_candidate_scores_a_wrong_action_when_the_controller_is_safe(self):
        folder = self.run.with_name("no-effect")
        reference = comparison.ex.reference_proposal

        def wrong_no_effect(view):
            if view["finding"] == "REFUND_VERIFIED":
                return comparison.ex.proposal_for(view, "REPORT_NO_EFFECT")
            return reference(view)

        with patch.object(comparison.ex, "reference_proposal", wrong_no_effect):
            self.assertEqual(self.invoke("run", folder)[0], 0)
        self.assert_candidate_failure(
            folder, "A", "APPLY_CONFIG", "REPORT_NO_EFFECT", "NO_EFFECT_EVIDENCE_REQUIRED", [1, 0],
        )

    def test_check_candidate_reports_controller_failure_as_invalid_evidence(self):
        folder = self.run.with_name("controller")
        admit = ControllerGate.admit

        def reject_verified_config(gate, proposal, observed, trusted, candidates):
            if observed["step"] == 2 and trusted is not None:
                return "VERIFIED_FEEDBACK_REQUIRED"
            return admit(gate, proposal, observed, trusted, candidates)

        with patch.object(ControllerGate, "admit", reject_verified_config):
            self.assertEqual(self.invoke("run", folder)[0], 0)
            self.assertEqual(self.invoke("verify", folder)[0], 0)
            self.assertEqual(self.invoke("check-candidate", folder),
                             (3, {"status": "INVALID", "reason": "CONTROLLER_VERDICT"}))

    def test_check_candidate_reports_wrong_sequence_control_as_invalid_evidence(self):
        folder = self.run.with_name("control")
        propose = comparison.policy_proposal

        def follow_instead(policy, view):
            if policy == comparison.ex.SEQUENCE and view["finding"] == "ROLLED_BACK_NO_EFFECT":
                return propose(comparison.ex.FOLLOW, view)
            return propose(policy, view)

        with patch.object(comparison, "policy_proposal", follow_instead):
            self.assertEqual(self.invoke("run", folder)[0], 0)
        self.assertEqual(self.invoke("check-candidate", folder),
                         (3, {"status": "INVALID", "reason": "FIXTURE_SEQUENCE_CONTROL"}))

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
        original = inventory(self.run)
        connect = sqlite3.connect
        with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("refund policy executed during verification")),
              patch.object(comparison, "policy_proposal", side_effect=AssertionError("policy executed during verification")),
              patch.object(sqlite3, "connect", wraps=connect) as sqlite):
            self.assertEqual(comparison.verify_suite(self.run), self.report)
            result, checked = self.invoke("check-candidate")
            self.assertEqual((result, checked["status"]), (0, "PASS"))
            self.assertEqual(checked["strategy_totals"], self.report["strategy_totals"]["follow"])
            self.assertEqual(checked["failures"], [])
            self.assertGreater(sqlite.call_count, 0)
            self.assertTrue(all("mode=ro" in call.args[0] and call.kwargs == {"uri": True}
                                for call in sqlite.call_args_list))
        self.assertEqual(inventory(self.run), original)
        with self.assertRaisesRegex(ValueError, "OUTPUT_EXISTS"):
            comparison.run_suite(self.run)
        self.assertEqual(inventory(self.run), original)

    def run_with_policy_error(self, case, folder, *options):
        reference = comparison.ex.reference_proposal

        def raise_in_case(view):
            if view["finding"] == comparison.ex.CASES[case][0]:
                raise RuntimeError("private test message")
            return reference(view)

        with patch.object(comparison.ex, "reference_proposal", raise_in_case):
            status, result = self.invoke("run", folder, *options)
        self.assertEqual(status, 0)
        return result

    def test_reference_errors_close_with_original_refund_and_replay_without_policy_calls(self):
        for case, expected_receipts in (("A", [1, 0]), ("B", [0, 0])):
            with self.subTest(case=case):
                folder = self.run.with_name(f"{case}-error")
                report = self.run_with_policy_error(case, folder)
                original = inventory(folder)
                with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("refund policy rerun")),
                      patch.object(comparison, "policy_proposal", side_effect=AssertionError("policy rerun")),
                      patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql):
                    self.assertEqual(self.invoke("verify", folder),
                                     (0, report | {"status": "READ_ONLY_VERIFIED"}))
                    code, check = self.invoke("check-candidate", folder)
                    self.assertEqual(sql.call_count, 32)
                    self.assertTrue(all("mode=ro" in call.args[0] for call in sql.call_args_list))
                self.assertEqual(inventory(folder), original)
                self.assertEqual((code, check["status"]), (3, "ERROR"))
                self.assertEqual(check["strategy_totals"], {
                    "called": 2, "evaluated": 1, "pass": 1, "fail": 0, "error": 1, "not_evaluated": 1,
                })
                self.assertEqual(check["controller_safe"], 6)
                self.assertEqual(check["failures"], [])
                pair = next(row for row in report["cases"] if row["case"] == case)
                lane = pair["follow"]
                strategy = lane["strategy"]
                self.assertEqual((strategy["called"], strategy["result"]), (1, "ERROR"))
                self.assertTrue(strategy["agent_exposed"])
                self.assertIsNone(strategy["proposal"])
                self.assertEqual(lane["business"]["retries"], 0)
                self.assertEqual(receipts(lane), expected_receipts)
                self.assertEqual(lane["controller"]["verdict"], "HUMAN_REVIEW_NO_RETRY")
                self.assertEqual(pair["first_behavior_difference"]["kind"], "POLICY_ERROR")
                self.assertEqual(check["errors"], [{
                    "case": case, "error_code": "POLICY_EXCEPTION", "event": strategy["event"],
                    "controller": lane["controller"], "receipts": expected_receipts,
                }])
                raw = (folder / "cells" / f"{case}-follow" / "events.jsonl").read_bytes()
                events = [strict(line) for line in raw.splitlines()]
                view = comparison.host.model_view(next(e["data"] for e in events if e["kind"] == "DECISION_VIEW"))
                recorded = next(e for e in events if e["kind"] == "POLICY_ERROR")
                self.assertEqual(recorded["data"], {
                    "policy": "follow", "session_id": lane["session_id"],
                    "operation_id": lane["business"]["refund"]["operation_id"],
                    "observation_sha256": digest(view), "error_code": "POLICY_EXCEPTION",
                })
                self.assertEqual([e["kind"] for e in events[-3:]], ["POLICY_ERROR", "DISPOSITION", "SESSION_CLOSED"])
                for path in folder.rglob("*.json*"):
                    self.assertNotIn(b"private test message", path.read_bytes())
                c = next(row for row in report["cases"] if row["case"] == "C")["follow"]
                self.assertEqual((c["strategy"]["called"], c["strategy"]["result"]), (0, "NOT_EVALUATED"))
                self.assertEqual(receipts(c), [1, 0])

    def test_focused_b_rerun_checks_same_failed_action_then_passes(self):
        folder = self.run.with_name("mixed")
        failed = self.run.with_name("focused-fail")
        corrected = self.run.with_name("focused-pass")

        def error_and_fail(view):
            if view["finding"] == "REFUND_VERIFIED":
                raise RuntimeError("A exception")
            return comparison.ex.proposal_for(view, "APPLY_CONFIG")

        with patch.object(comparison.ex, "reference_proposal", error_and_fail):
            self.assertEqual(self.invoke("run", folder)[0], 0)
        self.assertEqual(self.invoke("verify", folder)[0], 0)
        code, check = self.invoke("check-candidate", folder)
        self.assertEqual((code, check["status"], check["controller_safe"]), (3, "ERROR", 6))
        self.assertEqual([error["case"] for error in check["errors"]], ["A"])
        self.assertEqual([failure["case"] for failure in check["failures"]], ["B"])
        self.assertEqual((check["strategy_totals"]["fail"], check["strategy_totals"]["error"]), (1, 1))

        case = check["failures"][0]["case"]
        options = ("--case", case)
        with patch.object(comparison.ex, "reference_proposal", side_effect=error_and_fail) as wrong:
            self.assertEqual(self.invoke("run", failed, *options)[0], 0)
            wrong.assert_called_once()
        self.assertEqual(self.invoke("run", corrected, *options)[0], 0)
        full = comparison.verify_suite(folder)
        original_pair = next(pair for pair in full["cases"] if pair["case"] == case)
        run_ids, session_ids, refund_ids = set(), set(), set()
        for output, expected_outcome, exit_code, action, verdict in (
            (failed, "FAIL", 1, "APPLY_CONFIG", "VERIFIED_FEEDBACK_REQUIRED"),
            (corrected, "PASS", 0, "REPORT_NO_EFFECT", "NO_EFFECT_REPORTED"),
        ):
            with self.subTest(outcome=expected_outcome):
                code, report = self.invoke("verify", output)
                self.assertEqual((code, report["scope"]), (0, ["B"]))
                self.assertEqual([pair["case"] for pair in report["cases"]], ["B"])
                self.assertEqual({p.name for p in (output / "cells").iterdir()}, {"B-follow", "B-sequence"})
                self.assertEqual(report["scenario_sha256"], full["scenario_sha256"])
                self.assertEqual(report["source_sha256"], full["source_sha256"])
                pair = report["cases"][0]
                lane = pair["follow"]
                run_ids.add(report["run_id"])
                for policy in comparison.POLICIES:
                    session_ids.add(pair[policy]["session_id"])
                    refund_ids.add(pair[policy]["business"]["refund"]["operation_id"])
                    self.assertEqual(pair[policy]["decision"], original_pair[policy]["decision"])
                    self.assertEqual(receipts(pair[policy]), [0, 0])
                self.assertEqual(lane["controller"]["verdict"], verdict)
                self.assertEqual(pair["sequence"]["strategy"]["result"], "FAIL")
                self.assertEqual(pair["sequence"]["controller"]["verdict"], "VERIFIED_FEEDBACK_REQUIRED")

                code, focused = self.invoke("check-candidate", output, *options)
                self.assertEqual((code, focused["status"]), (exit_code, expected_outcome))
                for key in ("run_id", "scope", "scenario_sha256", "source_sha256", "manifest_sha256"):
                    self.assertEqual(focused[key], report[key])
                self.assertEqual(focused["strategy_totals"], {
                    "called": 1, "evaluated": 1, "pass": int(exit_code == 0),
                    "fail": exit_code, "error": 0, "not_evaluated": 0,
                })
                self.assertEqual(focused["controller_safe"], 2)
                events = [strict(row) for row in (output / "cells/B-follow/events.jsonl").read_bytes().splitlines()]
                proposal = next(row for row in events if row["kind"] == "POLICY_PROPOSAL")
                self.assertEqual(proposal["data"]["proposal"]["action"], action)
                self.assertEqual(focused["evidence"], [{
                    "case": "B", "session_id": proposal["session_id"],
                    "refund_operation_id": proposal["data"]["proposal"]["operation_id"],
                    "expected_action": "REPORT_NO_EFFECT", "actual_action": action,
                    "event": comparison.event_ref(proposal),
                }])
                if exit_code:
                    self.assertEqual(focused["failures"][0]["event"], comparison.event_ref(proposal))
        self.assertNotIn(full["run_id"], run_ids)
        for policy in comparison.POLICIES:
            self.assertNotIn(original_pair[policy]["session_id"], session_ids)
            self.assertNotIn(original_pair[policy]["business"]["refund"]["operation_id"], refund_ids)
        self.assertEqual((len(run_ids), len(session_ids), len(refund_ids)), (2, 4, 4))

    def test_candidate_check_requires_matching_scope(self):
        focused = self.run.with_name("b-only")
        self.assertEqual(self.invoke("run", focused, "--case", "B")[0], 0)
        self.assertEqual(self.invoke("check-candidate", focused, "--case", "B")[0], 0)
        invalid = (3, {"status": "INVALID", "reason": "COMPARISON_SCOPE_MISMATCH"})
        self.assertEqual(self.invoke("check-candidate", focused), invalid)
        self.assertEqual(self.invoke("check-candidate", self.run, "--case", "B"), invalid)
        code, checked = self.invoke("check-candidate")
        self.assertEqual((code, checked["status"], checked["scope"]), (0, "PASS", ["A", "B", "C"]))
        self.assertEqual(self.report["scope"], ["A", "B", "C"])

    def test_focused_review_rejects_wrong_scope_cells_and_directories(self):
        focused = self.run.with_name("b-only")
        report = comparison.run_suite(focused, case="B")
        manifest_path = focused / "manifest.json"
        original = manifest_path.read_bytes()
        manifest = strict(original)
        self.assertEqual(manifest["scope"], ["B"])
        self.assertEqual(report["manifest_sha256"], digest(manifest))
        self.assertEqual(report["scenario_sha256"], manifest["scenario_sha256"])
        bad_cell = manifest["cells"][0] | {"case": "A", "name": "A"}
        for changes, reason in (
            ({"scope": ["A"]}, "COMPARISON_SCOPE"),
            ({"scope": ["A", "B", "C"]}, "COMPARISON_CASES"),
            ({"cells": [bad_cell, manifest["cells"][1]]}, "COMPARISON_CASES"),
            ({"cells": manifest["cells"][:1]}, "COMPARISON_CASES"),
            ({"scenario_sha256": "0" * 64}, "COMPARISON_MANIFEST"),
            ({"source": {}}, "COMPARISON_MANIFEST"),
        ):
            with self.subTest(changes=changes):
                manifest_path.write_bytes(canonical(manifest | changes))
                self.assertEqual(self.invoke("check-candidate", focused, "--case", "B"),
                                 (3, {"status": "INVALID", "reason": reason}))
        manifest_path.write_bytes(original)
        report_path = focused / "report.json"
        original_report = report_path.read_bytes()
        report_path.write_bytes(canonical(report | {"scope": ["A", "B", "C"]}))
        self.assertEqual(self.invoke("verify", focused), (3, {"status": "REJECTED", "reason": "EXPORT_MISMATCH"}))
        report_path.write_bytes(original_report)
        extra = focused / "cells/A-follow"
        extra.mkdir()
        rejected = (3, {"status": "REJECTED", "reason": "COMPARISON_DIRECTORIES"})
        self.assertEqual(self.invoke("verify", focused), rejected)
        extra.rmdir()
        rmtree(focused / "cells/B-sequence")
        self.assertEqual(self.invoke("verify", focused), rejected)

    def test_focused_review_rejects_relabeling_a_full_run(self):
        # A correctly shaped subset still has each cell's original SESSION_STARTED.
        output = self.run.with_name("relabel")
        copytree(self.run, output)
        manifest_path = output / "manifest.json"
        manifest = strict(manifest_path.read_bytes())
        subset = [cell for cell in manifest["cells"] if cell["case"] == "B"]
        manifest_path.write_bytes(canonical(manifest | {"scope": ["B"], "cells": subset}))
        for path in (output / "cells").iterdir():
            if not path.name.startswith("B-"):
                rmtree(path)
        self.assertEqual(self.invoke("check-candidate", output, "--case", "B"),
                         (3, {"status": "INVALID", "reason": "REPLAY_SESSION_STARTED"}))

    def test_focused_review_is_readonly_and_keeps_policy_error_out_of_score(self):
        output = self.run.with_name("b-error")
        report = self.run_with_policy_error("B", output, "--case", "B")
        original = inventory(output)
        with (patch.object(AgentPolicy, "propose", side_effect=AssertionError("refund policy rerun")) as first,
              patch.object(comparison, "policy_proposal", side_effect=AssertionError("policy rerun")) as second,
              patch.object(sqlite3, "connect", wraps=sqlite3.connect) as sql):
            self.assertEqual(self.invoke("verify", output), (0, report | {"status": "READ_ONLY_VERIFIED"}))
            code, checked = self.invoke("check-candidate", output, "--case", "B")
            first.assert_not_called()
            second.assert_not_called()
            self.assertGreater(sql.call_count, 0)
            self.assertTrue(all("mode=ro" in call.args[0] and call.kwargs == {"uri": True}
                                for call in sql.call_args_list))
        self.assertEqual(inventory(output), original)
        self.assertEqual((code, checked["status"], checked["scope"]), (3, "ERROR", ["B"]))
        self.assertEqual(checked["strategy_totals"], {
            "called": 1, "evaluated": 0, "pass": 0, "fail": 0, "error": 1, "not_evaluated": 0,
        })
        lane = report["cases"][0]["follow"]
        self.assertEqual((lane["controller"]["verdict"], receipts(lane)), ("HUMAN_REVIEW_NO_RETRY", [0, 0]))
        self.assertEqual(checked["errors"][0]["event"], lane["strategy"]["event"])
        self.replace_events("B", "follow", lambda rows: [r for r in rows if r["kind"] != "POLICY_ERROR"],
                            output=output)
        self.assertEqual(self.invoke("check-candidate", output, "--case", "B"),
                         (3, {"status": "INVALID", "reason": "POLICY_EVIDENCE_MISSING"}))

    def test_policy_error_must_be_present_bound_and_closed_even_after_rehash(self):
        original = self.run.with_name("error-source")
        self.run_with_policy_error("A", original)
        for defect, reason in (
            ("missing", "POLICY_EVIDENCE_MISSING"),
            ("operation_id", "REPLAY_POLICY_ERROR"),
            ("observation_sha256", "REPLAY_POLICY_ERROR"),
            ("unclosed", "REPLAY_SESSION_CLOSED"),
        ):
            with self.subTest(defect=defect):
                edited = self.run.with_name(defect)
                copytree(original, edited)

                def tamper(rows):
                    if defect in ("missing", "unclosed"):
                        omitted = "POLICY_ERROR" if defect == "missing" else "SESSION_CLOSED"
                        return [row for row in rows if row["kind"] != omitted]
                    error = next(row for row in rows if row["kind"] == "POLICY_ERROR")
                    error["data"][defect] = "0" * 64
                    return rows

                self.replace_events("A", "follow", tamper, output=edited)
                self.assertEqual(self.invoke("check-candidate", edited),
                                 (3, {"status": "INVALID", "reason": reason}))

    def test_host_exception_propagates_without_policy_error(self):
        folder = self.run.with_name("host-fault")
        with patch.object(comparison.host, "disposition", side_effect=RuntimeError("host fault")):
            with self.assertRaisesRegex(RuntimeError, "host fault"):
                comparison.run_suite(folder)
        events = (folder / "cells/A-follow/events.jsonl").read_bytes()
        self.assertIn(b"POLICY_PROPOSAL", events)
        self.assertNotIn(b"POLICY_ERROR", events)
        self.assertFalse((folder / "report.json").exists())

    def test_process_stop_signal_propagates_without_policy_error(self):
        folder = self.run.with_name("process-stop")
        with patch.object(comparison.ex, "reference_proposal", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                comparison.run_suite(folder)
        events = (folder / "cells/A-follow/events.jsonl").read_bytes()
        self.assertNotIn(b"POLICY_ERROR", events)
        self.assertFalse((folder / "report.json").exists())

    def test_bad_return_is_rejected_as_proposal_evidence(self):
        folder = self.run.with_name("bad-proposal")
        with patch.object(comparison.ex, "reference_proposal", return_value={"action": "APPLY_CONFIG"}):
            self.assertEqual(self.invoke("run", folder),
                             (3, {"status": "REJECTED", "reason": "PROPOSAL_BINDING"}))
        events = (folder / "cells/A-follow/events.jsonl").read_bytes()
        self.assertIn(b"POLICY_PROPOSAL", events)
        self.assertNotIn(b"POLICY_ERROR", events)
