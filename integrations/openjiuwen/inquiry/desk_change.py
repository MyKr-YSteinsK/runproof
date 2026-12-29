"""Separate a policy change within a record from a new answer along a verified history."""
from .. import answer_trial
from . import desk_retest as retest, desk_review as review
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-review/v3"
DEFAULT = (retest.FAULTY, "receipts-first")


def rules(names):
    need(type(names) is list and len(names) == 2 and all(r in answer_trial.RULES for r in names),
         "REVIEW_RULES")
    return names


def trace(run):
    """Policy inputs exclude the envelope. Retain the envelope digest for each record separately."""
    steps = run["steps"]
    return {"status": run["status"], "reason": run["reason"],
            "actions": [s["response"]["answers"][0]["action"] for s in steps],
            "sources": [s["source_step"] for s in steps],
            "views": [digest(s["paper"]["questions"][0]["view"]) for s in steps]}


def evaluate_record(record, policies):
    a, b = [retest.run(record, rule=name) for name in policies]
    comparison = retest.compare(a, b)
    split = comparison["split"]
    proof = {"tests": [comparison[k]["test_sha256"] for k in ("before", "after")],
             "question_sha256": split and split["question_sha256"]}
    return describe(a, b, comparison), proof


def describe(a, b, comparison):
    """Summarize the visible decision point of two already compared transcripts."""
    split = comparison["split"]
    result = {"runs": [trace(a), trace(b)], "retry_check": comparison["retry_check"], "split": None}
    if split:
        view = a["steps"][split["step"] - 1]["paper"]["questions"][0]["view"]
        seen = view["observations"]
        result["split"] = {"step": split["step"], "before": split["before"], "after": split["after"],
                           "view_sha256": digest(view), "state_queried": "state" in seen,
                           "empty_receipts": seen.get("receipts", {}).get("rows") == []}
    return result


def neighbours(paths):
    """Show adjacent supplied snapshots only. Keep every observed branch from a waiting point."""
    for key, row in sorted(paths.items()):
        later = row["continued_in"]
        indirect = {end for middle in later for end in paths[middle]["continued_in"]}
        for target in sorted(set(later) - indirect):
            yield key, target


def progress(left, right, answer):
    """Never compare detached replies across sessions. The allowlisted policies see only the view."""
    if left["reason"] != "NO_RECORDED_ANSWER":
        return {"effect": "NOT_REACHED"}
    if answer is None:
        return {"effect": "NO_NEW_ANSWER"}
    step = len(left["actions"])
    # A new file can be credited only at the exact visible choice where replay ran out of evidence.
    if any(left[k] != right[k][:step] for k in ("actions", "views")):
        return {"effect": "UNALIGNED"}
    if len(right["actions"]) == step and right["reason"] == "CONTACT_SEQUENCE":
        return {"effect": "OTHER_CONTACT", "step": step}
    if right["sources"][step - 1] != answer["step"]:
        return {"effect": "UNALIGNED"}
    return {"effect": "ANSWER_USED", "step": step, "source_step": answer["step"],
            "view_sha256": left["views"][-1]}


def transition(paths, rows, start, end):
    before, after = paths[start], paths[end]
    link = {"start": start, "end": end, "delivery": None, "effects": []}
    if rows[start] is None or rows[end] is None:
        return link
    # A shared reference, request or nonce is not enough. Review.link checked the full conversation.
    n = len(before["answers"])
    need(all(before[k] == after[k] for k in ("opening", "case_sha256", "turn", "request"))
         and before["answers"] == after["answers"][:n], "CHANGE_PREFIX")
    answer = None
    if n < len(after["answers"]):
        answer = after["answers"][n]
        need(answer["question"] == before["waiting"]["question"], "CHANGE_PREFIX")
        link["delivery"] = n + 1
    link["effects"] = [progress(a, b, answer) for a, b in zip(rows[start]["runs"], rows[end]["runs"], strict=True)]
    return link


def evaluate(report, items, policies):
    """Called only for a complete verified set. Never transplant an answer to another record."""
    rules(policies)
    need(report["schema"] == review.SCHEMA, "REVIEW_VERSION")
    rows, proofs = {}, {}
    for entry, item in zip(report["entries"], items, strict=True):
        record, pin, key = item.record, entry["record_sha256"], entry["path"]
        need(digest(record) == pin and item.handoff_sha256 == entry["handoff_sha256"], "CHANGE_ENTRY")
        if not record["route"]:
            rows[key] = None
        elif pin not in proofs:
            row, proofs[pin] = evaluate_record(record, policies)
            # Different engines may witness one history. Preserve each question binding without voting.
            need(rows.setdefault(key, row) == row, "CHANGE_HISTORY")
    paths = report["paths"]
    edges = [transition(paths, rows, a, b) for a, b in neighbours(paths)]
    unresolved = [key for key, row in rows.items() if not paths[key]["continued_in"]
                  and (row is None or any(run["status"] != "SUPPORTED" for run in row["runs"]))]
    change = {"rules": policies, "rows": rows, "proofs": proofs, "edges": edges,
              "unresolved": sorted(unresolved), "review": bool(unresolved), "sdk_calls": 0}
    result = {**report, "schema": SCHEMA, "change": change,
              "original_review": report["review"], "review": report["review"] or change["review"]}
    need(len(canonical(result)) <= 1 << 20, "REVIEW_SIZE")
    return result
