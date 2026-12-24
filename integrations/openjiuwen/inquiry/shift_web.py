"""Source-checkout transport only. No paths, live SDK, shell, server state or externally fetched bytes."""
from hashlib import sha256

from . import review, rollback, roster, shift
from .sources import canonical, digest, fields, need, strict

BASE = ("op", "raw", "pin", "register_pin")


def ascii_bytes(value, limit):
    need(type(value) is str and value.isascii() and 0 < len(value) <= limit, "FILE_SIZE_OR_ENCODING")
    return value.encode("ascii")


def incoming(files):
    need(type(files) is list and len(files) <= shift.MAX_FILES, "TOO_MANY_FILES")
    for raw in files:
        yield shift.unpack(ascii_bytes(raw, shift.MAX_INPUT), shift.MAX_INPUT)


def checked(raw, pin, register_pin):
    return shift.verify(shift.unpack(ascii_bytes(raw, shift.MAX_BATCH), shift.MAX_BATCH, pin), register_pin)


def response(doc, verified, **payload):
    return {"status": "RECOMPUTED", "request_sha256": digest(doc), "pin": digest(verified),
            "register_pin": digest(verified["register"]), "issuer_verified": False,
            "writes_authorized": False, "provider_requests": 0, **payload}


def coverage(doc):
    fields(doc, *BASE, "roster", "roster_pin", "files", "pins", "registers")
    extras = (doc["files"], doc["pins"], doc["registers"])
    need(all(type(values) is list for values in extras) and len({len(values) for values in extras}) == 1
         and len(doc["files"]) < roster.MAX_BATCHES, "BATCH_LIST")
    inventory = shift.unpack(ascii_bytes(doc["roster"], roster.MAX_ROSTER), roster.MAX_ROSTER, doc["roster_pin"])
    inputs = [(doc["raw"], doc["pin"], doc["register_pin"]), *zip(*extras, strict=True)]
    pairs = [(shift.unpack(ascii_bytes(raw, shift.MAX_BATCH), shift.MAX_BATCH, pin), scope)
             for raw, pin, scope in inputs]
    report = roster.reconcile(inventory, doc["roster_pin"], pairs)
    return response(doc, pairs[0][0], coverage=canonical(report).decode(), coverage_pin=digest(report))


def handle(doc):
    op = doc["op"]
    if op == "shift_roster":
        return coverage(doc)
    if op == "shift_roster_example":
        from .roster_example import exercise
        fields(doc, "op")
        inventory, files = exercise()
        return response(doc, files["saved"], roster=canonical(inventory).decode(),
                        samples={key: canonical(batch).decode() for key, batch in files.items()})
    changes, copies = None, 0
    if op == "shift_example":
        fields(doc, "op")
        batch, _ = shift.example()
    elif op == "shift_review_example":
        fields(doc, "op")
        batch = shift.review_example()
    elif op == "shift_send":
        fields(doc, "op", "files")
        batch, copies = shift.send(incoming(doc["files"]))
    elif op == "shift_receive":
        fields(doc, "op", "register", "register_pin", "files")
        data = ascii_bytes(doc["register"], shift.MAX_REGISTER)
        register = shift.unpack(data, shift.MAX_REGISTER, doc["register_pin"])
        batch, copies = shift.receive(register, doc["register_pin"], incoming(doc["files"]))
    else:
        extras = {"shift_check": (), "shift_supply": ("files",), "shift_extend": ("files",), "shift_finish": (),
                  "shift_compare": ("prior", "prior_pin", "prior_register_pin"), "shift_review": (),
                  "shift_follow": ("mode",),
                  "shift_grade": ("reply", "reply_pin")}
        need(op in extras, "OFFLINE_ONLY")
        fields(doc, *BASE, *extras[op])
        pin = doc["register_pin"]
        batch = checked(doc["raw"], doc["pin"], pin)
        if op in ("shift_supply", "shift_extend", "shift_finish"):
            old = batch
            if op == "shift_finish":
                first, full = shift.example()
                need(digest(old) == digest(first), "NOT_THE_EXAMPLE")
                files = full["packets"][-2:]
            else:
                files = incoming(doc["files"])
            batch, copies = shift.supply(old, pin, files, extend=op == "shift_extend")
            changes = shift.compare(old, pin, batch, digest(batch["register"]))
        elif op == "shift_compare":
            before = checked(doc["prior"], doc["prior_pin"], doc["prior_register_pin"])
            changes = shift.compare(before, doc["prior_register_pin"], batch, pin)
        elif op == "shift_follow":
            need(type(doc["mode"]) is str, "FOLLOWUP_MODE")
            audit = rollback.audit(batch, pin, mode=doc["mode"])
            return response(doc, batch, record=canonical(audit).decode(), record_pin=digest(audit))
        elif op == "shift_review":
            sheet = review.worksheet(batch, pin)
            return response(doc, batch, worksheet=canonical(sheet).decode(), template=canonical(review.template(sheet)).decode(),
                            audit=rollback.audit(batch, pin))
        elif op == "shift_grade":
            raw = ascii_bytes(doc["reply"], review.MAX_REPLY)
            need(sha256(raw).hexdigest() == doc["reply_pin"], "WRONG_REPLY")
            return response(doc, batch, grade=review.grade(batch, pin, strict(raw)), file_sha256=doc["reply_pin"])
    return response(doc, batch, batch=canonical(batch).decode(), changes=changes, copies_ignored=copies)
