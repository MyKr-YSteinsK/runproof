"""Offline desk choices. A reviewed note can restrict a question but can never answer it."""
from hashlib import sha256
from pathlib import Path

from . import offer_run, one_question as trial
from .sources import canonical, need, read_bytes, strict

VERSION = "runproof-refund-desk/v4"
REFERENCE = "6e79adc1ad0ecebaa7452bd93f6cdc830f652eabf65f733fdbfa39f851758b43"
ARCHIVE = Path(__file__).with_name("one_question_choices.json")


def recording():
    """Read again at use and verification. Verify all rows, not just the one on the screen."""
    raw = read_bytes(ARCHIVE)
    need(sha256(raw).hexdigest() == REFERENCE, "QUESTION_RECORD")
    saved = strict(raw)
    need(canonical(offer_run.archive(saved["answers"], one=True)) == raw, "QUESTION_PROTOCOL")
    return saved


def card(task, saved):
    row = saved["answers"][task.number - 1]
    return {"number": task.number, "language": task.language, "note": task.note,
            "terms": trial.keyword(task.note), "advice": row["advice"], "rejection": row["rejection"],
            "protocol_sha256": saved["protocol_sha256"], "record_sha256": REFERENCE,
            "prompt_sha256": row["meter"]["wire_sha256"], "reply_sha256": row["meter"]["reply_sha256"]}


def menu():
    try:
        saved = recording()
    except (OSError, ValueError):
        # A broken or missing optional recording must not block the direct filing path.
        return []
    return [card(task, saved) for task in trial.tasks()]


def plan(number, use):
    """Number zero is a direct statement. Otherwise retain the original even after a correction."""
    deck = trial.tasks()
    need(type(number) is int and 0 <= number <= len(deck), "QUESTION_NUMBER")
    need(use in trial.OPTIONS or (number and use == "recorded"), "QUESTION_FIELD")
    source = card(deck[number - 1], recording()) if number else None
    if use == "recorded":
        need(source["advice"] is not None, "QUESTION_REJECTED")
        field = source["advice"]["field"]
    else:
        field = use
    return {"number": number, "use": use, "field": field, "source": source}


def check(value):
    need(type(value) is dict, "QUESTION_CHOICE")
    checked = plan(value.get("number"), value.get("use"))
    need(canonical(checked) == canonical(value), "QUESTION_CHANGED")
    return checked


def can_answer(choice):
    """Synthetic cue card and respondent only. Never used by the planner or file selector."""
    index = choice["number"]
    return not index or trial.tasks()[index - 1].available == choice["field"]
