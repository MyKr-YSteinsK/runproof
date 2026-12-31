"""Bind two candidate transcripts to a checked roster and a common fresh question stream."""
import re
from uuid import uuid4

from .. import answer_trial
from . import desk_retest as trial, desk_review as review
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-bench/v1"
LIMIT = 1 << 20


def roster(source, items):
    """Skip literal repeats, not records with the same business history or visible questions."""
    need(1 <= len(items) <= review.LIMIT and len(items) == len(source["entries"]), "REVIEW_COUNT")
    distinct = {}
    for slot, (entry, item) in enumerate(zip(source["entries"], items, strict=True), 1):
        key = digest(item.record)
        need(entry["slot"] == slot and entry["record_sha256"] == key
             and entry["handoff_sha256"] == item.handoff_sha256, "BENCH_ROSTER")
        distinct.setdefault(key, []).append(slot)
    for key, slots in distinct.items():
        first = slots[0] - 1
        path = source["entries"][first]["path"]
        later = source["paths"][path]["continued_in"]
        yield items[first].record, {"slots": slots, "record_sha256": key, "path": path,
                                    "continued_in": [e["slot"] for e in source["entries"] if e["path"] in later]}


def assemble(source, items, *, rule, progress, before=None, collect=None, saved=None, round_id=None):
    """Use verified inputs only. Replay saved answers without consulting a participant or SDK."""
    need((saved is None) != (collect is None), "BENCH_MODE")
    need(rule is None or rule in answer_trial.RULES, "RETEST_RULE")
    anchor = digest(source)
    if before is not None:
        need(before["review_sha256"] == anchor and before["before_sha256"] is None, "BENCH_BASELINE")
    base = digest(before) if before is not None else None
    # Only a live exchange or its interrupted prefix can supply a round.
    # For saved reports diagnose the source and baseline before the round.
    if round_id is not None:
        need(saved is None and (before is None or round_id == before["round"]), "BENCH_ROUND")
        nonce = round_id
    else:
        nonce = before["round"] if before else saved["round"] if saved is not None else uuid4().hex
    need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "BENCH_ROUND")
    scope = digest([SCHEMA, anchor, nonce])
    if saved is not None:
        need(saved["schema"] == SCHEMA and saved["review_sha256"] == anchor, "BENCH_SOURCE")
        need(saved["before_sha256"] == base, "BENCH_BASELINE")
        need(saved["round"] == nonce, "BENCH_ROUND")
        need(type(saved["rows"]) is list, "BENCH_ROSTER")
    rows = []
    for i, (doc, entry) in enumerate(roster(source, items)):
        slot = entry["slots"][0]
        progress.update(stage="bench", slot=slot)
        if saved is not None:
            need(i < len(saved["rows"]), "BENCH_MISSING")
            received = saved["rows"][i]
            need(received["record_sha256"] == entry["record_sha256"]
                 and received["slots"] == entry["slots"], "BENCH_POSITION")
        test = comparison = None
        if doc["route"]:
            candidate = received["test"] if saved is not None else collect(doc, scope, slot)
            need(type(candidate) is dict and candidate["rule"] == rule, "BENCH_TEST")
            test = trial.verify(doc, candidate, scope=scope)
            need(test["steps"] and test["next"] is None, "BENCH_INCOMPLETE")
            if before:
                comparison = trial.compare(before["rows"][i]["test"], test)
        row = {**entry, "test": test, "test_sha256": digest(test) if test else None, "comparison": comparison}
        if saved is not None:
            need(canonical(row) == canonical(received), "BENCH_ROW_CHANGED")
        rows.append(row)
    progress.pop("slot", None)
    if saved is not None:
        need(len(rows) == len(saved["rows"]), "BENCH_ROSTER")
    tests = [r["test"] for r in rows if r["test"]]
    original = source.get("original_review", source["review"])
    # Every supplied snapshot is a test case. A superseded GAP isn't a request to solicit it again.
    attention = len(tests) != len(rows) or any(t["status"] != "SUPPORTED" for t in tests)
    counts = {"files": len(items), "records": len(rows), "tested": len(tests),
              "questions": sum(len(t["steps"]) for t in tests),
              "blocked_retries": sum(t["reason"] == "RETRY_FORBIDDEN" for t in tests)}
    outcome = {"schema": SCHEMA, "review_sha256": anchor, "round": nonce, "before_sha256": base,
               "rule": rule, "counts": counts, "rows": rows, "original_review": original,
               "review": original or attention or bool(before and before["review"]),
               "writes_authorized": False, "issuer_verified": False, "synthetic": True,
               "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(outcome)) <= LIMIT, "BENCH_SIZE")
    if saved is not None:
        need(canonical(outcome) == canonical(saved), "BENCH_CHANGED")
    return outcome
