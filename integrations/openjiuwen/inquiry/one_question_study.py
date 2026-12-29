"""Replay four one-reply policies on the same first holder and the same checked originals."""
from collections import Counter

from community.openjiuwen import ask_evidence, clarify, evidence
from . import clarification, desk_clues as clues, desk_question as single, one_question as trial, refund_desk
from .sources import digest, need

MODES = ("existing", "terms", "recorded", "declared")


def score(task, card, mode):
    if mode == "existing":
        return None  # Use all fields, limit one. Do not interpret the message.
    if mode == "terms":
        return card["terms"]
    if mode == "recorded":
        return card["advice"]["field"] if card["advice"] else "invalid"
    need(mode == "declared", "METHOD")
    return task.available  # Separate control. The applicant explicitly identifies the available field.


def attempt(case, doc, task, mode, field, *, chooser=clarify.decide, substitute=False):
    """A fresh counterfactual. The simulated applicant consults the filing card *after* a question."""
    return try_pick(case, doc, task.number, mode, field, (task.available,), task.number in (19, 20),
                    chooser=chooser, substitute=substitute)


def try_pick(case, doc, number, mode, selection, available, refuses, *, chooser=clarify.decide, substitute=False):
    """Use the same custodian, reply and byte check for a fixed field and a set of alternatives."""
    scope = clues.request(case, doc)
    rows, order = clues.table(len(case.rows), scope[2])
    notes = ["export.json"] * len(rows)
    context = digest([case.pin, doc["route"]["turn"], number, mode, selection, substitute])
    table = {"session": context[:32], "limit": 1, "rows": rows, "fields": list(clarification.COLUMNS)}
    if mode != "existing":
        if type(selection) is list:
            table = ask_evidence.question_range(table, selection, context)
        else:
            field = selection if selection in table["fields"] else None
            table = ask_evidence.one_question(table, field, context)

    def respond(step):
        asked = step["field"]
        if asked not in available:
            return clarify.reply(step, "refused" if refuses else "unavailable")
        return clarify.reply(step, "value", clues.applicant(case, doc)[asked])

    def fetch(position):
        return b"substitute" if substitute else clues.original(case, doc, order[position - 1] + 1)

    report, raw = ask_evidence.resolve(scope, notes, table, respond, fetch, chooser=chooser)
    answers = report["public"]["answers"]
    selection = report["selection"]
    need(len(answers) <= 1 and selection["reads"] <= 1, "QUESTION_LIMIT")
    need((raw is not None) == (selection["status"] == "MATCH"), "QUESTION_RESULT")
    if raw is not None:
        need(evidence.digest(raw) == doc["waiting"]["expected"] and not substitute, "QUESTION_ORIGINAL")
    return {"asked": answers[0]["field"] if answers else None, "answer": answers[0]["kind"] if answers else None,
            "remaining": len(report["steps"][-1]["remaining"]), "read": selection["reads"],
            "position": selection["position"], "status": selection["status"]}


def exercise(case, saved, *, chooser_factory=None):
    """Every mode uses the same case, applicant, shelf, reply limit and byte check."""
    size = len(case.rows)
    contexts = [refund_desk.begin(case, i, "none") for i in range(1, size + 1)]
    rows = []
    control = None
    for task in trial.tasks():
        card = single.card(task, saved)
        for turn, doc in enumerate(contexts, 1):
            results = {}
            for mode in MODES:
                field = score(task, card, mode)
                policy = chooser_factory() if chooser_factory else clarify.decide
                results[mode] = attempt(case, doc, task, mode, field, chooser=policy)
                if mode == "recorded" and control is None and results[mode]["status"] == "MATCH":
                    bad = attempt(case, doc, task, mode, field, substitute=True)
                    need(bad["read"] == 1 and bad["status"] == "WRONG_FILE", "SUBSTITUTION")
                    control = {"number": task.number, "turn": turn, **bad}
            rows.append({"number": task.number, "turn": turn, "size": size, "policies": results})
    need(control is not None, "NO_MATCH_CONTROL")
    return {"case_sha256": case.pin, "size": size, "rows": rows, "substituted": control}


def totals(rows, mode, *, tasks=None):
    if tasks is None:
        tasks = trial.tasks()
    stats = Counter(conditions=0, questions=0, unanswered=0, refusals=0, no_available_detail=0,
                    reads=0, wrong=0, matched=0, withheld=0, zh=0, en=0)
    for row in rows:
        task = tasks[row["number"] - 1]
        result = row["policies"][mode]
        asked = result["asked"] is not None
        found = result["status"] == "MATCH"
        stats["conditions"] += 1
        stats["questions"] += asked
        stats["unanswered"] += asked and result["answer"] != "value"
        stats["refusals"] += result["answer"] == "refused"
        stats["no_available_detail"] += asked and (task.available == "none" or not task.available)
        stats["reads"] += result["read"]
        stats["wrong"] += result["status"] == "WRONG_FILE"
        stats["matched"] += found
        stats["withheld"] += not found
        stats[task.language] += found
    return dict(stats)


def report(groups, saved):
    sizes = [g["size"] for g in groups]
    need(1 <= len(sizes) <= 2 and len(set(sizes)) == len(sizes), "REPEATED_SIZE")
    rows = [row for group in groups for row in group["rows"]]
    cards = [single.card(t, saved) for t in trial.tasks()]
    counts = {}
    for mode in MODES:
        counts[mode] = totals(rows, mode)
        if mode != "existing":
            counts[mode]["misread"] = [t.number for t, card in zip(trial.tasks(), cards, strict=True)
                                       if score(t, card, mode) != t.available]
    meters = [row["meter"] for row in saved["answers"]]
    return {"schema": "runproof-one-question-study/v1", "sizes": sizes, "totals": counts, "groups": groups,
            "record_sha256": single.REFERENCE, "protocol_sha256": saved["protocol_sha256"],
            "messages": len(cards), "verbatim_quotes": sum(bool(c["advice"]) for c in cards),
            "recorded_model": saved["model"], "recorded_tokens": sum(m["usage"]["total_tokens"] for m in meters),
            "recorded_peak_nano_cny": sum(m["peak_nano_cny"] for m in meters),
            "notes": [{**c, "expected": t.available} for c, t in zip(cards, trial.tasks(), strict=True)],
            "synthetic": True, "provider_requests": 0, "refund_attempts": 0,
            "writes_authorized": False, "issuer_verified": False}
