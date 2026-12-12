"""Investigate 2 to 8 independently pinned handoffs, in the order provided."""

import argparse
import json

from .batch_handoff import verify_with_index
from .compare_saved_batches import _identity, _key_cases, _observations
from .request_history import _need
from .review_batch import requires_manual_review


MAX_BATCHES = 8
OPPOSITE = {"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}


def read_series(handoffs):
    if not 2 <= len(handoffs) <= MAX_BATCHES:
        raise ValueError("SERIES_SIZE_OUT_OF_RANGE")
    if len({pin.lower() for _, pin in handoffs}) != len(handoffs):
        raise ValueError("SERIES_DUPLICATE_HANDOFF")
    return [verify_with_index(directory, pin.lower()) for directory, pin in handoffs]


def _conflicts(identified):
    """Compare only readings for the same anchored write, including within a batch."""
    opposed = set()
    groups = {}
    for number, identity, evidence in identified:
        observations = list(_observations(evidence))
        if any(item.get("reason") == "CONTRADICTORY_EVIDENCE" for item in observations):
            opposed.add(number)
        group = groups.setdefault(identity or ("unmatched", number), {})
        for item in observations:
            if item["status"] in OPPOSITE:
                group.setdefault(item["status"], set()).add(number)
    for group in groups.values():
        if OPPOSITE <= group.keys():
            opposed.update(*group.values())
    return sorted(opposed)


def trace_case(tool, request, batches):
    observed = [(i, entry["evidence"]) for i, entry in enumerate(batches, 1) if entry]
    identified = [(i, _identity(tool, item), item) for i, item in observed]
    identities = {value for _, value, _ in identified}
    conflicts = _conflicts(identified)
    last, current = observed[-1]
    manual = [i for i, item in observed if requires_manual_review(item)]
    held = True
    if len(identities - {None}) > 1:
        verdict = "ORIGINAL_IDENTITY_MISMATCH"
    elif None in identities:
        verdict = "ORIGINAL_IDENTITY_UNAVAILABLE"
    elif conflicts:
        verdict = "CONTRADICTORY_EVIDENCE"
    elif last in manual:
        verdict = "REOPENED" if len(manual) < len(observed) else "PENDING"
    else:
        held = False
        verdict = "CONFIRMED_AFTER_REVIEW" if manual else current["status"]
    need = _need({"tool": tool, "comparison": verdict, "requires_manual_review": held,
                  "after": batches[last - 1]}, [])
    return {"tool": tool, "request_id": request, "batches": batches, "last_seen": last,
            "verdict": verdict, "conflict_batches": conflicts, "manual_batches": manual,
            "needed": need, "requires_manual_review": held,
            "action": "MANUAL_REVIEW_NO_REPLAY" if held else "REVIEW_SAVED_EVIDENCE"}


def investigate(verified):
    batches = [_key_cases(review["cases"], (case["entry.json"] for case in index["cases"]))
               for review, index in verified]
    keys = dict.fromkeys(key for batch in batches for key in batch)
    cases = [trace_case(*key, [batch.get(key) for batch in batches]) for key in keys]
    pending = sum(row["requires_manual_review"] for row in cases)
    return {"status": "MANUAL_REVIEW_REQUIRED" if pending else "SERIES_CHECKED",
            "handoffs": [review["handoff"] for review, _ in verified],
            "checked": len(cases), "pending": pending, "cases": cases, "provider_requests": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--handoff", nargs=2, action="append", required=True, metavar=("DIRECTORY", "INDEX_SHA256"),
                        help="repeat in handoff order, earliest first")
    args = parser.parse_args(argv)
    try:
        series = investigate(read_series(args.handoff))
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SERIES_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(series, ensure_ascii=False, sort_keys=True))
    return 2 if series["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
