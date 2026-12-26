"""Source-checkout transport only. No paths, live SDK, shell, server state or externally fetched bytes."""
from hashlib import sha256

from . import coverage_history, review, rollback, roster, shift, split_supplement, supplements
from .sources import PIN, canonical, digest, fields, need, strict

BASE = ("op", "raw", "pin", "register_pin")


def ascii_bytes(value, limit):
    need(type(value) is str and value.isascii() and 0 < len(value) <= limit, "FILE_SIZE_OR_ENCODING")
    return value.encode("ascii")


def incoming(files):
    need(type(files) is list and len(files) <= shift.MAX_FILES, "TOO_MANY_FILES")
    for raw in files:
        yield shift.unpack(ascii_bytes(raw, shift.MAX_INPUT), shift.MAX_INPUT)


def checked(raw, pin, register_pin):
    need(type(pin) is str and PIN.fullmatch(pin), "WRONG_FILE")
    return shift.verify(shift.unpack(ascii_bytes(raw, shift.MAX_BATCH), shift.MAX_BATCH, pin), register_pin)


def response(doc, verified, **payload):
    return {"status": "RECOMPUTED", "request_sha256": digest(doc), "pin": digest(verified),
            "register_pin": digest(verified["register"]), "issuer_verified": False,
            "writes_authorized": False, "provider_requests": 0, **payload}


def coverage_inputs(doc):
    fields(doc, *BASE, "roster", "roster_pin", "files", "pins", "registers")
    extras = (doc["files"], doc["pins"], doc["registers"])
    need(all(type(values) is list for values in extras) and len({len(values) for values in extras}) == 1
         and len(doc["files"]) < roster.MAX_BATCHES, "BATCH_LIST")
    need(all(type(pin) is str and PIN.fullmatch(pin) for pin in
             (doc["roster_pin"], doc["pin"], *doc["pins"])), "WRONG_FILE")
    inventory = shift.unpack(ascii_bytes(doc["roster"], roster.MAX_ROSTER), roster.MAX_ROSTER, doc["roster_pin"])
    inputs = [(doc["raw"], doc["pin"], doc["register_pin"]), *zip(*extras, strict=True)]
    pairs = [(shift.unpack(ascii_bytes(raw, shift.MAX_BATCH), shift.MAX_BATCH, pin), scope)
             for raw, pin, scope in inputs]
    return inventory, pairs


def coverage(doc):
    inventory, pairs = coverage_inputs(doc)
    report = roster.reconcile(inventory, doc["roster_pin"], pairs)
    return response(doc, pairs[0][0], coverage=canonical(report).decode(), coverage_pin=digest(report))


def handle(doc):
    op = doc["op"]
    if op == "shift_roster":
        return coverage(doc)
    if op == "shift_coverage_history":
        fields(doc, "op", "prior", "prior_pin", "current", "current_pin", "reports")
        need(type(doc["reports"]) is list and len(doc["reports"]) == 2, "COVERAGE_RECORDS")
        runs = []
        for key, expected in zip(("prior", "current"), doc["reports"], strict=True):
            raw = ascii_bytes(doc[key], 540000)
            need(sha256(raw).hexdigest() == doc[key + "_pin"], "WRONG_FILE")
            payload = strict(raw)
            need(payload.get("op") == "shift_roster", "COVERAGE_INPUT")
            inventory, pairs = coverage_inputs(payload)
            proof = ascii_bytes(expected, coverage_history.MAX_REPORT)
            runs.append(coverage_history.replay(inventory, payload["roster_pin"], pairs, proof))
        result = coverage_history.compare(*runs)
        return response(doc, pairs[0][0], record=canonical(result).decode(), record_pin=digest(result))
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
                  "shift_grade": ("reply", "reply_pin"), "shift_request_evidence": ("selections",),
                  "shift_accept_evidence": ("order", "order_pin", "files", "pins"),
                  "shift_split_evidence": ("order", "order_pin", "files", "pins"),
                  "shift_resume_split": ("order", "order_pin", "files", "pins", "prior", "prior_record", "prior_record_pin")}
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
        elif op == "shift_request_evidence":
            order = supplements.request(batch, pin, doc["selections"])
            return response(doc, batch, order=canonical(order).decode(), order_pin=digest(order))
        elif op in ("shift_accept_evidence", "shift_split_evidence", "shift_resume_split"):
            need(type(doc["order_pin"]) is str and PIN.fullmatch(doc["order_pin"]), "WRONG_FILE")
            order = shift.unpack(ascii_bytes(doc["order"], supplements.MAX_REQUEST), supplements.MAX_REQUEST,
                                 doc["order_pin"])
            files, pins = doc["files"], doc["pins"]
            minimum = 0 if op == "shift_resume_split" else 1
            need(type(files) is list and type(pins) is list and minimum <= len(files) == len(pins) <= shift.MAX_FILES,
                 "REQUESTED_TICKETS")
            need(all(type(expected) is str and PIN.fullmatch(expected) for expected in pins), "WRONG_FILE")
            packets = (shift.unpack(ascii_bytes(raw, shift.MAX_INPUT), shift.MAX_INPUT, expected)
                       for raw, expected in zip(files, pins, strict=True))
            if op == "shift_split_evidence":
                follow, report = split_supplement.prepare(batch, pin, order, packets)
                return response(doc, batch, supplement=canonical(follow).decode(),
                                record=canonical(report).decode(), record_pin=digest(report))
            if op == "shift_resume_split":
                record_pin = doc["prior_record_pin"]
                need(type(record_pin) is str and PIN.fullmatch(record_pin), "WRONG_FILE")
                limit = split_supplement.MAX_REPORT
                saved = shift.unpack(ascii_bytes(doc["prior_record"], limit), limit, record_pin)
                prior = shift.unpack(ascii_bytes(doc["prior"], shift.MAX_BATCH), shift.MAX_BATCH,
                                     split_supplement.saved_batch_pin(saved))
                try:
                    follow, report, progress = split_supplement.resume(batch, pin, order, prior, saved, packets)
                except split_supplement.RevisionConflict as exc:
                    return {"status": "REJECTED", "reason": str(exc), "position": exc.position,
                            "writes_authorized": False}
                return response(doc, batch, supplement=canonical(follow).decode(),
                                record=canonical(report).decode(), record_pin=digest(report), resumed=progress)
            batch, changes, copies = supplements.apply(batch, pin, order, packets)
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
