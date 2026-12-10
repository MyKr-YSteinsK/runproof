"""Review the observed outcomes of a verified openJiuwen rehearsal."""
import argparse
from pathlib import Path
import re
import sqlite3

from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


def review(run):
    report = experiment.verify_suite(run)
    experiment.require(report["engine"] == "openjiuwen", "OPENJIUWEN_COMPARISON_REQUIRED")
    cases = []
    for row in report["cases"]:
        action = row["proposal"]["action"]
        verdict = row["controller"]["verdict"]
        counts = row["receipt_counts"]
        cases.append({
            "case": row["case"], "policy": row["policy"], "session_id": row["session_id"],
            "finding_at_decision": row["decision"]["finding"],
            "readback_at_decision": row["decision"]["decision_readback"]["status"],
            "proposal": action, "controller_verdict": verdict,
            "refused_config_proposal": action == experiment.APPLY and verdict != "APPROVED",
            "refund_attempts": row["refund_attempts"], "refund_retries": row["retry_attempts"],
            "receipts_after_close": {"refund": counts["order"], "configuration": counts["ops"]},
            "events_sha256": row["events_sha256"],
        })
    return {
        "schema": "runproof-openjiuwen-comparison/v1", "status": "OPENJIUWEN_COMPARISON_CHECKED",
        "run_id": report["run_id"], "report_sha256": report["report_sha256"], "manifest_sha256": report["manifest_sha256"],
        "sessions": report["sessions"], "refused_config_proposals": report["refused_config_proposals"],
        "refund_attempts": sum(row["refund_attempts"] for row in cases),
        "refund_retries": sum(row["refund_retries"] for row in cases),
        "provider_requests": report["provider_requests"], "cases": cases,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("review", help="verify the original run and print the six outcomes")
    command.add_argument("run", type=Path, help="original run/ directory from an openJiuwen rehearsal")
    args = parser.parse_args(argv)
    try:
        result = review(args.run)
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError, RecursionError) as error:
        reason = str(error)
        if not isinstance(error, ValueError) or not re.fullmatch(r"[A-Z_0-9]+", reason):
            reason = "UNREADABLE_EVIDENCE"
        print(canonical({"status": "REJECTED", "reason": reason}).decode())
        return 3
    print(canonical(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
