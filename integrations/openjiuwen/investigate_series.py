"""Investigate 2 to 8 independently pinned handoffs, in the order provided."""

import argparse
import json
from pathlib import Path

from .batch_handoff import verify_with_index
from .batch_report import read_report
from .compare_saved_batches import _identity, _key_cases, _observations
from .manual_receipt import verify_against
from .request_history import _need
from .review_batch import requires_manual_review


MAX_BATCHES = 8
MAX_RECEIPTS = 32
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


def _proofs(tool, item):
    if tool == "inspect_saved_request":
        if not requires_manual_review(item):
            pair = (item.get("investigation", {}).get("sha256"), item.get("witness", {}).get("sha256"))
            if all(pair):
                yield pair
    else:
        for sample in _observations(item):
            if sample["status"] in OPPOSITE and sample.get("snapshotSha256"):
                yield sample["snapshotSha256"]


def _repeated_proofs(tool, observed, manual):
    """Index original evidence, never registration paths, entry pins or directory names."""
    groups = {}
    for number, item in observed:
        for proof in _proofs(tool, item):
            groups.setdefault(proof, set()).add(number)
    repeats = [sorted(numbers) for numbers in groups.values() if len(numbers) > 1]
    if not manual:
        return repeats, False
    # Once a different confirming document is available, re-reading an older one
    # does not invalidate it. Distinct bytes alone establish no collection time.
    boundary = manual[-1]
    recent = [numbers for numbers in groups.values() if max(numbers) > boundary]
    return repeats, bool(recent) and all(min(numbers) <= boundary for numbers in recent)


def trace_case(tool, request, batches):
    observed = [(i, entry["evidence"]) for i, entry in enumerate(batches, 1) if entry]
    identified = [(i, _identity(tool, item), item) for i, item in observed]
    identities = {value for _, value, _ in identified}
    conflicts = _conflicts(identified)
    last, current = observed[-1]
    manual = [i for i, item in observed if requires_manual_review(item)]
    repeated, only_old = _repeated_proofs(tool, observed, manual)
    held = True
    if len(identities - {None}) > 1:
        verdict = "ORIGINAL_IDENTITY_MISMATCH"
    elif None in identities:
        verdict = "ORIGINAL_IDENTITY_UNAVAILABLE"
    elif conflicts:
        verdict = "CONTRADICTORY_EVIDENCE"
    elif last in manual:
        verdict = "REOPENED" if len(manual) < len(observed) else "PENDING"
    elif only_old:
        verdict = "REUSED_EVIDENCE"
    else:
        held = False
        verdict = "CONFIRMED_AFTER_REVIEW" if manual else current["status"]
    need = _need({"tool": tool, "comparison": verdict, "requires_manual_review": held,
                  "after": batches[last - 1]}, [])
    return {"tool": tool, "request_id": request, "batches": batches, "last_seen": last,
            "verdict": verdict, "conflict_batches": conflicts, "manual_batches": manual,
            "repeated_proofs": repeated, "needed": "distinct" if verdict == "REUSED_EVIDENCE" else need,
            "requires_manual_review": held,
            "action": "MANUAL_REVIEW_NO_REPLAY" if held else "REVIEW_SAVED_EVIDENCE"}


def _records(verified, receipts):
    if len(receipts) > MAX_RECEIPTS:
        raise ValueError("SERIES_TOO_MANY_RECEIPTS")
    indexed = {review["handoff"]["index_sha256"]: review for review, _ in verified}
    numbers = {key: i for i, key in enumerate(indexed, 1)}
    # Even a duplicate supplied under another filename must pass its own pin check.
    accepted = {}
    for path, pin in receipts:
        pin = pin.lower()
        raw = read_report(Path(path), pin)
        index, requests = verify_against(raw, indexed)
        accepted[(numbers[index], pin)] = set(requests)
    return [({"batch": number, "sha256": pin}, accepted[number, pin]) for number, pin in sorted(accepted)]


def _receipt_state(row, records):
    if not row["requires_manual_review"]:
        return "NOT_PENDING"
    # A receipt for a single batch cannot acknowledge a finding made across batches.
    if row["verdict"] not in {"PENDING", "REOPENED"}:
        return "SERIES_REVIEW"
    last = row["last_seen"]
    if any(item["batch"] == last for item in row["records"]):
        return "RECORDED"
    return "UNLISTED" if any(item["batch"] == last for item, _ in records) else "UNCHECKED"


def investigate(verified, receipts=()):
    batches = [_key_cases(review["cases"], (case["entry.json"] for case in index["cases"]))
               for review, index in verified]
    keys = dict.fromkeys(key for batch in batches for key in batch)
    cases = [trace_case(*key, [batch.get(key) for batch in batches]) for key in keys]
    records = _records(verified, receipts)
    queue = {"RECORDED": 0, "UNLISTED": 0, "UNCHECKED": 0, "SERIES_REVIEW": 0}
    for row in cases:
        key = (row["tool"], row["request_id"])
        row["records"] = [item for item, selected in records if key in selected]
        row["receipt"] = _receipt_state(row, records)
        if row["requires_manual_review"]:
            queue[row["receipt"]] += 1
    pending = sum(queue.values())
    return {"status": "MANUAL_REVIEW_REQUIRED" if pending else "SERIES_CHECKED",
            "handoffs": [review["handoff"] for review, _ in verified],
            "queue": queue, "receipts": [item for item, _ in records],
            "checked": len(cases), "pending": pending, "cases": cases, "provider_requests": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--handoff", nargs=2, action="append", required=True, metavar=("DIRECTORY", "INDEX_SHA256"),
                        help="repeat in handoff order, earliest first")
    parser.add_argument("--receipt", nargs=2, action="append", default=[], metavar=("FILE", "SHA256"),
                        help="include a pinned manual receipt from any listed batch, up to 32 files")
    args = parser.parse_args(argv)
    try:
        series = investigate(read_series(args.handoff), args.receipt)
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SERIES_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(series, ensure_ascii=False, sort_keys=True))
    return 2 if series["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
