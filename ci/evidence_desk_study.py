"""Compare the same synthetic handovers by filename, declared inventory and actual bytes."""
from collections import Counter
from itertools import product
import json

from community.openjiuwen import evidence as desk

digest, encode = desk.digest, desk.encode
RADIX = (
    ("unchanged", "dropped", "added"),
    ("agreed", "unknown", "conflict"),
    ("held", "renamed", "other_slot", "absent"),
    ("none", "unlisted", "correct", "renamed"),
)


def fixture(change, owner, initial, reply):
    # Independent truth labels. Every target requires exactly these two distinct originals.
    request = b"issued A\n"
    saved = b"private-state A: 1\n"
    foreign = b"private-state B: 1\n"
    outside = b"private-state C: 1\n"
    r, s, f = map(digest, (request, saved, foreign))
    keeper = {"agreed": "teamblue", "unknown": "unknown", "conflict": "teamred"}[owner]
    rows = [
        ["account", "backoffice", [r], [r]],
        ["archive", "other", [f], [f]],
        ["first", "teamblue", [s], [s]],
        ["second", keeper, [] if change == "added" else [s], [] if change == "dropped" else [s]],
    ]
    supplied = [("request.json", request)] + {
        "held": [("record.json", saved)], "renamed": [("backup.bin", saved)],
        "other_slot": [("record.json", foreign)], "absent": [],
    }[initial]
    incoming = {"none": [], "unlisted": [("record.json", outside)],
                "correct": [("record.json", saved)], "renamed": [("copy.bin", saved)]}[reply]
    return rows, supplied, incoming


def all_queries(case, results):
    refs, held = case["references"], case["available"]
    if "request" not in results:
        return "request", {"references": refs, "available": held}
    if "changes" not in results:
        return "changes", {"references": refs, "available": held + case["received"]}
    if "reconcile" not in results:
        return "reconcile", case
    return None


def check(test, dispatch=None):
    change, owner, initial, reply = test
    rows, supplied, incoming = fixture(*test)
    raw = encode({"references": rows})
    book = desk.Register.load(raw, digest(raw), ["account", "first", "second"])
    files = supplied + incoming
    pins = [digest(data) for _, data in files]
    present = initial in ("held", "renamed") or reply in ("correct", "renamed")
    flagged = initial == "other_slot" or reply == "unlisted"
    truth = {"complete": present, "review": not present or flagged or change == "dropped",
             "omitted": [4] if change == "dropped" else [],
             "missing_rows": [] if present else [3, 4],
             "ask": "teamblue" if not present and owner == "agreed" else None}

    active = desk.evaluate(book, pins, len(supplied), dispatch)
    case = book.query(pins, len(supplied))
    fixed = desk.ledger.replay(case, tools=desk.TOOLS, query_for=all_queries)
    full = {step["tool"]: step for step in fixed}
    # Compare the *effective* end state. The final supplement can supersede only a missing file.
    remaining = full["rp_evi_reconcile"]["result"]["remaining"]
    changes = full["rp_evi_changes"]["result"]["omitted"]
    calculated = {"complete": active["complete"], "review": active["review"],
                  "omitted": [i for item in active["omitted"] for i in item["rows"]],
                  "missing_rows": [i for m in active["missing"] for i in m["rows"]],
                  "ask": active["missing"][0]["ask"] if active["missing"] else None}
    excluded = bool(set(pins) - book.wanted)
    always = {"complete": not remaining, "review": bool(changes or remaining or excluded),
              "omitted": [book.numbers[i] for item in changes for i in item["rows"]],
              "missing_rows": [book.numbers[i] for m in remaining for i in m["rows"]],
              "ask": book.missing(remaining[0])["ask"] if remaining else None}
    desk.need(calculated == truth == always and all(step == full[step["tool"]] for step in active["trace"]),
              "STUDY_DISAGREEMENT")
    desk.need([m["on_hand"] for m in active["omitted"]] == ([present] if changes else []), "OMISSION_STATE")
    desk.need(any(x["kind"] != "MATCH" for x in active["items"]) == flagged == excluded, "OUTSIDE_POSITION")
    declared = {"request.json", "record.json"}
    return {"test": list(test), "truth": truth, "measured": calculated, "fixed": always,
            "filename_complete": declared <= {name for name, _ in files},
            "claimed_complete": True, "trace": active["trace"], "all_three": fixed}


def summary(records):
    counts = Counter()
    for row in records:
        actual = row["truth"]["complete"]
        counts["complete" if actual else "missing"] += 1
        for strategy in ("filename", "claimed", "measured", "fixed"):
            seen = row[strategy]["complete"] if strategy in ("measured", "fixed") else row[strategy + "_complete"]
            counts[strategy + "_false_complete"] += int(seen and not actual)
            counts[strategy + "_false_missing"] += int(not seen and actual)
        counts["calls"] += len(row["trace"])
        counts["always"] += len(row["all_three"])
        counts["complete_review"] += int(actual and row["truth"]["review"])
        counts["routed"] += int(row["truth"]["ask"] is not None)
    return {"synthetic_cases": len(records), "counts": dict(counts), "provider_requests": 0,
            "scope": "SUPPLIED_SAMPLES_ONLY", "writes_authorized": False}


if __name__ == "__main__":
    rows = [check(case) for case in product(*RADIX)]
    print(json.dumps(summary(rows), sort_keys=True))
