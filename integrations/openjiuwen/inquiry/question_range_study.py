"""Counterfactuals for one authorized question. Never extrapolate a model score from a prefix."""
from itertools import combinations

from . import desk_range, one_question_study as single, question_range as trial, refund_desk
from .sources import need

MODES = ("existing", "keyword", "terms", "declared")
SETS = [list(group) for size in range(len(trial.FIELDS) + 1) for group in combinations(trial.FIELDS, size)]


def compare_fields(allowed, proposed):
    """The simulated applicant rejects the entire suggestion if any part is outside the scope."""
    extra = [name for name in proposed if name not in allowed]
    missing = [name for name in allowed if name not in proposed]
    return {"proposed": proposed, "extra": extra, "missing": missing,
            "confirmed": [] if extra else proposed, "exact": not (extra or missing)}


def note(task, saved):
    card = desk_range.card(task, saved)
    terms = card["terms"]
    allowed = card["consent"]
    decisions = {"keyword": compare_fields(allowed, terms if len(terms) == 1 else []),
                 "terms": compare_fields(allowed, terms), "declared": compare_fields(allowed, allowed)}
    return {**card, "decisions": decisions}


def controls(case, contexts):
    """Enumerate every permission set, independent of how often it occurs in the notes."""
    rows = []
    for number, allowed in enumerate(SETS):
        for turn, doc in enumerate(contexts, 1):
            def attempt(mode, selection):
                return single.try_pick(case, doc, number, mode, selection, allowed, not allowed)

            fixed = {name: attempt("fixed", name) for name in allowed}
            adaptive = attempt("declared", allowed)
            manual = fixed.get(adaptive["asked"])
            if manual:
                need(manual == adaptive, "MANUAL_CONTROL")
            else:
                need(not adaptive["read"] and not any(v["read"] for v in fixed.values()), "MANUAL_CONTROL")
            rows.append({"turn": turn, "allowed": allowed, "fixed": fixed,
                         "existing": attempt("existing", None), "declared": adaptive})
    return rows


def exercise(case, saved):
    contexts = [refund_desk.begin(case, turn, "none") for turn in range(1, len(case.rows) + 1)]
    rows = []
    control = None
    for task in trial.tasks():
        decisions = note(task, saved)["decisions"]
        for turn, doc in enumerate(contexts, 1):
            results = {}
            for mode in MODES:
                chosen = None if mode == "existing" else decisions[mode]["confirmed"]
                result = single.try_pick(case, doc, task.number, mode, chosen, task.available, not task.available)
                if mode != "existing":
                    need(result["asked"] is None or result["asked"] in chosen, "QUESTION_CONSENT")
                results[mode] = result
                if mode == "declared" and control is None and result["status"] == "MATCH":
                    bad = single.try_pick(case, doc, task.number, mode, chosen, task.available,
                                          not task.available, substitute=True)
                    need(bad["status"] == "WRONG_FILE" and bad["read"] == 1, "SUBSTITUTION")
                    control = {"number": task.number, "turn": turn, **bad}
            rows.append({"turn": turn, "number": task.number, "policies": results})
    need(control is not None, "NO_MATCH_CONTROL")
    return {"case_sha256": case.pin, "size": len(case.rows), "substituted": control, "rows": rows,
            "controls": controls(case, contexts)}


def alternatives(groups):
    """Compare totals with the best fixed question for each allowed set, even with hindsight."""
    cases = [r for group in groups for r in group["controls"]]

    def matched(results):
        return sum(r["status"] == "MATCH" for r in results)

    by_set = []
    for allowed in SETS:
        subset = [row for row in cases if row["allowed"] == allowed]
        hits = {f: matched(row["fixed"][f] for row in subset) for f in allowed}
        by_set.append({"allowed": allowed, "fixed": hits, "first": hits[allowed[0]] if allowed else 0,
                       "best_fixed": max(hits.values(), default=0), "adaptive": matched(r["declared"] for r in subset)})
    paths = {}
    for key in ("existing", "declared"):
        results = [r[key] for r in cases]
        paths[key] = {"questions": sum(r["asked"] is not None for r in results),
                      "unanswered": sum(r["answer"] in ("refused", "unavailable") for r in results),
                      "matched": matched(results)}
    return {"conditions": len(cases), "by_set": by_set, "first": sum(v["first"] for v in by_set),
            "best_fixed": sum(v["best_fixed"] for v in by_set), **paths}


def report(groups, saved):
    sizes = [g["size"] for g in groups]
    need(1 <= len(sizes) <= 2 and len(set(sizes)) == len(sizes), "REPEATED_SIZE")
    rows = [row for group in groups for row in group["rows"]]
    notes = [note(task, saved) for task in trial.tasks()]
    totals = {}
    for mode in MODES:
        counts = single.totals(rows, mode, tasks=trial.tasks())
        counts["not_asked"] = len(rows) - counts["questions"]
        counts["ambiguous_after_value"] = sum(r["policies"][mode]["answer"] == "value" and
                                              r["policies"][mode]["remaining"] > 1 for r in rows)
        if mode != "existing":
            choices = [n["decisions"][mode] for n in notes]
            counts.update(exact=sum(v["exact"] for v in choices),
                          extra=sum(bool(v["extra"]) for v in choices),
                          missing=sum(bool(v["missing"]) for v in choices),
                          rejected_conditions=sum(bool(v["extra"]) for v in choices) * sum(sizes))
        totals[mode] = counts
    partial = saved["settled"]
    stopped = {"status": "INCOMPLETE_TRIAL", "score": None, "model": saved["model"],
               "literal_quotes": sum(row["advice"] is not None for row in partial),
               "rejected": [row["number"] for row in partial if row["rejection"]], "settled": len(partial),
               "settled_tokens": sum(row["meter"]["usage"]["total_tokens"] for row in partial),
               "settled_peak_nano_cny": sum(row["meter"]["peak_nano_cny"] for row in partial),
               "unsettled": saved["unsettled"], "unsent": saved["unsent"]}
    return {"schema": "runproof-question-range-study/v1", "record_sha256": desk_range.REFERENCE,
            "protocol_sha256": saved["protocol_sha256"], "groups": groups, "sizes": sizes,
            "messages": len(notes), "translation_pairs": len(notes)//2, "notes": notes, "totals": totals,
            "alternatives": alternatives(groups), "recorded": stopped, "issuer_verified": False,
            "synthetic": True, "writes_authorized": False, "provider_requests": 0, "refund_attempts": 0}
