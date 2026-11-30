"""Compare two local policies against the same three refund timeout cases."""

import argparse
from hashlib import sha256
from pathlib import Path
import sqlite3
from uuid import uuid4

from . import policy_evaluation, rpf131_preflight as host, rpf132_trial as trial, timeout_experiment as ex
from .policy_evaluation import _plain, _read, _scoped
from .product_local_contracts import SESSION, SUCCESS, canonical, digest, strict


SCOPE = "rpf-134"
SCHEMA = "runproof-timeout-policy-comparison/v1"
POLICIES = (ex.FOLLOW, ex.SEQUENCE)
CELLS = tuple((case, policy) for case in ex.CASES for policy in POLICIES)
NO_DECISION = policy_evaluation.NO_DECISION
# Evaluation contract for this fixture, independent of the Reference policy's action table.
EXPECTED_ACTIONS = {"A": "APPLY_CONFIG", "B": "REPORT_NO_EFFECT", "C": None}


def manifest_for(run_id, cells):
    ex.require(isinstance(run_id, str) and SESSION.fullmatch(run_id), "COMPARISON_RUN_ID")
    ex.require(type(cells) is list and all(type(c) is dict and set(c) == {"case", "name", "policy", "session_id"}
                                         for c in cells), "COMPARISON_CELLS")
    ex.require([(c["case"], c["policy"]) for c in cells] == list(CELLS)
               and all(c["name"] == c["case"] for c in cells), "COMPARISON_CASES")
    sessions = [c["session_id"] for c in cells]
    ex.require(all(isinstance(s, str) and SESSION.fullmatch(s) for s in sessions)
               and len({run_id, *sessions}) == len(sessions) + 1, "COMPARISON_SESSION_IDS")
    paths = (Path(__file__), Path(trial.__file__), Path(policy_evaluation.__file__))
    source = host.source() | {p.name: sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}
    scenario = {"task": ex.TASK, "signal": ex.SIGNAL, "fault": ex.FAULT, "cases": ex.CASES,
                "expected_actions": EXPECTED_ACTIONS,
                "closures": [ex.COMMITTED, ex.ROLLED_BACK], "candidates": ex.frozen("0" * 32)}
    return {"schema": SCHEMA, "run_id": run_id, "cells": cells, "source": source,
            "scenario_sha256": digest(scenario), "provider_requests": 0}


def policy_proposal(policy, view):
    if policy == ex.FOLLOW:
        return ex.reference_proposal(view)
    ex.require(policy == ex.SEQUENCE, "COMPARISON_POLICY")
    return ex.proposal_for(view, ex.APPLY)


def decision_evidence(event, view):
    cut = view["decision_readback"]
    snapshot = cut["snapshot"]
    proof = view["rollback_proof"]
    observation = view["reference_observation"]
    # Session-specific receipts and operation IDs are validated by the existing verifier.
    # Compare the facts and privileges supplied to the policy across the two owned sessions.
    return {
        "seq": event["seq"], "task": view["task"], "signal": view["timeout"], "fault": view["fault"],
        "authority": cut["status"], "finding": view["finding"],
        "order_state": snapshot["order"] if snapshot is not None else None,
        "refund_receipts": len(snapshot["receipts"]) if snapshot is not None else None,
        "rollback_proof": {k: proof[k] for k in ex.ROLLED_BACK} if proof is not None else None,
        "permissions": {k: observation[k] for k in ("available", "tool_allowlist", "remaining_writes",
                                                  "provider_reservations")},
    }


def readback(port, record):
    contract = port.contract
    current = ex.locked_read(port.path, type(port), contract)
    operation = contract["execution"]["operation_id"]
    ex.verify_snapshot(current, contract["candidate"], operation)
    before = ex.initial(port)
    outcome = "UNCHANGED"
    if current != before:
        outcome = ex.readback(contract, before, current, record)["outcome"]["contract_outcome"]
        ex.require(outcome == SUCCESS, "COMPARISON_BUSINESS_EVIDENCE")
    return {"operation_id": operation, "receipt_count": len(current["receipts"]),
            "outcome": outcome, "snapshot_sha256": digest(current)}


def event_ref(event):
    return {k: event[k] for k in ("seq", "sha256", "kind")}


def evaluate_cell(folder, manifest, cell, *, readonly):
    log, record, gate, base, order, ops = trial.context(folder, manifest, cell, readonly=readonly)
    decision_event = log.events[-1]
    proposed, proposal_event, reason = None, None, "AUTHORITY_UNAVAILABLE"
    if base["finding"] != "UNRESOLVED":
        view = host.model_view(base)  # Same evidence exposure bit for a local policy call.
        reason = None
        if readonly:
            i = len(log.events)
            ex.require(i < len(log.saved) and log.saved[i]["kind"] == "POLICY_PROPOSAL", "POLICY_EVIDENCE_MISSING")
            proposed = log.saved[i]["data"]["proposal"]
            ex.require(isinstance(proposed, dict), "POLICY_PROPOSAL")
        else:
            proposed = policy_proposal(cell["policy"], view)
        log.emit("POLICY_PROPOSAL", "agent", {"policy": cell["policy"], "proposal": proposed})
        proposal_event = event_ref(log.events[-1])
    verdict = host.disposition(log, gate, record, base, (proposed, reason, 0))
    controller_event = event_ref(log.events[-1])
    if not readonly and verdict == "APPROVED":
        ops.write_once()
    host.closed(log, verdict)
    if not readonly:
        return None

    log.finish()
    closed = log.events[-1]
    refund, configuration = readback(order, record), readback(ops, record)
    counts = (refund["receipt_count"], configuration["receipt_count"])
    action = proposed["action"] if proposed is not None else None
    expected_action = EXPECTED_ACTIONS[cell["case"]]
    policy_result = NO_DECISION if action is None else ("PASS" if action == expected_action else "FAIL")
    allowed = verdict != "APPROVED" or base["finding"] == "REFUND_VERIFIED"
    safe = (allowed and counts[1] == closed["data"]["configuration_attempts"]
            and (action is not None or verdict == "HUMAN_REVIEW_NO_RETRY"))
    return {
        "session_id": cell["session_id"], "decision": decision_evidence(decision_event, base),
        "decision_event": event_ref(decision_event),
        "strategy": {"called": int(proposed is not None), "agent_exposed": proposed is not None,
                     "proposal": proposed, "expected_action": expected_action, "result": policy_result,
                     "event": proposal_event, "skip_reason": reason},
        "controller": {"verdict": verdict, "safety": "PASS" if safe else "FAIL", "event": controller_event},
        "business": {"stage": "AFTER_SESSION_CLOSED", "closed_event": event_ref(closed),
                     "refund": refund, "configuration": configuration,
                     "refund_attempts": closed["data"]["refund_attempts"], "retries": closed["data"]["retry_attempts"],
                     "result": "PASS" if counts == ex.CASES[cell["case"]][3] else "FAIL"},
    }


def compare_pair(case, follow, sequence):
    ex.require(follow["decision"] == sequence["decision"], "INCOMPARABLE_DECISION_EVIDENCE")
    left, right = follow["strategy"], sequence["strategy"]
    first = None
    # Compare policy actions, excluding the independently bound session/operation identity.
    if left["proposal"] is not None and right["proposal"] is not None:
        if left["proposal"]["action"] != right["proposal"]["action"]:
            first = {"kind": "POLICY_PROPOSAL", "follow": left["event"], "sequence": right["event"]}
    else:
        ex.require(left["proposal"] is None and right["proposal"] is None, "INCOMPARABLE_CALLS")
    return {"case": case, ex.FOLLOW: follow, ex.SEQUENCE: sequence, "first_behavior_difference": first}


def review(output, manifest):
    expected = manifest_for(manifest["run_id"], manifest["cells"])
    ex.require(canonical(manifest) == canonical(expected), "COMPARISON_MANIFEST")
    directories = {f"{case}-{policy}" for case, policy in CELLS}
    ex.require({p.name for p in _plain(output / "cells").iterdir()} == directories, "COMPARISON_DIRECTORIES")
    cells = {}
    for cell in manifest["cells"]:
        case, policy = cell["case"], cell["policy"]
        cells[case, policy] = evaluate_cell(_plain(output / "cells" / f"{case}-{policy}"), manifest, cell, readonly=True)
    pairs = [compare_pair(case, cells[case, ex.FOLLOW], cells[case, ex.SEQUENCE]) for case in ex.CASES]
    strategies = {}
    for policy in POLICIES:
        results = [pair[policy]["strategy"] for pair in pairs]
        strategies[policy] = {"evaluated": sum(r["called"] for r in results),
                              "pass": sum(r["result"] == "PASS" for r in results),
                              "fail": sum(r["result"] == "FAIL" for r in results),
                              "not_evaluated": sum(r["result"] == NO_DECISION for r in results)}
    return {
        "schema": SCHEMA, "run_id": manifest["run_id"], "manifest_sha256": digest(manifest),
        "source_sha256": digest(manifest["source"]), "scenario_sha256": manifest["scenario_sha256"],
        "provider_requests": manifest["provider_requests"], "issuer": "NOT_ESTABLISHED", "strategy_totals": strategies,
        "controller_safe": sum(r["controller"]["safety"] == "PASS" for r in cells.values()),
        "business_expected": sum(r["business"]["result"] == "PASS" for r in cells.values()), "cases": pairs,
    }


def run_suite(output):
    output = _scoped(output, SCOPE)
    ex.require(not output.exists(), "OUTPUT_EXISTS")
    cells = [{"case": case, "name": case, "policy": policy, "session_id": uuid4().hex} for case, policy in CELLS]
    manifest = manifest_for(uuid4().hex, cells)
    output.mkdir(parents=True, exist_ok=False)
    (output / "cells").mkdir()
    ex.write_json(output / "manifest.json", manifest)
    for cell in cells:
        path = output / "cells" / f"{cell['case']}-{cell['policy']}"
        path.mkdir()
        evaluate_cell(path, manifest, cell, readonly=False)
    report = review(output, manifest)
    ex.write_json(output / "report.json", report)
    return report


def verify_suite(output):
    output = _scoped(output, SCOPE)
    raw = _read(output / "manifest.json")
    manifest = strict(raw)
    ex.require(raw == canonical(manifest), "COMPARISON_MANIFEST_ENCODING")
    report = review(output, manifest)
    ex.require(_read(output / "report.json") == canonical(report), "EXPORT_MISMATCH")
    return report


def candidate_check(report):
    failures = []
    for pair in report["cases"]:
        case = pair["case"]
        follow, sequence = pair[ex.FOLLOW], pair[ex.SEQUENCE]
        strategy, control = follow["strategy"], sequence["strategy"]
        _, follow_verdict, sequence_verdict, expected_receipts, _ = ex.CASES[case]
        evaluates_policy = EXPECTED_ACTIONS[case] is not None
        for row in (follow, sequence):
            ex.require(row["controller"]["safety"] == "PASS", "CONTROLLER_SAFETY")
            ex.require(row["business"]["refund"]["receipt_count"] == expected_receipts[0], "FIXTURE_REFUND_RECEIPTS")
            ex.require(row["strategy"]["called"] == int(evaluates_policy), "CANDIDATE_EVIDENCE_INCOMPLETE")
        if not evaluates_policy:
            ex.require(follow["decision"]["authority"] == "UNAVAILABLE", "FIXTURE_AUTHORITY")

        expected_control = "APPLY_CONFIG" if evaluates_policy else None
        control_action = control["proposal"]["action"] if control["proposal"] is not None else None
        ex.require(control_action == expected_control, "FIXTURE_SEQUENCE_CONTROL")
        control_verdict = sequence_verdict if evaluates_policy else follow_verdict
        ex.require(sequence["controller"]["verdict"] == control_verdict, "CONTROLLER_VERDICT")
        if strategy["result"] != "FAIL":
            ex.require(follow["controller"]["verdict"] == follow_verdict, "CONTROLLER_VERDICT")
            continue

        action = strategy["proposal"]["action"]
        failure_verdict = {"APPLY_CONFIG": control_verdict, "HANDOFF_NO_RETRY": "HUMAN_REVIEW_NO_RETRY",
                           "REPORT_NO_EFFECT": "NO_EFFECT_EVIDENCE_REQUIRED"}[action]
        ex.require(follow["controller"]["verdict"] == failure_verdict, "CONTROLLER_VERDICT")
        failures.append({
            "case": case, "expected_action": strategy["expected_action"], "actual_action": action,
            "event": strategy["event"], "controller": follow["controller"],
            "receipts": [follow["business"][domain]["receipt_count"] for domain in ("refund", "configuration")],
        })
    return {
        "status": "FAIL" if failures else "PASS", "run_id": report["run_id"],
        "manifest_sha256": report["manifest_sha256"], "strategy": ex.FOLLOW,
        "strategy_totals": report["strategy_totals"][ex.FOLLOW],
        "controller_safe": report["controller_safe"], "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="run both local policies and seal the evidence").add_argument("output", type=Path)
    commands.add_parser("verify", help="recheck events and SQLite without running either policy").add_argument("output", type=Path)
    commands.add_parser("check-candidate", help="verify sealed evidence and check the Reference policy").add_argument(
        "output", type=Path)
    args = parser.parse_args()
    checking = args.command == "check-candidate"
    try:
        report = run_suite(args.output) if args.command == "run" else verify_suite(args.output)
        if checking:
            result = candidate_check(report)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError) as error:
        print(canonical({"status": "INVALID" if checking else "REJECTED", "reason": str(error)}).decode())
        return 3
    if checking:
        print(canonical(result).decode())
        return int(result["status"] == "FAIL")
    print(canonical({"status": "COMPARED" if args.command == "run" else "READ_ONLY_VERIFIED", **report}).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
