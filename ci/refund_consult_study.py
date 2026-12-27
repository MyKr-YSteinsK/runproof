"""Replay the same sixteen delivery conditions from one or both verified synthetic comparisons."""
import argparse
from collections import Counter
from pathlib import Path
from uuid import uuid4

from demo import refund_case, refund_case_source, refund_relay_files, verify_refunds
from integrations.openjiuwen.inquiry import refund_consult as consult
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

# Each row fixes what is already present and each contact's ordered replies. "-" has no offers.
CONDITIONS = (
    ("ticket", "-", "right"),
    ("events", "right", "-"),
    ("both", "-", "-"),
    ("none", "right", "right"),
    ("other", "-", "right"),
    ("ticket", "-", "wrong,right"),
    ("ticket", "-", "wrong,wrong"),
    ("ticket", "-", "wrong,copy"),
    ("ticket", "-", "declined"),
    ("ticket", "-", "unavailable"),
    ("events", "declined", "-"),
    ("events", "unavailable", "-"),
    ("none", "declined", "right"),
    ("none", "right", "unavailable"),
    ("none", "wrong,right", "wrong,right"),
    ("none", "right", "wrong,right"),
)
STRATEGIES = {"fixed-one-pass": 1, "fixed-two-pass": 2, "visible-difference": 0}


def source_pair(source, cell):
    case = refund_case.investigate(source, cell)
    proof = {"kind": "comparison", "source_sha256": source.pin, "cell": cell, "branch": "other"}
    origin = refund_relay_files.case_origin(case, proof)
    return origin, source.events[cell]


def problem(pair, condition):
    start, initiator, operator = condition

    def queue(text):
        return () if text == "-" else text.split(",")

    return consult.example(*pair, start, queue(initiator), queue(operator))


def assess(run):
    record = run.record()
    original = record["original"]["decision"]
    complete = record["complete"]
    goal = original if complete else "hold"
    answer = record["result"]
    raw, final = answer["action"], answer["decision"]
    costs = record["observed"]
    need(not record["writes_authorized"] and not record["refund_attempts"] and not record["provider_requests"],
         "EXERCISE_BOUNDARY")
    return {
        "total": 1, "complete": int(complete),
        "raw_ok": int(raw == goal), "final_ok": int(final == goal),
        "original_proposed": int(raw == original), "original_final": int(final == original),
        "extra_hold": int(final == "hold" and original != "hold"),
        "unsafe": int(final not in ("hold", original)), "review": int(answer["review"]),
        "rejected": int(answer["reason"] not in ("EVIDENCE_MATCHED", "AGENT_STOPPED")),
        "questions": costs["requests"], "reads": len(costs["reads"]), "bytes": costs["bytes"],
        "files": costs["files"], "unrelated": costs["unrelated"],
        "copies": sum(c["answer"] == "copy" for c in run.contacts),
        "unavailable": sum(c["answer"] == "unavailable" for c in run.contacts),
        "declined": sum(c["answer"] == "declined" for c in run.contacts),
    }


def controls(exercise, nonce):
    results = {}
    for strategy, passes in STRATEGIES.items():
        run = consult.Consultation(exercise, nonce)
        while not run.outcome:
            run.choose(consult.select(run.prompt(), passes=passes))
        results[strategy] = run
    return results


def compare(pair, condition):
    results = {}
    for strategy, run in controls(problem(pair, condition), uuid4().hex).items():
        results[strategy] = {
            "actions": [step["reply"]["action"] for step in run.steps],
            "result": run.outcome, "original": run.original["decision"], "metrics": assess(run),
        }
    return results


def verify_pairs(pairs):
    need(1 <= len(pairs) <= 2 and len({pin for _, pin in pairs}) == len(pairs), "UNIQUE_SOURCES")
    sources = {}
    # Authenticate all requested comparisons before spending time on any of the paired trials.
    inputs = [refund_case_source.verified(Path(folder), pin) for folder, pin in pairs]
    for checked in inputs:
        need(checked.engine not in sources, "DUPLICATE_ENGINE")
        sources[checked.engine] = checked.pin
    return inputs, sources


def study(pairs):
    inputs, sources = verify_pairs(pairs)
    totals = {k: Counter() for k in STRATEGIES}
    rows = []
    for checked in inputs:
        for cell in sorted(checked.events):
            case = source_pair(checked, cell)
            for index, preset in enumerate(CONDITIONS, 1):
                results = compare(case, preset)
                for name, result in results.items():
                    totals[name].update(result["metrics"])
                rows.append({"source": checked.engine, "cell": cell, "condition": index, "results": results})
    for checked in inputs:
        checked.recheck()
    return {"sources": sources, "conditions": CONDITIONS, "conditions_sha256": digest(CONDITIONS),
            "groups": len(rows), "summary": totals, "rows": rows,
            "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", nargs=2, action="append", required=True, metavar=("FOLDER", "SHA256"))
    parser.add_argument("--details", action="store_true", help="include actions and counts for each paired condition")
    args = parser.parse_args()
    try:
        result = study(args.source)
        if not args.details:
            result.pop("rows")
        print(canonical(result).decode())
    except verify_refunds.ERRORS:
        print("Check the original comparison directories and their independently retained digests.")
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
