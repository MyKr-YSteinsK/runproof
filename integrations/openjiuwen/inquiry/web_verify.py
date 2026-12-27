"""Read-only local checkout service. The browser can submit bytes, never paths or live work."""
from base64 import b64decode
from hashlib import sha256
import re
import sys

from integrations.config_center.save_evidence import MAX_ARTIFACT_BYTES
from . import comparison, config_history, ticket, wire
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


def _capture(value):
    need(type(value) is str and 0 < len(value) <= 4 * ((MAX_ARTIFACT_BYTES + 2) // 3), "FILE_SIZE")
    try:
        raw = b64decode(value, validate=True)
    except ValueError:
        raise ValueError("FILE_ENCODING") from None
    need(0 < len(raw) <= MAX_ARTIFACT_BYTES, "FILE_SIZE")
    return raw


def config(doc):
    fields(doc, "op", "ticket", "ticket_pin", "originals", "reply", "reply_pin")
    old = ticket.verify(decode(doc["ticket"], doc["ticket_pin"], ticket.MAX_BYTES))
    entries = old["entries"]
    origin = entries[-1]["origin"]
    need(origin and origin["kind"] == "config", "CONFIG_TICKET_REQUIRED")
    registered = config_history.registered(entries)
    supplied = doc["originals"]
    need(type(supplied) is list and len(supplied) == 1 + len(registered), "PRIOR_SNAPSHOT_REQUIRED")
    raw = [_capture(data) for data in supplied]
    files = {sha256(data).hexdigest(): data for data in raw}
    pins = {origin["intent_sha256"], *(s["sha256"] for s in registered)}
    need(files.keys() == pins and len(files) == len(raw), "PRIOR_SNAPSHOT_MISMATCH")
    intent = files.pop(origin["intent_sha256"])
    try:
        if doc["op"] == "config_append":
            shot = _capture(doc["reply"])
            need(sha256(shot).hexdigest() == doc["reply_pin"], "WRONG_FILE")
            originals = config_history.Originals(intent, shot, tuple(files.values()))
            source, ref = originals.project()
            need(ref["reason"] not in ("TARGET_MISMATCH", "ORIGINAL_REQUEST_MISMATCH"), "ORIGINALS_DIFFER")
            packet = ticket.issue(source, previous=old, origin=ref, originals=originals)
        else:
            need(doc["reply"] is None and doc["reply_pin"] is None, "UNEXPECTED_SNAPSHOT")
            shot = files.pop(origin["snapshot_sha256"], None)
            originals = config_history.Originals(intent, shot, tuple(files.values()))
            packet = old
        observations = originals.recheck(packet["entries"])
    except config_history.Conflict as conflict:
        return conflict.result() | {"ticket_pin": doc["ticket_pin"], "reply_pin": doc["reply_pin"]}
    return {"status": "RECOMPUTED", "ticket": canonical(packet).decode("ascii"), "pin": digest(packet),
            "observations": observations, "issuer_verified": False, "writes_authorized": False, "provider_requests": 0}


def investigate(doc):
    need(type(doc) is dict, "OBJECT")
    op = doc.get("op")
    if op in ("config_recheck", "config_append"):
        return config(doc)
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
