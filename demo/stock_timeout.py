"""Recover the business result after a synthetic stock request loses its reply."""

import argparse
from contextlib import closing
import json
from os.path import lexists
from pathlib import Path
import re
import sqlite3
import stat
import sys
from uuid import uuid4

from demo import stock_reservation as stock
from demo.prepare_openjiuwen import ROOT, local
from integrations.openjiuwen.inquiry.session import Once, make_dir, write_new
from integrations.openjiuwen.inquiry.sources import PIN, digest, fields, identifier, need, number, pinned
from runtime.runproof_runtime.effectwitness.product_local_ports import SQLITE_WAL_UNSUPPORTED, preflight_sqlite_read


SCHEMA = "runproof-stock-timeout/v1"
SCOPE = stock.SCOPE | {"scope": "SYNTHETIC_STOCK_TIMEOUT"}
REGISTRATION = "registration.json"
READBACK = "readback.json"
DB_NAME = "stock.sqlite3"
APPLICATION_ID = 0x52504653
MAX_DB_BYTES = 256 * 1024
TABLES = """
CREATE TABLE binding(source_id TEXT NOT NULL, registration_sha256 TEXT NOT NULL);
CREATE TABLE inventory(warehouse TEXT NOT NULL, sku TEXT NOT NULL, available INTEGER NOT NULL, observed_at INTEGER NOT NULL);
CREATE TABLE terminal(request_id TEXT NOT NULL PRIMARY KEY, registration_sha256 TEXT NOT NULL,
                      outcome TEXT NOT NULL, reservation_id TEXT, tick INTEGER NOT NULL);
CREATE TABLE releases(request_id TEXT NOT NULL, reservation_id TEXT NOT NULL, units INTEGER NOT NULL,
                      reason TEXT NOT NULL, tick INTEGER NOT NULL);
"""


def simulate_lost_response(db, request, registration_pin, reservation, case):
    req = request["request_id"]
    tick = request["requested_at"]
    db.execute("BEGIN")
    db.execute("UPDATE inventory SET available=available-?", (request["units"],))
    db.execute("INSERT INTO terminal VALUES (?,?,'COMMITTED',?,?)", (req, registration_pin, reservation, tick))
    if case == "expired":
        db.commit()
    else:
        db.rollback()
        if case == "rolled-back":
            # A rollback receipt must survive in a separate transaction.
            with db:
                db.execute("INSERT INTO terminal VALUES (?,?,'ROLLED_BACK',NULL,?)", (req, registration_pin, tick))
    raise TimeoutError("SYNTHETIC_RESPONSE_WITHHELD")


def rehearse(output):
    root = make_dir(output)
    cases = {}
    for label in ("expired", "rolled-back", "missing-terminal"):
        folder = root / label
        folder.mkdir()
        request = stock.sample_request()
        registration = {"schema": SCHEMA, "source_id": uuid4().hex, "request": request}
        pin = write_new(folder / REGISTRATION, registration)
        reservation = f"HOLD-{uuid4().hex[:12].upper()}"
        db_path = folder / DB_NAME
        with db_path.open("xb"):
            pass
        with closing(sqlite3.connect(db_path, timeout=0.5)) as db:
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(TABLES)
            with db:
                db.execute("INSERT INTO binding VALUES (?,?)", (registration["source_id"], pin))
                db.execute("INSERT INTO inventory VALUES (?,?,?,?)", (
                    request["warehouse"], request["sku"], request["before"], request["expires_at"] + 10,
                ))
            try:
                simulate_lost_response(db, request, pin, reservation, label)
            except TimeoutError:
                client = {"request_id": request["request_id"], "status": "UNKNOWN_OUTCOME", "attempts": 1,
                          "fault": {"kind": "RESPONSE_WITHHELD", "planned": True, "triggered": True,
                                    "observed": True, "agent_exposed": False}}
                write_new(folder / "client.json", client)
            else:
                raise ValueError("FAULT_NOT_OBSERVED")
            after_attempt = db.execute("SELECT available FROM inventory").fetchone()[0]
            if label == "expired":
                with db:
                    db.execute("UPDATE inventory SET available=available+?", (request["units"],))
                    db.execute("INSERT INTO releases VALUES (?,?,?,'EXPIRED',?)", (
                        request["request_id"], reservation, request["units"], request["expires_at"],
                    ))
            final = db.execute("SELECT available FROM inventory").fetchone()[0]
        cases[label] = {"folder": str(folder), "registration_sha256": pin, "client": client,
                        "fixture_available": [request["before"], after_attempt, final]}
    return {"status": "REHEARSED", "cases": cases, **SCOPE}


def validate_registration(registration):
    fields(registration, "schema", "source_id", "request")
    need(registration["schema"] == SCHEMA, "REGISTRATION_SCHEMA")
    source = registration["source_id"]
    need(isinstance(source, str) and re.fullmatch("[0-9a-f]{32}", source), "SOURCE_ID")
    stock.validate_request(registration["request"])


def collect(path, registration, pin):
    info = path.stat()
    need(stat.S_ISREG(info.st_mode) and 100 <= info.st_size <= MAX_DB_BYTES, "SOURCE_FILE_SIZE")
    preflight_sqlite_read(path)
    need(not any(lexists(path.with_name(path.name + suffix)) for suffix in ("-wal", "-shm", "-journal")),
         "SOURCE_COMPANION_FILES")
    request_id = registration["request"]["request_id"]
    source_id = registration["source_id"]
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        need(db.execute("PRAGMA application_id").fetchone() == (APPLICATION_ID,), "SOURCE_FORMAT")
        need(db.execute("SELECT source_id, registration_sha256 FROM binding LIMIT 2").fetchall()
             == [(source_id, pin)], "SOURCE_BINDING_MISMATCH")
        db.row_factory = sqlite3.Row
        inventory = db.execute("SELECT warehouse, sku, available, observed_at FROM inventory LIMIT 2").fetchall()
        need(len(inventory) == 1, "SOURCE_INVENTORY")
        terminal = db.execute(
            "SELECT request_id, registration_sha256, outcome, reservation_id, tick "
            "FROM terminal WHERE request_id=? LIMIT 2", (request_id,),
        ).fetchall()
        need(len(terminal) <= 1, "CONFLICTING_TERMINALS")
        receipt = dict(terminal[0]) if terminal else None
        releases = db.execute(
            "SELECT request_id, reservation_id, units, reason, tick FROM releases "
            "WHERE request_id=? OR reservation_id=? ORDER BY tick, rowid LIMIT 2",
            (request_id, receipt["reservation_id"] if receipt else None),
        ).fetchall()
    return {"source_id": source_id, "registration_sha256": pin, "inventory": dict(inventory[0]),
            "terminal": receipt, "releases": [dict(row) for row in releases]}


def evaluate_readback(registration, observed):
    fields(observed, "source_id", "registration_sha256", "inventory", "terminal", "releases")
    request = registration["request"]
    pin = digest(registration)
    need(observed["source_id"] == registration["source_id"] and observed["registration_sha256"] == pin,
         "SOURCE_BINDING_MISMATCH")
    terminal, releases, inventory = observed["terminal"], observed["releases"], observed["inventory"]
    need(type(releases) is list and len(releases) <= 2, "RELEASE_RECORDS")
    fields(inventory, *stock.TARGET, "available", "observed_at")
    for row in releases:
        fields(row, "request_id", "reservation_id", "units", "reason", "tick")
        for key in ("request_id", "reservation_id", "reason"):
            identifier(row[key])
        number(row["units"], 1)
        number(row["tick"])

    trail = {"registration_sha256": pin, "source_id": registration["source_id"],
             "terminal_receipt": terminal, "release_records": releases}
    identity = {key: request[key] for key in stock.BINDING}
    history = {"through": inventory["observed_at"], "events": []}

    def result():
        return stock.evaluate(request, inventory, history) | trail | SCOPE

    def hold(reason):
        return result() | {"status": "NEEDS_REVIEW", "reason": reason}

    if terminal is None:
        return result()
    fields(terminal, "request_id", "registration_sha256", "outcome", "reservation_id", "tick")
    identifier(terminal["request_id"])
    number(terminal["tick"])
    terminal_pin = terminal["registration_sha256"]
    need(isinstance(terminal_pin, str) and PIN.fullmatch(terminal_pin), "TERMINAL_FINGERPRINT")
    need(terminal["outcome"] in ("COMMITTED", "ROLLED_BACK"), "TERMINAL_OUTCOME")
    reservation = terminal["reservation_id"]
    rolled_back = terminal["outcome"] == "ROLLED_BACK"
    if rolled_back:
        need(reservation is None, "ROLLBACK_HAS_RESERVATION")
    else:
        identifier(reservation)
    if terminal["request_id"] != request["request_id"] or terminal_pin != pin:
        return hold("TERMINAL_BINDING_MISMATCH")
    if len(releases) > 1 or (rolled_back and releases):
        return hold("CONFLICTING_RELEASES")
    history["events"].append({**identity, "action": "ROLLBACK" if rolled_back else "RESERVE",
                              "reservation_id": reservation, "tick": terminal["tick"]})
    if not releases:
        return result()
    release = releases[0]
    if release["reservation_id"] != reservation or release["request_id"] != request["request_id"]:
        return hold("RELEASE_BINDING_MISMATCH")
    if release["units"] != request["units"]:
        return hold("RELEASE_QUANTITY_MISMATCH")
    if release["reason"] != "EXPIRED":
        return hold("RELEASE_CAUSE_UNCONFIRMED")
    history["events"].append({**identity, "action": "EXPIRE", "reservation_id": reservation, "tick": release["tick"]})
    return result()


def rejection(error, file, fallback="UNREADABLE_EVIDENCE"):
    reason = str(error)
    return {"status": "REJECTED", "reason": reason if re.fullmatch("[A-Z_]{2,64}", reason) else fallback,
            "file": file, **SCOPE}


def recover(folder, registration_pin, output):
    try:
        relative = folder.absolute().relative_to(ROOT)
        need(len(relative.parts) >= 2 and relative.parts[0] == ".local" and ".." not in relative.parts,
             "SOURCE_SCOPE")
        location = local(ROOT, relative)
        need(isinstance(registration_pin, str) and PIN.fullmatch(registration_pin), "REGISTRATION_PIN")
        registration = pinned(local(ROOT, location / REGISTRATION), registration_pin)
        validate_registration(registration)
    except (ValueError, OSError, RecursionError) as error:
        return rejection(error, REGISTRATION)
    try:
        observed = collect(local(ROOT, location / DB_NAME), registration, registration_pin)
    except (sqlite3.Error, OSError, ValueError) as error:
        reason = str(error)
        if reason != SQLITE_WAL_UNSUPPORTED and not re.fullmatch("[A-Z_]{2,64}", reason):
            reason = "SOURCE_UNAVAILABLE"
        return {"status": "NEEDS_REVIEW", "reason": reason, "file": DB_NAME, **SCOPE}
    try:
        result = evaluate_readback(registration, observed)
    except (ValueError, RecursionError) as error:
        return rejection(error, READBACK)
    try:
        root = make_dir(output)
        pins = {REGISTRATION: write_new(root / REGISTRATION, registration), READBACK: write_new(root / READBACK, observed)}
        index_pin = write_new(root / "index.json", {"schema": SCHEMA, "files": pins})
    except (ValueError, OSError) as error:
        return rejection(error, "index.json", "OUTPUT_UNAVAILABLE")
    return {**result, "index_sha256": index_pin, "folder": str(root)}


def verify(folder, index_pin):
    try:
        index = pinned(folder / "index.json", index_pin)
        fields(index, "schema", "files")
        need(index["schema"] == SCHEMA, "INDEX_SCHEMA")
        pins = index["files"]
        fields(pins, REGISTRATION, READBACK)
        need(all(isinstance(pin, str) and PIN.fullmatch(pin) for pin in pins.values()), "FILE_FINGERPRINT")
    except (ValueError, OSError, RecursionError) as error:
        return rejection(error, "index.json")
    documents, missing = {}, []
    for file in (REGISTRATION, READBACK):
        try:
            document = pinned(folder / file, pins[file])
            if file == REGISTRATION:
                validate_registration(document)
        except FileNotFoundError:
            missing.append({"file": file, "sha256": pins[file]})
        except (ValueError, OSError, RecursionError) as error:
            return rejection(error, file)
        else:
            documents[file] = document
    if missing:
        return {"status": "NEEDS_REVIEW", "reason": "MISSING_ORIGINALS",
                "missing": missing, "index_sha256": index_pin, **SCOPE}
    try:
        return evaluate_readback(documents[REGISTRATION], documents[READBACK]) | {"index_sha256": index_pin}
    except (ValueError, RecursionError) as error:
        return rejection(error, READBACK)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("rehearse", help="prepare three isolated synthetic cases", allow_abbrev=False)
    generate.add_argument("--out", type=Path, action=Once, required=True)
    collect_parser = sub.add_parser("recover", help="collect by original request with query-only readback", allow_abbrev=False)
    check = sub.add_parser("verify", help="recheck a received handoff without opening a database", allow_abbrev=False)
    for command in (collect_parser, check):
        command.add_argument("--folder", type=Path, action=Once, required=True)
        command.add_argument("--summary", choices=("zh-CN", "en-US"), action=Once)
    collect_parser.add_argument("--expect-registration-sha256", action=Once, required=True)
    collect_parser.add_argument("--out", type=Path, action=Once, required=True)
    check.add_argument("--expect-index-sha256", action=Once, required=True)
    args = parser.parse_args(argv)
    if args.command == "rehearse":
        try:
            result = rehearse(args.out)
        except (ValueError, OSError, sqlite3.Error) as error:
            result = rejection(error, None, "REHEARSAL_UNAVAILABLE")
    elif args.command == "recover":
        result = recover(args.folder, args.expect_registration_sha256, args.out)
    else:
        result = verify(args.folder, args.expect_index_sha256)
    status = result["status"]
    if args.command != "rehearse" and args.summary:
        print(stock.MESSAGES[status][int(args.summary == "en-US")], file=sys.stderr)
        print(result["reason"], file=sys.stderr)
    print(json.dumps(result))
    return 0 if status == "REHEARSED" else stock.EXIT[status]


if __name__ == "__main__":
    raise SystemExit(main())
