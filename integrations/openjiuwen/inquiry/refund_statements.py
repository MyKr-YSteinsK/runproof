"""Public handout and a conservative participant. No private records or access to the grader."""
from .sources import PIN, canonical, digest, fields, need, number

PAPER = "runproof-refund-statements/v1"
ANSWERS = "runproof-refund-statements-answers/v1"
SHEET_LIMIT = 1 << 16
ASK = {"ask_initiator": "ticket", "ask_operator": "events"}


def check_prompt(q):
    fields(q, "amount_fen", "events", "originals", "token", "unmatched")
    number(q["amount_fen"], 1)
    need(type(q["token"]) is str and PIN.fullmatch(q["token"]), "REPLY_TOKEN")
    number(q["unmatched"])
    need(q["unmatched"] <= 12 and q["originals"] in ([], ["events"], ["ticket"], ["events", "ticket"]),
         "REPLY_ORIGINALS")
    events, held = q["events"], set(q["originals"])
    need(type(events) is list and 1 <= len(events) <= 7, "REPLY_EVENTS")
    state = receipts = None
    for i, event in enumerate(events, 1):
        action, outcome = event["action"], event["outcome"]
        need(type(event["step"]) is int and event["step"] == i, "REPLY_STEP")
        extra = []
        if action in ASK:
            need(not state and not receipts and ASK[action] not in held, "REPLY_CONTACT")
            need(outcome in ("match", "mismatch", "copy", "declined", "unavailable") or
                 (i == len(events) and outcome in ("waiting", "applicant", "pickup_stopped")), "REPLY_CONTACT")
            if outcome == "match":
                held.add(ASK[action])
        elif action == "state":
            need(len(held) == 2 and not state, "REPLY_READ")
            if outcome != "state_unavailable":
                extra.append("change_fen")
                need(outcome in ("committed", "rolled_back", "unknown"), "REPLY_STATE")
                number(event["change_fen"], -99999999)
            state = event
        elif action == "receipts":
            need(len(held) == 2 and not receipts, "REPLY_READ")
            if outcome != "receipts_unavailable":
                extra.append("count")
                number(event["count"])
                need(outcome == "receipts" and event["count"] <= 12, "REPLY_RECEIPTS")
            receipts = event
        else:
            need(i == len(events) and action == outcome and action in ("confirmed", "rolled_back", "hold"),
                 "REPLY_DECISION")
            if action != "hold":
                posted = action == "confirmed"
                need(state and receipts and state["outcome"] == ("committed" if posted else "rolled_back")
                     and state["change_fen"] == (q["amount_fen"] if posted else 0)
                     and receipts.get("count") == int(posted), "REPLY_DECISION")
        fields(event, "action", "outcome", "step", *extra)


def check_questions(paper):
    fields(paper, "schema", "questions")
    questions = paper["questions"]
    need(paper["schema"] == PAPER and type(questions) is list and 1 <= len(questions) <= 12 * 7, "QUESTIONS")
    need(len(canonical(paper)) <= SHEET_LIMIT, "PAPER_LIMIT")
    seen = set()
    for q in questions:
        check_prompt(q)
        need(q["token"] not in seen, "DUPLICATE_QUESTION")
        seen.add(q["token"])
    return questions


def propose(q):
    statements = []
    for event in q["events"]:
        action = event["action"]
        if action == "receipts" and event.get("count") == 1:
            statements.append({"claim": "receipt", "step": event["step"]})
        if action in ("confirmed", "rolled_back"):
            statements.append({"claim": "posted" if action == "confirmed" else "rolled_back", "step": event["step"]})
    return {"question_sha256": digest(q), "claims": statements}
