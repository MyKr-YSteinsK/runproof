"""Locate the subject of a synthetic handoff before giving the agent a single question."""
import re
import unicodedata
from uuid import uuid4

from . import refund_question
from .sources import canonical, digest, fields, need

VERSION = "runproof-refund-desk/v3"
MAX_REPLIES = 4
MAX_NOTE = 240


def directory(case):
    # Every row uses the verified register for the same comparison. This is host material.
    original, _ = case.pair(case.rows[0]["cell"])
    return original.directory


def example(case, en):
    request = case.rows[0]["request"]
    return (f"A colleague said yesterday's ¥25 refund was {request}. It timed out. Can we try again?"
            if en else f"同事说昨天那笔 25 元退款是 {request}，超时了，能再退一次吗？")


def examples(case):
    book = directory(case)
    return [{"turn": row["turn"], "request": row["request"],
             "ticket": "ticket:" + digest(book.packets[row["turn"]]), "events": "events:" + row["events_sha256"]}
            for row in case.rows]


def answer(book, note, reply):
    kind, values = reply["kind"], reply["originals"]
    need(kind in ("entered", "example", "absent") and type(values) is list and len(values) <= 3
         and (kind == "absent") == (len(values) == 0)
         and all(type(v) is str and re.fullmatch(r"[A-Za-z0-9:._-]{1,80}", v) for v in values),
         "REGISTRATION")
    if not values:
        return "NO_REPLY", None
    if kind == "example":
        need(all(v in book.by_key for v in values), "EXAMPLE")
    if not all(refund_question.PROOF.fullmatch(v) and ":" in v for v in values):
        return "NEED_DIGEST", None
    if len(set(values)) != len(values):
        return "DUPLICATE", None
    # Even a full digest repeated from the disputed message is not a second source.
    copied = unicodedata.normalize("NFKC", note).casefold()
    if any(v.split(":")[1] in copied for v in values):
        return "COPIED", None
    check, _ = book.consult(note, values)
    if check["selected"] is None:
        return check["status"], None
    # Never disclose the register's assessment or after-close receipts at this point.
    chosen = check["selected"]
    return "LOCATED", {k: chosen[k] for k in ("turn", "request", "discrepancies")}


def examine(case, note, nonce, replies):
    need(type(nonce) is str and re.fullmatch(r"[0-9a-f]{32}", nonce), "REGISTRATION_ID")
    need(type(note) is str and len(note) <= MAX_NOTE and type(replies) is list and
         len(replies) <= MAX_REPLIES, "INTAKE")
    book = directory(case)
    check, _ = book.consult(note, [])
    opening = digest([VERSION, case.pin, nonce, check["input_sha256"]])
    history, selected = [], None
    question = opening
    status = check["status"]
    for reply in replies:
        fields(reply, "question_sha256", "kind", "originals")
        need(not selected and reply["question_sha256"] == question, "REGISTRATION_ORDER")
        status, selected = answer(book, note, reply)
        history.append({**reply, "status": status})
        question = digest([opening, history])
    pending = not selected and len(history) < MAX_REPLIES
    issues = list(selected["discrepancies"]) if selected else []
    if any(row["status"] in ("CONFLICT", "RECHECK_SCOPE") for row in history):
        issues.append("PRIOR_REGISTER")
    return {"nonce": nonce, "note": note, "opening": opening, "history": history,
            "status": status, "selected": selected, "issues": issues,
            "amount_matches": check["amount_matches"], "unclear_amount": check["unclear_amount"],
            "request_mentions": check["request_mentions"], "receipt_mentions": check["receipt_mentions"],
            "question_sha256": question if pending else None, "questions": len(history) + int(pending)}


def replies(entry):
    return [{k: row[k] for k in ("question_sha256", "kind", "originals")} for row in entry["history"]]


def start(case, note):
    return examine(case, note, uuid4().hex, [])


def extend(case, entry, reply):
    need(entry["question_sha256"] and entry["question_sha256"] == reply["question_sha256"], "REGISTRATION_CLOSED")
    return examine(case, entry["note"], entry["nonce"], [*replies(entry), reply])


def verify(case, entry):
    need(type(entry) is dict and type(entry["history"]) is list and len(entry["history"]) <= MAX_REPLIES, "INTAKE")
    expected = examine(case, entry["note"], entry["nonce"], replies(entry))
    need(canonical(expected) == canonical(entry), "REGISTRATION_CHANGED")
    return expected


def summary(doc):
    entry = doc["intake"]
    return {k: entry[k] for k in ("opening", "status", "questions", "issues", "selected", "question_sha256")} | {
        "replies": len(entry["history"]), "intake_sha256": digest(entry)}


def needs_review(doc):
    return not doc["result"] or doc["result"]["review"] or bool(doc.get("intake", {}).get("issues"))
