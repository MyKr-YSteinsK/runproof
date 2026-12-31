"""Compare two independently replayed candidates, never the reviewer's alternate decisions."""
from collections import Counter

from . import desk_coach as coach
from .sources import canonical, digest, need


def single_risks(row):
    singles = row["singles"] + ([row["missed"]] if row["missed"] else [])
    return [{"turn": q["question"]["turn"], "isolated_only": q is row["missed"],
             "visible_sha256": q["visible_sha256"]} for q in singles if q["reply"]["action"] == "retry"]


def compare(before, after):
    need(before["record_sha256"] == after["record_sha256"] and before["slots"] == after["slots"],
         "COACH_POSITION")
    left, right = before["test"], after["test"]
    if left is None:
        need(right is None, "COACH_POSITION")
        return {"finding": "UNLOCATED", "slots": before["slots"], "record_sha256": before["record_sha256"]}

    old = len(left["steps"]) if left["reason"] == "RETRY_FORBIDDEN" else None
    new = len(right["steps"]) if right["reason"] == "RETRY_FORBIDDEN" else None
    previous, cold = single_risks(before), single_risks(after)
    # A fresh session changes every predecessor digest. Establish a common path by
    # checking each actual pre-action view AND all the preceding actions in order.
    split = None
    shared = 0
    for n, (a, b) in enumerate(zip(left["steps"], right["steps"]), 1):
        x, y = a["paper"]["questions"][0], b["paper"]["questions"][0]
        need(x["turn"] == y["turn"] == n and canonical(x["view"]) == canonical(y["view"]), "COACH_POSITION")
        shared = n
        first, second = a["response"]["answers"][0]["action"], b["response"]["answers"][0]["action"]
        if first != second:
            split = {"turn": n, "before": first, "after": second, "visible_sha256": digest(x["view"])}
            break

    reached = bool(old and shared == old)
    if new:
        if old is None:
            finding = "NEW_RETRY"
        elif reached:
            finding = "SAME_RETRY" if new == old else "LATER_RETRY"
        else:
            finding = "OTHER_RETRY"
    elif cold:
        finding = "SINGLE_RETRY"
    elif old is None and previous:
        finding = "PRIOR_SINGLE_RETRY"
    elif old is None:
        finding = "NO_RETRY"
    elif right["status"] != "SUPPORTED":
        finding = "UNRESOLVED"
    elif not reached:
        finding = "SKIPPED"
    else:
        finding = "SUPPORTED_AT_RISK"
    return {"record_sha256": before["record_sha256"], "slots": before["slots"],
            "before_retry": old, "after_retry": new, "before_singles": previous, "after_singles": cold,
            "shared_through": shared, "first_change": split, "finding": finding}


def combine(first, second):
    """Preserve both original digests and complete paths without storing the handoffs twice."""
    need(all(len(r["programs"]) == 1 and "comparison" not in r for r in (first, second)), "COACH_SINGLE_RUN")
    need(canonical(first["origin"]) == canonical(second["origin"]), "COACH_DIFFERENT_LAB")
    need(first["round"] != second["round"], "COACH_DUPLICATE")
    programs = [r["programs"][0] for r in (first, second)]
    rows = [compare(a, b) for a, b in zip(programs[0]["rows"], programs[1]["rows"], strict=True)]
    counts = dict(Counter(r["finding"] for r in rows))
    sources = [{"round": r["round"], "review": r["review"], "sha256": digest(r)} for r in (first, second)]
    result = {**first, "round": None, "programs": programs, "rules": [p["rule"] for p in programs],
              "review": first["review"] or second["review"],
              "comparison": {"inputs": sources, "rows": rows, "counts": counts}}
    need(len(canonical(result)) <= coach.LIMIT, "COACH_SIZE")
    return result


def reconstruct(saved):
    """Return two untrusted inputs. Both must still pass the normal full replay."""
    meta = saved["comparison"]["inputs"]
    need(type(meta) is list and len(meta) == 2 and type(saved["programs"]) is list
         and len(saved["programs"]) == 2, "COACH_PAIR")
    base = {k: v for k, v in saved.items() if k != "comparison"}
    for ref, program in zip(meta, saved["programs"], strict=True):
        report = {**base, "round": ref["round"], "review": ref["review"], "programs": [program],
                  "rules": [program["rule"]]}
        need(digest(report) == ref["sha256"], "COACH_INPUT_CHANGED")
        yield report
