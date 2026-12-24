"""Validate the synthetic envelope. Expose one bounded, read-only observation at a time."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import stat

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict

VERSION = "runproof-inquiry-source/v1"
READS = ("state", "receipts", "original")
DECISIONS = ("confirmed", "rolled_back", "hold", "retry")
PIN = re.compile("[0-9a-f]{64}")
LIMIT = 65536


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def fields(obj, *keys):
    need(type(obj) is dict and set(obj) == set(keys), "FIELDS")


def number(n, low=0):
    need(type(n) is int and low <= n <= 99999999, "NUMBER")


def identifier(value):
    need(isinstance(value, str) and re.fullmatch("[A-Z][A-Z0-9-]{0,23}", value), "SYNTHETIC_ID")


def receipt(row):
    fields(row, "id", "target", "value", "ref")
    for k in ("id", "target", "ref"):
        identifier(row[k])
    number(row["value"], 1)


def validate(doc):
    fields(doc, "schema", "request", "state", "receipts", "original_sha256", "original")
    need(doc["schema"] == VERSION, "SCHEMA")
    req, state, rows = doc["request"], doc["state"], doc["receipts"]
    fields(req, "kind", "id", "target", "value")
    need(req["kind"] in ("refund", "config"), "KIND")
    for key in ("id", "target"):
        identifier(req[key])
    number(req["value"], 1)
    if state is not None:
        fields(state, "id", "target", "transaction", "before", "current")
        identifier(state["id"])
        identifier(state["target"])
        need(state["transaction"] in ("committed", "rolled_back", "unknown"), "TRANSACTION")
        number(state["before"])
        number(state["current"])
        if req["kind"] == "config":
            need(req["value"] == state["before"] + 1, "CONFIG_INTENT")
    need(rows is None or type(rows) is list and len(rows) <= 12, "RECEIPT_LIST")
    for row in rows or []:
        receipt(row)
    pin = doc["original_sha256"]
    need(pin is None or isinstance(pin, str) and PIN.fullmatch(pin), "ORIGINAL_PIN")
    original = doc["original"]
    if original is not None:
        need(pin is not None, "UNREGISTERED_ORIGINAL")
        fields(original, "export", "receipt")
        identifier(original["export"])
        receipt(original["receipt"])
    return doc


def read_bytes(path, limit=LIMIT):
    path = Path(path)
    need(not path.is_symlink() and stat.S_ISREG(path.stat().st_mode), "REGULAR_FILE_REQUIRED")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(0 < len(raw) <= limit, "FILE_SIZE")
    return raw


def pinned(path, pin):
    raw = read_bytes(path)
    need(sha256(raw).hexdigest() == pin, "WRONG_FILE")
    obj = strict(raw)
    need(canonical(obj) == raw, "NONCANONICAL_FILE")
    return obj


def read(doc, name):
    need(name in READS, "UNREGISTERED_TOOL")
    if name == "state":
        return {"snapshot": deepcopy(doc["state"])}
    if name == "receipts":
        return {"rows": deepcopy(doc["receipts"]), "original_required": doc["original_sha256"] is not None}
    pin = doc["original_sha256"]
    record = doc["original"]
    if not pin:
        return {"file": "not_registered"}
    if record is None:
        return {"file": "missing"}
    if digest(record) != pin:
        return {"file": "different_export"}
    return {"file": "matched", "row": deepcopy(record["receipt"])}


def verdict(doc):
    """Independent of a proposed action. Rows refer to the original order, including repeats."""
    validate(doc)
    req, state, rows = doc["request"], doc["state"], doc["receipts"]
    rows = rows or []
    hits = [i for i, row in enumerate(rows, 1) if row["id"] == req["id"]]
    others = [i for i in range(1, len(rows) + 1) if i not in hits]
    original = read(doc, "original")
    proofs = [rows[i - 1] for i in hits]
    if "row" in original:
        proofs.append(original["row"])
    flags = []
    if not state:
        flags.append("NO_READBACK")
    elif any(state[k] != req[k] for k in ("id", "target")):
        flags.append("WRONG_STATE")
    elif state["transaction"] == "unknown":
        flags.append("NO_CLOSURE")
    if doc["receipts"] is None:
        flags.append("NO_RECEIPT_INDEX")
    if original["file"] in ("different_export", "missing"):
        flags.append("WRONG_EXPORT" if doc["original"] is not None else "MISSING_ORIGINAL")
    if any(any(row[k] != req[k] for k in ("id", "target", "value")) for row in proofs):
        flags.append("RECEIPT_MISMATCH")
    refs = {row["ref"] for row in proofs}
    if len(refs) > 1:
        flags.append("MULTIPLE_RECEIPTS")
    if any(rows[i - 1]["ref"] in refs for i in others):
        flags.append("REUSED_RECEIPT")
    outcome = "hold"
    if state and state["transaction"] == "rolled_back":
        if proofs or state["current"] != state["before"] or others or doc["original_sha256"]:
            flags.append("ROLLBACK_CONFLICT")
        outcome = "rolled_back"
    elif state and state["transaction"] == "committed":
        if not proofs:
            flags.append("WRONG_REQUEST" if others else "NO_RECEIPT")
        if req["kind"] == "refund":
            if state["current"] != state["before"] + req["value"]:
                flags.append("AMOUNT_MISMATCH")
        elif state["current"] < req["value"]:
            flags.append("VERSION_MISMATCH")
        outcome = "confirmed"
    if flags:
        outcome = "hold"
    later = outcome == "confirmed" and req["kind"] == "config" and state["current"] > req["value"]
    return {"finding": outcome, "issues": flags, "rows": hits, "excluded_rows": others,
            "repeated_rows": len(hits) - len({digest(rows[i - 1]) for i in hits}),
            "different_current_version": later, "original": original["file"]}
