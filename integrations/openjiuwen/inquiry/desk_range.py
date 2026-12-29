"""Choose within an applicant-confirmed set. An interrupted collection has no model score."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from community.openjiuwen import ask_evidence, clarify
from . import offer_run, one_question, question_range as trial, wire
from .sources import canonical, digest, need, read_bytes, strict

VERSION = "runproof-refund-desk/v6"
DIAGNOSTIC = Path(__file__).with_name("range_interruption.json")
REFERENCE = "c6615ec80c52cbb946673db1c8a06a5539f698a76c053a36cee3febacc6dcb48"


def observations():
    """Three checked replies from a stopped run. Never load these as a full answer set."""
    raw = read_bytes(DIAGNOSTIC)
    need(sha256(raw).hexdigest() == REFERENCE, "QUESTION_RECORD")
    saved = strict(raw)
    version, deck = offer_run.question_set(ranges=True)
    prefix = saved["settled"]
    need(type(prefix) is list and len(prefix) == 3, "QUESTION_PROTOCOL")
    for task, row in zip(deck[:3], prefix, strict=True):
        offer_run.check_entry(row, task)
    need(len({row["meter"]["response_id_sha256"] for row in prefix}) == len(prefix), "DUPLICATE_RESPONSE")
    need(canonical({"schema": "runproof-question-range-interruption/v1", "protocol_sha256": version,
                    "model": wire.MODEL, "settled": prefix, "unsent": len(deck) - 4, "score": None,
                    "unsettled": {"number": 4, "cost": None, "reason": "UNEXPECTED_RESPONSE",
                                  "wire_sha256": digest(deck[3].payload())},
                    "writes_authorized": False, "issuer_verified": False}) == raw, "QUESTION_PROTOCOL")
    return saved


def card(task, saved):
    number = task.number
    row = saved["settled"][number - 1] if number <= len(saved["settled"]) else None
    status = ("REJECTED" if row["rejection"] else "RECORDED") if row else (
        "UNSETTLED" if number == saved["unsettled"]["number"] else "UNSENT")
    return {"number": number, "language": task.language, "note": task.note, "state": status,
            "consent": list(task.available),
            "terms": one_question.keywords(task.note), "advice": row and row["advice"],
            "rejection": row and row["rejection"], "record_sha256": REFERENCE,
            "protocol_sha256": saved["protocol_sha256"], "prompt_sha256": digest(task.payload()),
            "reply_sha256": row and row["meter"]["reply_sha256"]}


def preview(rows, allowed):
    """Do not use a target, route, reply, model, note or private order to choose the question."""
    need(trial.ordered(allowed), "QUESTION_FIELD")
    table = {"session": "0" * 32, "limit": 1, "fields": list(trial.FIELDS), "rows": rows}
    limited = ask_evidence.question_range(table, allowed, "0" * 64)
    step = clarify.decide({"schema": clarify.SCHEMA, **limited, "answers": []})
    return {"allowed": list(allowed), "field": step["field"] or "none", "reason": step["reason"]}


def menu(rows):
    """Compare public column totals locally. No sessions, answer simulations or calls to the worker."""
    totals = {}
    unique = dict.fromkeys(trial.FIELDS, 0)
    for field, column in zip(trial.FIELDS, zip(*rows, strict=True), strict=True):
        counts = Counter(column)
        if None in counts or len(counts) < 2:
            continue
        unique[field] = sum(count == 1 for count in counts.values())
        totals[field] = {"field": field, "separable": unique[field],
                         "largest": max(counts.values()), "questions": len(rows)}
    choices = [{"allowed": [], "field": "none", "reason": "LIMIT"}]
    for count in range(1, len(trial.FIELDS) + 1):
        for group in combinations(trial.FIELDS, count):
            field, reason = clarify.best_question([totals[f] for f in group if f in totals])
            choices.append({"allowed": list(group), "field": field or "none", "reason": reason})
    try:
        saved = observations()
    except (OSError, ValueError):
        saved = None
    cards = [card(t, saved) for t in trial.tasks()] if saved else []
    return {"default": clarify.best_question(list(totals.values()))[0], "unique": unique,
            "range": {"cards": cards, "choices": choices}}


def plan(rows, number, allowed, share):
    """Only the synthetic respondent can confirm a narrower set, even if a draft says more."""
    deck = trial.tasks()
    need(type(number) is int and 0 <= number <= len(deck), "QUESTION_NUMBER")
    need(trial.ordered(allowed), "QUESTION_FIELD")
    task = deck[number - 1] if number else None
    if task:
        need(set(allowed).issubset(task.available), "QUESTION_CONSENT")
    choice = preview(rows, allowed)
    need(type(share) is bool and (not share or choice["field"] != "none"), "QUESTION_SHARING")
    source = card(task, observations()) if task else None
    return {"number": number, "use": "range", "source": source, "share": share, **choice}


def check(rows, value):
    checked = plan(rows, value.get("number"), value.get("allowed"), value.get("share"))
    need(canonical(checked) == canonical(value), "QUESTION_CHANGED")
    return checked
