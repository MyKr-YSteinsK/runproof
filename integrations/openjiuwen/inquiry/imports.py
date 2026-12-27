"""Offline projections of two already-supported, independently pinned evidence formats."""
from hashlib import sha256
from pathlib import Path

from demo import verify_refunds
from integrations.config_center import save_evidence
from runtime.runproof_runtime.effectwitness.product_local_contracts import frozen
from .sources import VERSION, digest, need, read_bytes, strict, validate, verdict


def alias(prefix, value):
    return prefix + "-" + digest(value)[:20].upper()


def refund(folder, manifest_pin, turn):
    return project_refund(folder, verify_refunds.review(folder, manifest_pin), turn)


def refund_session(folder, manifest_pin):
    """Verify the sealed session once. Each subsequent event read must still match its verified bytes."""
    result = verify_refunds.review(folder, manifest_pin)
    return [project_refund(folder, result, n) for n in range(1, len(result["cases"]) + 1)]


def project_refund(folder, result, turn):
    """Project decision-time facts from a verified review, checking event bytes again."""
    need(type(turn) is int and 1 <= turn <= len(result["cases"]), "TURN_RANGE")
    events = read_bytes(Path(folder) / "turns" / f"{turn:02}" / "events.jsonl")
    return project_events(result, turn, events)


def project_events(result, turn, events):
    """Project an event file from an already verified session or timeout comparison."""
    manifest_pin = result["manifest_sha256"]
    need(type(turn) is int and 1 <= turn <= len(result["cases"]), "TURN_RANGE")
    row = result["cases"][turn - 1]
    need(sha256(events).hexdigest() == row["events_sha256"], "TURN_CHANGED")
    facts = {e["kind"]: e["data"] for e in map(strict, events.splitlines())
             if e["kind"] in ("REFUND_INTENT", "EXECUTOR_CLOSED", "DECISION_READBACK")}
    intent = frozen(row["session_id"])[0]["effect"]
    target = alias("O", intent["order_id"])
    key = alias("R", intent["operation_id"])
    request = {"id": key, "target": target, "kind": "refund", "value": intent["amount_minor"]}
    snapshot = facts["DECISION_READBACK"]["snapshot"]
    state = rows = None
    if snapshot is not None:
        state = {"id": key, "target": alias("O", snapshot["order"]["order_id"]),
                 "transaction": facts["EXECUTOR_CLOSED"]["transaction"].lower(),
                 "before": facts["REFUND_INTENT"]["before"]["order"]["refunded_minor"],
                 "current": snapshot["order"]["refunded_minor"]}
        rows = [{"id": alias("R", r["operation_id"]), "target": alias("O", r["order_id"]),
                 "ref": alias("T", r["receipt_id"]), "value": r["amount_minor"]} for r in snapshot["receipts"]]
    doc = validate({"schema": VERSION, "request": request, "state": state, "receipts": rows,
                    "original": None, "original_sha256": None})
    expected = {"REFUND_VERIFIED": "confirmed", "ROLLED_BACK_NO_EFFECT": "rolled_back", "UNRESOLVED": "hold"}
    need(verdict(doc)["finding"] == expected[row["finding_at_decision"]], "REFUND_PROJECTION")
    return doc, {"kind": "refund", "manifest_sha256": manifest_pin, "turn": turn,
                 "events_sha256": row["events_sha256"], "source_sha256": digest(doc)}


def config(intent_path, intent_pin, snapshot_path=None, snapshot_pin=None):
    need((snapshot_path is None) == (snapshot_pin is None), "SNAPSHOT_PAIR")
    intent = save_evidence._pinned(intent_path, intent_pin, read_bytes=read_bytes)
    snapshot = None if snapshot_path is None else save_evidence._pinned(snapshot_path, snapshot_pin,
                                                                        read_bytes=read_bytes)
    return _config_source(intent, intent_pin, snapshot, snapshot_pin)


def _config_source(intent, intent_pin, snapshot, snapshot_pin):
    validation = save_evidence.inspect_save(intent, snapshot)
    status = validation["status"]
    target, key = alias("C", intent["target"]), alias("R", intent["operation"])
    value = intent["desired"]["version"]
    request = {"id": key, "target": target, "kind": "config", "value": value}
    state = rows = None
    if status in ("CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"):
        confirmed = status == "CONFIRMED_COMMITTED"
        state = {"id": key, "target": target, "transaction": "committed" if confirmed else "rolled_back",
                 "before": intent["before"]["version"], "current": validation["currentVersion"]}
        rows = [{"id": key, "target": target, "value": value,
                 "ref": alias("T", [key, snapshot["receipt"]])}] if confirmed else []
    doc = validate({"schema": VERSION, "request": request, "state": state, "receipts": rows,
                    "original": None, "original_sha256": None})
    return doc, {"kind": "config", "intent_sha256": intent_pin, "snapshot_sha256": snapshot_pin,
                 "reason": validation["reason"], "source_sha256": digest(doc)}
