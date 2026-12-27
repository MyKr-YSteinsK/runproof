"""Read-only local checkout service. The browser can submit bytes, never paths or live work."""
import re
import sys

from . import comparison, ticket, wire
from .sources import LIMIT, canonical, digest, fields, need, strict

MAX_REQUEST = 540000


def decode(raw, pin, limit):
    need(type(raw) is str and len(raw) <= limit and raw.isascii(), "FILE_SIZE_OR_ENCODING")
    doc = strict(raw.encode("ascii"))
    need(canonical(doc) == raw.encode("ascii") and digest(doc) == pin, "WRONG_FILE")
    return doc


def recorded(doc):
    fields(doc, "op", "case", "group")
    group = doc["group"]
    need(group in ("primary", "holdout", "original", "indexed"), "STUDY_GROUP")
    paired = group in ("indexed", "original")
    spec = comparison.protocol(paired)
    archive, totals = comparison.archived(paired)
    for idx, row in enumerate(spec["trials"]):
        if row["case"] == doc["case"] and row["group"] == group:
            src, report = comparison.reconstruct(row, archive["cases"][idx], set())
            engines = totals["totals"][group]
            meta = {"group": group, "case": row["case"], "trial": idx + 1, "paired": paired,
                    "measured_ms": archive["cases"][idx]["elapsed_ms"], "scores": engines,
                    "source_sha256": digest(src), "archive_sha256": digest(archive)}
            if group == "indexed":
                # Show exactly what the model could use before the proposal, not later evidence.
                meta["row_index"] = wire.index({"request": report["request"], "observations": {
                    step["action"]: step["result"] for step in report["steps"][:-1]}})
            return ticket.issue(src, report), meta
    raise ValueError("SCENARIO")


def consult(doc):
    from . import refund_question as question
    fields(doc, "op", "raw", "pin", "note", "originals", "suggestion")
    if doc["raw"] is None:
        need(doc["pin"] is None, "PRACTICE_ONLY")
        directory = question.Directory(question.example(), practice=True)
    else:
        directory = question.Directory(decode(doc["raw"], doc["pin"], question.LIMIT))
    result = question.answer(*directory.consult(doc["note"], doc["originals"], doc["suggestion"]))
    return {"status": "RECOMPUTED", "answer": canonical(result).decode("ascii"), "pin": digest(result),
            "issuer_verified": False, "writes_authorized": False, "provider_requests": 0}


def investigate(doc):
    need(type(doc) is dict, "OBJECT")
    op = doc.get("op")
    if op == "refund_question":
        return consult(doc)
    if type(op) is str and op.startswith("shift_"):
        from . import shift_web
        return shift_web.handle(doc)
    meta = None
    if op == "recorded":
        packet, meta = recorded(doc)
    elif op == "example_original":
        fields(doc, "op", "ticket", "ticket_pin", "group", "variant")
        prior = ticket.verify(decode(doc["ticket"], doc["ticket_pin"], ticket.MAX_BYTES))
        known, _ = recorded({"op": "recorded", "group": doc["group"], "case": "missing"})
        need(digest(prior) == digest(known), "NOT_THE_EXAMPLE")
        need(doc["variant"] in ("restored", "replacement"), "EXAMPLE_ORIGINAL")
        spec = comparison.protocol(doc["group"] in ("indexed", "original"))
        seed = next(row["seed"] for row in spec["trials"] if row["group"] == doc["group"])
        original = comparison.sample(doc["variant"], seed)["original"]
        packet = ticket.supplement(prior, original)
    elif op == "source":
        fields(doc, "op", "raw", "pin")
        packet = ticket.issue(decode(doc["raw"], doc["pin"], LIMIT))
    elif op == "check":
        fields(doc, "op", "raw", "pin")
        packet = ticket.verify(decode(doc["raw"], doc["pin"], ticket.MAX_BYTES))
    elif op in ("restore", "supplement"):
        fields(doc, "op", "raw", "pin", "ticket", "ticket_pin")
        prior = ticket.verify(decode(doc["ticket"], doc["ticket_pin"], ticket.MAX_BYTES))
        evidence = decode(doc["raw"], doc["pin"], LIMIT)
        if op == "restore":
            packet = ticket.supplement(prior, evidence)
        else:
            packet = ticket.issue(evidence, previous=prior)
    else:
        raise ValueError("OFFLINE_ONLY")
    return {"status": "RECOMPUTED", "ticket": canonical(packet).decode("ascii"), "pin": digest(packet),
            "study": meta, "issuer_verified": False, "writes_authorized": False, "provider_requests": 0}


def handle(raw):
    try:
        need(len(raw) <= MAX_REQUEST, "REQUEST_TOO_LARGE")
        result = investigate(strict(raw))
        need(len(canonical(result)) <= 512 * 1024, "RESPONSE_TOO_LARGE")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z_]{3,60}", str(exc)) else "UNREADABLE"
        result = {"status": "REJECTED", "reason": reason, "writes_authorized": False}
    return canonical(result)


if __name__ == "__main__":
    sys.stdout.buffer.write(handle(sys.stdin.buffer.read(MAX_REQUEST + 1)))
