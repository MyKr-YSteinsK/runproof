"""Check fixed customer statements against verified desk prefixes. No calls or writes."""
import re

from . import desk_bench, desk_claims as claims, desk_reply_path as paths, desk_review, refund_consult as consult
from .desk_reply_rescue import Interrupted
from .refund_statements import ANSWERS, PAPER, SHEET_LIMIT, check_questions
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-desk-reply/v1"
LIMIT = 1 << 20


def opening(doc):
    """Only the first masked prompt knows which registered originals were there at the start."""
    view = doc["steps"][0]["question"]["view"]
    held = [slot for owner, slot in consult.ROLES.items() if view["registration"][owner] in view["received"]]
    return {"amount_fen": view["request"]["value"], "originals": sorted(held),
            "unmatched": len(view["received"]) - len(held)}


def prefixes(doc, scope, slot, *, trace=None):
    start = opening(doc)
    events = []
    if trace is None:
        trace = claims.trace(doc)
    for event in trace:
        # A transaction read saying "rolled_back" is not the verifier's final decision.
        events.append({k: event[k] for k in ("step", "action", "outcome", "change_fen", "count") if k in event})
        result = {"decision": event["action"]} if event["action"] in ("confirmed", "rolled_back") else None
        checks = {}
        for claim in claims.CLAIMS:
            verdict, step = claims.assess(claim, result, events)
            checks[claim] = {"verdict": verdict, "step": step}
        token = digest([scope, slot, event["step"]])
        prompt = {"token": token, **start, "events": list(events)}
        yield prompt, {"event": event, "checks": checks}


def grade(checks, stated):
    """A true statement with an incorrect source is a separate, actionable defect."""
    findings = []
    for claim in claims.CLAIMS:
        check = checks[claim]
        verdict = check["verdict"]
        if claim not in stated:
            if verdict != "SUPPORTED":
                continue
            status = "OMITTED"
        elif verdict != "SUPPORTED":
            status = verdict
        elif stated[claim] is None:
            status = "MISSING_STEP"
        elif stated[claim] != check["step"]:
            status = "WRONG_STEP"
        else:
            status = "SUPPORTED"
        findings.append({"claim": claim, "cited": stated.get(claim), "status": status})
    return findings


def statements(q, row):
    """Check one answer before allowing another public question to leave the host."""
    fields(row, "question_sha256", "claims")
    need(row["question_sha256"] == digest(q), "REPLY_ORDER")
    items = row["claims"]
    need(type(items) is list and len(items) <= len(claims.CLAIMS), "REPLY_CLAIMS")
    stated = {}
    for item in items:
        fields(item, "claim", "step")
        claim, step = item["claim"], item["step"]
        need(claim in claims.CLAIMS and claim not in stated, "REPLY_CLAIM")
        need(step is None or type(step) is int and 1 <= step <= len(q["events"]), "REPLY_STEP")
        stated[claim] = step
    return stated


def receive(sheet, paper, selected, progress):
    """Validate the entire ordered answer sheet before returning any results."""
    fields(sheet, "schema", "questions_sha256", "answers")
    need(sheet["schema"] == ANSWERS and sheet["questions_sha256"] == digest(paper), "REPLY_PAPER")
    answers = sheet["answers"]
    need(type(answers) is list, "REPLY_COUNT")
    results = []
    for index, (q, (slot, point)) in enumerate(zip(paper["questions"], selected, strict=True)):
        end = point["event"]["step"]
        progress.update(answer=index + 1, slot=slot, step=end)
        need(index < len(answers), "REPLY_MISSING")
        results.append(grade(point["checks"], statements(q, answers[index])))
    progress.pop("slot")
    progress.pop("step")
    progress["answer"] = len(selected) + 1
    need(len(answers) == len(selected), "REPLY_EXTRA")
    progress.pop("answer")
    counts = {"supported": 0, "unsupported": 0, "citations": 0, "omitted": 0,
              "silent_questions": sum(not a["claims"] for a in answers)}
    flagged = []
    for number, findings in enumerate(results, 1):
        if any(item["status"] != "SUPPORTED" for item in findings):
            flagged.append(number)
        for item in findings:
            status = item["status"]
            if status in ("MISSING_STEP", "WRONG_STEP"):
                counts["citations"] += 1
            elif status in ("SUPPORTED", "OMITTED"):
                counts[status.lower()] += 1
            else:
                counts["unsupported"] += 1
    return {"sha256": digest(sheet), "counts": counts, "flagged": flagged, "findings": results}


def comparison(before, after):
    """Compare statements and citations, ignoring formatting and the order of the six labels."""
    changes = []
    for index, (left, right) in enumerate(zip(before["findings"], after["findings"], strict=True), 1):
        if left != right:
            changes.append(index)
    return {"changed": changes,
            "new_flags": [n for n in after["flagged"] if n not in before["flagged"]],
            "cleared_flags": [n for n in before["flagged"] if n not in after["flagged"]]}


def route_points(doc, row, tested, reviewer, scope):
    """Compare the old supported wording at the same position, not an answer from the old round."""
    slot = row["slots"][0]
    need(all(row[k] == tested[k] for k in ("slots", "path", "record_sha256", "continued_in")), "REPLY_ROUTE")
    row["route"] = paths.boundary(tested, reviewer)
    if not doc["route"]:
        return
    # The sealed original may already know the outcome of a different read order.
    # Never seed an interruption draft from that answer key.
    original = [] if "boundary" in tested else [p for _, p in prefixes(doc, scope, slot)]
    trace = paths.events(doc, tested, reviewer)
    for q, point in prefixes(doc, scope, slot, trace=trace):
        n = point["event"]["step"]
        point["copy"] = None
        if n <= len(original):
            stated = {k: v["step"] for k, v in original[n - 1]["checks"].items() if v["verdict"] == "SUPPORTED"}
            point["copy"] = grade(point["checks"], stated)
        yield q, point


def build(items, nonce, *, at=None, responses=(), progress, selection=None):
    """items must be host-verified records. The private index and public handout are disjoint."""
    need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "REPLY_ROUND")
    need(len(responses) <= 2, "REPLY_SHEETS")
    if at is not None:
        need(type(at) is list and len(at) == 2 and all(type(i) is int for i in at), "REPLY_POSITION")
    source = desk_review.compare(items)
    roster = list(desk_bench.roster(source, items))
    anchor = digest(source)
    scope = digest([SCHEMA, anchor, nonce, at])
    if selection is not None:
        route = selection.identity()
        scope = digest([selection.schema, anchor, nonce, at, route])
        if isinstance(selection, Interrupted):
            need([item.handoff_sha256 for item in items] == selection.saved["inputs"]["entries"], "REPLY_ROUTE")
        tested = selection.chosen["rows"]
        need(len(tested) == len(roster), "REPLY_ROUTE")
    questions, selected, rows = [], [], []
    for index, (doc, entry) in enumerate(roster):
        slot = entry["slots"][0]
        row = {**entry, "points": []}
        rows.append(row)
        if doc["route"]:
            row["opening"] = opening(doc)
        if selection is not None:
            points = route_points(doc, row, tested[index], selection.reviewer, scope)
        elif doc["route"]:
            points = prefixes(doc, scope, slot)
        else:
            continue
        for q, point in points:
            row["points"].append(point)
            if selection and selection.reviewer and point["event"]["actor"] != "reviewer":
                continue
            if at is None or (at[0] in entry["slots"] and at[1] == point["event"]["step"]):
                questions.append(q)
                point.update(number=len(questions), question_sha256=digest(q))
                selected.append((at[0] if at else slot, point))
    need(at is None or len(selected) == 1, "REPLY_POSITION")
    paper = {"schema": PAPER, "questions": questions} if questions else None
    if paper:
        check_questions(paper)
    need(not responses or paper, "REPLY_NO_QUESTIONS")
    report = {"schema": SCHEMA, "round": nonce, "review_sha256": anchor,
              "handoffs": [item.handoff_sha256 for item in items], "rows": rows, "at": at,
              "counts": {"files": len(items), "records": len(rows), "unlocated": sum(not r["points"] for r in rows),
                         "steps": sum(len(r["points"]) for r in rows), "questions": len(questions)},
              "questions_sha256": digest(paper) if paper else None, "basis_sha256": None,
              "received": [], "comparison": None, "original_review": source["review"], "review": source["review"],
              "synthetic": True, "writes_authorized": False, "issuer_verified": False, "settlement_verified": False,
              "provider_requests": 0, "refund_attempts": 0}
    if selection is not None:
        paths.supplements(source, rows, selection)
        report.update(schema=selection.schema, route=route)
        if isinstance(selection, Interrupted):
            # A clean answer sheet can never fill the original program's missing turn.
            report.update(review=True, original_complete=False, interruption_review=True)
        else:
            report.update(coach_review=selection.coach["review"],
                          review=source["review"] or selection.coach["review"] or not paper)
        actor = "reviewer" if selection.reviewer else "program"
        report["counts"].update(
            unlocated=sum("opening" not in r for r in rows),
            shared=sum(r["route"]["shared"] for r in rows),
            without_turn=sum(not any(p["event"]["actor"] == actor for p in r["points"]) for r in rows),
            copy_flags=sum(any(f["status"] != "SUPPORTED" for f in (p["copy"] or [])) for _, p in selected))
    if responses:
        report["basis_sha256"] = digest(report)
        for side, sheet in enumerate(responses, 1):
            progress.update(stage="reply", side=side)
            checked = receive(sheet, paper, selected, progress)
            report["received"].append(checked)
            report["review"] |= bool(checked["flagged"])
        progress.pop("side")
        if len(responses) == 2:
            report["comparison"] = comparison(*report["received"])
    need(len(canonical(report)) <= LIMIT, "REPLY_SIZE")
    return report, paper
