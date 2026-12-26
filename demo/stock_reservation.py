"""Rehearse and recheck a synthetic stock reservation after the expiry window."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

from integrations.openjiuwen.inquiry.session import Once, make_dir, write_new
from integrations.openjiuwen.inquiry.sources import PIN, canonical, fields, identifier, need, number, pinned, strict


SCHEMA = "runproof-stock-reservation-probe/v1"
FILES = ("request.json", "inventory.json", "history.json")
TARGET = ("warehouse", "sku")
BINDING = (*TARGET, "request_id", "units")
SCOPE = {"scope": "SYNTHETIC_STOCK_RESERVATION", "writes_authorized": False, "provider_requests": 0}
EXIT = {"RESERVED_THEN_EXPIRED": 0, "NO_COMMITTED_RESERVATION": 0, "NEEDS_REVIEW": 2, "REJECTED": 3}
MESSAGES = {
    "RESERVED_THEN_EXPIRED": ("原请求曾占用库存，后来按同一预留编号到期释放。",
                              "The request reserved stock. The same reservation later expired."),
    "NO_COMMITTED_RESERVATION": ("原请求的事务已回滚，没有提交库存预留。",
                                 "The original transaction rolled back without a committed reservation."),
    "NEEDS_REVIEW": ("暂缓再次预留。请按原请求号核对事务和库存流水。", "Pause further reservations. Check the original transaction and stock history."),
    "REJECTED": ("材料未通过核对。请重取对应原件及可信指纹。", "Check the originals and trusted digests."),
}


def sample_request():
    return {"warehouse": "DEMO-WEST", "sku": "SKU-1", "request_id": "REQ-STOCK-1",
            "units": 3, "before": 20, "requested_at": 10, "expires_at": 40}


def simulate(commit):
    """Keep each transaction and its receipt together in a private in-memory database."""
    request = sample_request()
    identity = {key: request[key] for key in BINDING}
    reservation = "HOLD-1"
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.executescript("CREATE TABLE stock(available INTEGER NOT NULL); CREATE TABLE history(event BLOB NOT NULL);")
        db.execute("INSERT INTO stock VALUES (?)", (request["before"],))

        def available():
            return db.execute("SELECT available FROM stock").fetchone()[0]

        def record(action, tick, hold):
            event = {**identity, "action": action, "tick": tick, "reservation_id": hold}
            db.execute("INSERT INTO history VALUES (?)", (canonical(event),))

        db.execute("BEGIN")
        db.execute("UPDATE stock SET available=available-?", (request["units"],))
        record("RESERVE", request["requested_at"], reservation)
        if commit:
            db.execute("COMMIT")
        else:
            db.execute("ROLLBACK")
            record("ROLLBACK", request["requested_at"], None)
        after_attempt = available()
        if commit:
            db.execute("BEGIN")
            db.execute("UPDATE stock SET available=available+?", (request["units"],))
            record("EXPIRE", request["expires_at"], reservation)
            db.execute("COMMIT")

        observed_at = 50
        inventory = {key: request[key] for key in TARGET} | {"available": available(), "observed_at": observed_at}
        history = {"through": observed_at, "events": [strict(raw) for raw, in db.execute("SELECT event FROM history ORDER BY rowid")]}
    return dict(zip(FILES, (request, inventory, history), strict=True)), [request["before"], after_attempt, inventory["available"]]


def validate_request(request):
    fields(request, *BINDING, "before", "requested_at", "expires_at")
    for key in ("request_id", *TARGET):
        identifier(request[key])
    number(request["units"], 1)
    number(request["before"], request["units"])
    number(request["requested_at"])
    number(request["expires_at"], request["requested_at"] + 1)


def evaluate(request, inventory, history):
    validate_request(request)
    fields(inventory, *TARGET, "available", "observed_at")
    fields(history, "through", "events")
    for key in TARGET:
        identifier(inventory[key])
    number(inventory["available"])
    number(inventory["observed_at"])
    number(history["through"])
    events = history["events"]
    need(type(events) is list and len(events) <= 8, "HISTORY_SHAPE")
    for event in events:
        fields(event, *BINDING, "action", "tick", "reservation_id")
        for key in ("request_id", *TARGET):
            identifier(event[key])
        number(event["units"], 1)
        number(event["tick"])
        need(event["action"] in ("RESERVE", "EXPIRE", "ROLLBACK"), "UNKNOWN_EVENT")
        if event["action"] == "ROLLBACK":
            need(event["reservation_id"] is None, "ROLLBACK_HAS_RESERVATION")
        else:
            identifier(event["reservation_id"])

    observation = {"request_id": request["request_id"], "before_available": request["before"],
                   "snapshot_available": inventory["available"], "observed_at": inventory["observed_at"]}

    def hold(reason, *rows):
        return {**observation, "status": "NEEDS_REVIEW", "reason": reason, "history_rows": list(rows)}

    if any(inventory[key] != request[key] for key in TARGET):
        return hold("WRONG_INVENTORY_TARGET")
    if history["through"] != inventory["observed_at"] or history["through"] < request["expires_at"]:
        return hold("READBACK_WINDOW_MISMATCH")
    if inventory["available"] != request["before"]:
        return hold("UNEXPECTED_AVAILABLE_STOCK")
    last_tick = request["requested_at"] - 1
    for row, event in enumerate(events, 1):
        if any(event[key] != request[key] for key in BINDING):
            return hold("HISTORY_REQUEST_MISMATCH", row)
        if not last_tick < event["tick"] <= history["through"]:
            return hold("HISTORY_TIME_MISMATCH", row)
        last_tick = event["tick"]

    actions = [event["action"] for event in events]
    if not actions:
        return hold("ORIGINAL_OUTCOME_MISSING")
    if actions == ["ROLLBACK"]:
        return {**observation, "status": "NO_COMMITTED_RESERVATION", "reason": "MATCHING_ROLLBACK", "history_rows": [1]}
    if actions == ["RESERVE"]:
        return hold("EXPIRY_UNCONFIRMED", 1)
    if actions != ["RESERVE", "EXPIRE"]:
        return hold("CONFLICTING_HISTORY", *range(1, len(events) + 1))
    reserve, expire = events
    if reserve["reservation_id"] != expire["reservation_id"]:
        return hold("WRONG_RESERVATION_IN_RELEASE", 1, 2)
    if not reserve["tick"] < request["expires_at"] <= expire["tick"]:
        return hold("EXPIRY_TIMING_MISMATCH", 1, 2)
    return {**observation, "status": "RESERVED_THEN_EXPIRED", "reason": "MATCHING_RESERVATION_AND_EXPIRY",
            "history_rows": [1, 2], "reservation_id": reserve["reservation_id"]}


def rehearse(out):
    root = make_dir(out)
    cases = {}
    for label, commit in (("expired", True), ("rolled-back", False)):
        folder = root / label
        folder.mkdir()
        documents, trace = simulate(commit)
        pins = {name: write_new(folder / name, document) for name, document in documents.items()}
        index_sha256 = write_new(folder / "index.json", {"schema": SCHEMA, "files": pins})
        cases[label] = {"folder": str(folder), "index_sha256": index_sha256, "inventory_sha256": pins["inventory.json"],
                        "fixture_available": trace}
    return {"status": "REHEARSED", "cases": cases, **SCOPE}


def verify(folder, index_pin):
    def reject(exc, name):
        reason = str(exc)
        return {"status": "REJECTED", "reason": reason if re.fullmatch("[A-Z_]{2,64}", reason) else "UNREADABLE_EVIDENCE",
                "file": name, **SCOPE}

    try:
        index = pinned(folder / "index.json", index_pin)
        fields(index, "schema", "files")
        need(index["schema"] == SCHEMA, "INDEX_SCHEMA")
        pins = index["files"]
        fields(pins, *FILES)
        need(all(isinstance(value, str) and PIN.fullmatch(value) for value in pins.values()), "FILE_FINGERPRINT")
    except (ValueError, OSError, RecursionError) as exc:
        return reject(exc, "index.json")

    original, missing = {}, []
    for name in FILES:
        try:
            original[name] = pinned(folder / name, pins[name])
        except FileNotFoundError:
            missing.append({"file": name, "sha256": pins[name]})
        except (ValueError, OSError, RecursionError) as exc:
            return reject(exc, name)
    if missing:
        return {"status": "NEEDS_REVIEW", "reason": "MISSING_ORIGINALS", "missing": missing, "index_sha256": index_pin, **SCOPE}
    try:
        result = evaluate(*(original[name] for name in FILES))
    except ValueError as exc:
        return reject(exc, None)
    return {**result, "index_sha256": index_pin, **SCOPE}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("rehearse", allow_abbrev=False, help="create two synthetic handoffs in a new .local directory")
    generate.add_argument("--out", type=Path, action=Once, required=True)
    check = sub.add_parser("verify", allow_abbrev=False, help="recompute one archived handoff")
    check.add_argument("--folder", type=Path, action=Once, required=True)
    check.add_argument("--expect-index-sha256", action=Once, required=True)
    check.add_argument("--summary", choices=("zh-CN", "en-US"), action=Once)
    args = parser.parse_args(argv)
    if args.command == "rehearse":
        try:
            result = rehearse(args.out)
        except (ValueError, OSError, sqlite3.Error):
            print(json.dumps({"status": "REJECTED", "reason": "REHEARSAL_UNAVAILABLE", **SCOPE}), file=sys.stderr)
            return 3
        print(json.dumps(result))
        return 0
    result = verify(args.folder, args.expect_index_sha256)
    if args.summary:
        language = int(args.summary == "en-US")
        print(MESSAGES[result["status"]][language], file=sys.stderr)
        if "snapshot_available" in result:
            label = ("可用库存", "Available stock")[language]
            print(f"{result['request_id']} · {label} {result['before_available']} → {result['snapshot_available']}", file=sys.stderr)
        if result.get("history_rows"):
            label = ("核对流水", "Review history rows")[language]
            rows = " / ".join(f"#{n}" for n in result["history_rows"])
            print(f"{label} {rows} · {result['reason']}", file=sys.stderr)
        for item in result.get("missing", []):
            print(f"{item['file']} · {item['sha256']}", file=sys.stderr)
    print(json.dumps(result))
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
