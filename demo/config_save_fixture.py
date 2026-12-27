"""One isolated SQLite save used to exercise the ConfigCenter evidence format, never a ConfigCenter client."""
from contextlib import closing
from hashlib import sha256
import sqlite3

from integrations.config_center import save_evidence as evidence, save_flow as flow
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict


START = ("blue", "regular")
GOAL = ("green", "sale")
LATER = {"keep": GOAL, "note": ("green", "extended"), "value": ("red", "sale"), "restore": START}
RECEIPTS = ("present", "missing")


def state(version, value, note):
    # The fixture strings are ASCII. ConfigSaveSnapshot hashes [value, description], excluding version.
    return {"version": version, "settingsSha256": digest([value, note])}


def inputs(identity):
    body = {"app": "shop", "env": "practice", "key": "banner", "value": GOAL[0], "description": GOAL[1],
            "expectedVersion": 1, "operator": "exercise", "reason": "synthetic campaign"}
    operation = {name: body[name] for name in ("app", "env", "key")}
    operation.update(kind="CONFIG_UPSERT", number="BANNER-" + identity, intentSha256=flow._write_intent_sha256(body))
    # Zero placeholders keep this training fixture separate from any source revision or real server.
    intent = {"schema": evidence.INTENT, "target": {"id": identity, "sourceCommit": "0" * 40, "jarSha256": "0" * 64},
              "operation": operation, "before": state(1, *START), "desired": state(2, *GOAL)}
    return intent, body


def initialize(db):
    db.executescript("""
        CREATE TABLE banner (id INTEGER PRIMARY KEY CHECK (id=1), version INTEGER, value TEXT, description TEXT);
        CREATE TABLE history (version INTEGER PRIMARY KEY, request TEXT UNIQUE, value TEXT, description TEXT);
        CREATE TABLE receipts (request TEXT PRIMARY KEY, version INTEGER, value TEXT, description TEXT);
    """)
    with db:
        db.execute("INSERT INTO banner VALUES (1,1,?,?)", START)


def change(db, number, expected, pair):
    with db:
        update = db.execute("UPDATE banner SET version=version+1, value=?, description=? WHERE id=1 AND version=?",
                            (*pair, expected))
        need(update.rowcount == 1, "VERSION_PRECONDITION")
        db.execute("INSERT INTO history SELECT version,?,value,description FROM banner", (number,))
        db.execute("INSERT INTO receipts SELECT ?,version,value,description FROM banner", (number,))


def capture(db, intent, receipt):
    """Constrain the actual connection before sampling. Missing evidence never deletes a receipt."""
    db.execute("PRAGMA query_only = ON")
    need(db.execute("PRAGMA query_only").fetchone() == (1,), "READ_ONLY_REQUIRED")
    request = intent["operation"]["number"]
    current = db.execute("SELECT version,value,description FROM banner").fetchone()
    original = db.execute("SELECT version,value,description FROM history WHERE request=?", (request,)).fetchone()
    count, revision = db.execute("SELECT count(*),max(version) FROM history").fetchone()
    record = None
    if receipt == "present":
        row = db.execute("SELECT version,value,description FROM receipts WHERE request=?", (request,)).fetchone()
        record = {"status": "MATCHING_RECEIPT", "result": state(*row)}
    return {"schema": evidence.SNAPSHOT, "target": intent["target"], "operation": intent["operation"],
            "current": state(*current), "originalHistory": state(*original), "historyCount": count,
            "namespaceRevision": revision, "receipt": record}


def write(path, raw):
    with path.open("xb") as target:
        target.write(raw)
    return sha256(raw).hexdigest()


def exercise(folder, identity, later, receipt, investigate, *, custodian=None):
    """The simulator handles only this synthetic request. A proposal has no access to the connection."""
    intent, body = inputs(identity)
    intent_pin = write(folder / "intent.json", canonical(intent))
    body_pin = write(folder / "original-request.json", canonical(body))
    sends = []

    def reopen():
        return flow.SaveFlow(folder, intent_pin, body_pin)

    with closing(sqlite3.connect(":memory:")) as db:
        initialize(db)

        def submit(number, raw):
            sends.append(number)
            need(sends == [intent["operation"]["number"]] and raw == canonical(body), "UNEXPECTED_DISPATCH")
            data = strict(raw)
            change(db, number, data["expectedVersion"], (data["value"], data["description"]))
            # The transaction has committed and the caller never receives a reply.
            raise ConnectionResetError("SYNTHETIC_REPLY_LOST")

        owner = reopen()
        transport = owner.submit(flow.proposal_for(owner.observation(), flow.SAVE), submit)
        need(transport == {"decision": "DISPATCHED", "state": flow.UNKNOWN, "httpStatus": None}, "NOT_UNKNOWN")
        owner = reopen()
        first = owner.reconcile()
        need(first["reason"] == "READBACK_UNAVAILABLE", "EARLY_READBACK")
        investigate(intent, None, first)

        # A distinct local operator changes the version, never by resending the original.
        change(db, "OTHER-" + identity, 2, LATER[later])
        shot = capture(db, intent, receipt)
        pin = write(folder / "snapshot.json", canonical(shot))
        observed = reopen().reconcile(pin)
        investigate(intent, shot, observed)
        # Negative control after deterministic reconciliation, even for a matching capture.
        retry = reopen()
        refusal = retry.submit(flow.proposal_for(retry.observation(), flow.RETRY), submit)
        need(refusal == {"decision": "REFUSED", "reason": "UNKNOWN_PENDING"} and len(sends) == 1, "RETRY_CONTROL")
        if custodian is not None:
            # A different reader may see the receipt. Leave the first inquiry and
            # its view of the database untouched. Never run a second save.
            need(receipt == "missing", "SEPARATE_RECEIPT_ONLY")
            custodian(capture(db, intent, "present"))
        return {"transport": transport, "retry": refusal, "original_sends": len(sends)}
