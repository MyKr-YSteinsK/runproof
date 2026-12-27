"""A stateless participant gets detached questions, never the host's trial or the original refund."""
import re

from . import refund_consult as consult
from . import sources
from .sources import PIN, canonical, digest, fields, need

PAPER = "runproof-refund-questions/v1"
RESPONSE = "runproof-refund-answers/v1"
MAX_QUESTIONS = 9 * 16 * 3 * consult.MAX_STEPS
MAX_PAPER = 4 * 1024 * 1024
MAX_ANSWERS = 1024 * 1024


def token(value, pattern):
    need(type(value) is str and re.fullmatch(pattern, value), "QUESTION_IDENTIFIER")


def check_prompt(prompt):
    """A closed schema for the existing refund protocol, including explicit null observations."""
    fields(prompt, "schema", "session", "turn", "previous_reply_sha256", "view", "actions")
    need(prompt["schema"] == consult.PROMPT and prompt["actions"] == list(consult.ACTIONS), "PROMPT")
    token(prompt["session"], "[0-9a-f]{32}")
    view = prompt["view"]
    fields(view, "registration", "received", "answers", "request", "observations")
    registered, received, answers = (view[k] for k in ("registration", "received", "answers"))
    fields(registered, *consult.ROLES)
    need(type(received) is list and len(received) <= 12, "RECEIVED")
    for name in (*registered.values(), *received):
        token(name, "F[0-9a-f]{24}")
    need(len(set(registered.values())) == 2 and len(set(received)) == len(received), "REGISTRATION")
    need(type(answers) is list and len(answers) <= 4, "CONTACTS")
    contacts = dict.fromkeys(consult.ROLES, 0)
    for entry in answers:
        fields(entry, "to", "answer", "file")
        role = entry["to"]
        need(role in contacts and contacts[role] < consult.MAX_ASKS, "CONTACT")
        contacts[role] += 1
        if entry["answer"] in consult.NO_FILE:
            need(entry["file"] is None, "NO_FILE")
        else:
            need(entry["answer"] in ("file", "copy") and entry["file"] in received, "ANSWER_FILE")
    req, seen = view["request"], view["observations"]
    need(type(seen) is dict and set(seen) <= set(consult.READ), "OBSERVATION")
    need(not seen or set(registered.values()) <= set(received), "READ_WITHOUT_ORIGINALS")
    turn = prompt["turn"]
    need(type(turn) is int and turn == 1 + len(seen) + len(answers), "TURN")
    if turn == 1:
        need(prompt["previous_reply_sha256"] is None, "FIRST_TURN")
    else:
        token(prompt["previous_reply_sha256"], PIN)
    state = rows = None
    if "state" in seen:
        fields(seen["state"], "snapshot")
        state = seen["state"]["snapshot"]
    if "receipts" in seen:
        fields(seen["receipts"], "rows", "original_required")
        need(seen["receipts"]["original_required"] is False, "UNEXPECTED_ORIGINAL")
        rows = seen["receipts"]["rows"]
    sources.validate({"schema": sources.VERSION, "request": req, "state": state, "receipts": rows,
                      "original": None, "original_sha256": None})
    need((req["kind"], req["id"], req["target"]) == ("refund", "R1", "T1"), "ANONYMOUS_REFUND")
    for row in ([state] if state else []) + (rows or []):
        token(row["id"], "R[1-9][0-9]?")
        token(row["target"], "T[1-9][0-9]?")
        if "ref" in row:
            token(row["ref"], "V[1-9][0-9]?")


def check_questions(paper):
    fields(paper, "schema", "questions")
    questions = paper["questions"]
    need(paper["schema"] == PAPER and type(questions) is list and 1 <= len(questions) <= MAX_QUESTIONS,
         "QUESTIONS")
    sessions = set()
    for prompt in questions:
        check_prompt(prompt)
        need(prompt["session"] not in sessions, "DUPLICATE_QUESTION")
        sessions.add(prompt["session"])
    need(len(canonical(paper)) <= MAX_PAPER, "PAPER_LIMIT")
    return questions


def propose(prompt, action):
    need(type(action) is str and action in consult.ACTIONS, "UNKNOWN_ACTION")
    return {"action": action, "prompt_sha256": digest(prompt), "session": prompt["session"]}


def replies(paper, records):
    return {"schema": RESPONSE, "questions_sha256": digest(paper), "answers": records}


def actions(paper, response):
    """Bind a single ordered reply to every issued question before returning any proposal."""
    fields(response, "schema", "questions_sha256", "answers")
    need(response["schema"] == RESPONSE and response["questions_sha256"] == digest(paper), "WRONG_PAPER")
    items = response["answers"]
    need(type(items) is list and len(items) == len(paper["questions"]), "ANSWER_COUNT")
    result = []
    for question, record in zip(paper["questions"], items, strict=True):
        fields(record, "action", "prompt_sha256", "session")
        need(record == propose(question, record["action"]), "STALE_REPLY")
        result.append(record["action"])
    return result
