"""Portable handoffs. Verify with the source bytes and an independently retained ticket digest."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from integrations.config_center.save_handoff import SAVE_CONFLICTS

from .bridge import scripted
from .policy import ADAPTIVE, DEEPSEEK, FIXTURE, INDEXED, RULE, Inquiry, rule
from .sources import PIN, canonical, digest, fields, need, read, read_bytes, strict, validate
from .wire import check_meter

FORMAT = "runproof-handoff/v1"
MAX_EDITS = 6
MAX_BYTES = 256 * 1024
NEXT = {
    "NO_READBACK": "recheck_state", "NO_CLOSURE": "request_transaction_record",
    "NO_RECEIPT_INDEX": "recheck_receipts", "WRONG_REQUEST": "request_own_receipt",
    "NO_RECEIPT": "request_own_receipt", "MISSING_ORIGINAL": "recover_pinned_original",
    "WRONG_EXPORT": "recover_pinned_original", "WRONG_STATE": "recheck_target",
    "RECEIPT_MISMATCH": "compare_request_fields", "REUSED_RECEIPT": "review_shared_reference",
    "MULTIPLE_RECEIPTS": "reconcile_distinct_references", "AMOUNT_MISMATCH": "reconcile_amount",
    "VERSION_MISMATCH": "reconcile_version", "ROLLBACK_CONFLICT": "reconcile_transaction",
}


def handoff(report):
    assessment = report["assessment"]
    finding = assessment["authority"]
    kind = report["request"]["kind"]
    if assessment["review"]:
        problems = finding["issues"]
        tasks = list(dict.fromkeys(NEXT[reason] for reason in problems))
        if "recover_pinned_original" in tasks and "request_own_receipt" in tasks:
            tasks.remove("request_own_receipt")
        if "recheck_receipts" in tasks and "request_own_receipt" in tasks:
            tasks.remove("request_own_receipt")
        return {"status": "manual_review", "next": tasks or ["review_proposal"]}
    if assessment["decision"] == "rolled_back":
        return {"status": "no_effect", "next": ["close_inquiry_only"]}
    if kind == "refund":
        return {"status": "ledger_confirmed", "next": ["record_booking_not_arrival"]}
    return {"status": "superseded" if finding["different_current_version"] else "save_confirmed",
            "next": ["report_historical_and_current"]}


def replay(source, report, response_ids):
    """Reconstruct each request, disclosure, decision and disposition without any SDK or network."""
    trial = Inquiry(source)
    need(type(report) is dict and type(report.get("steps")) is list
         and 1 <= len(report["steps"]) <= 4, "TRACE")
    engine = report.get("engine")
    if engine in (RULE, ADAPTIVE):
        need(canonical(rule(source, engine)) == canonical(report), "RULE_REPLAY")
        return
    need(engine in (FIXTURE, DEEPSEEK, INDEXED), "ENGINE")
    for step in report["steps"]:
        fields(step, "action", "input_sha256", "model", "result")
        view = trial.view()
        if engine in (DEEPSEEK, INDEXED):
            meter = step["model"]
            check_meter(meter, view, indexed=engine == INDEXED)
            identity = meter["response_id_sha256"]
            need(identity not in response_ids, "REPEATED_MODEL_RECEIPT")
            response_ids.add(identity)
        else:
            need(step["model"] is None and scripted(view)[0] == step["action"], "FIXTURE_REPLAY")
        trial.take(step["action"], meter=step["model"])
        need(canonical(trial.steps[-1]) == canonical(step), "READBACK_MISMATCH")
    need(canonical(trial.report(engine)) == canonical(report), "DECISION_MISMATCH")


def changes(old, new):
    need(new["request"] == old["request"], "DIFFERENT_REQUEST")
    need(new["original_sha256"] == old["original_sha256"], "REPLACED_PIN")
    before, after = old["state"], new["state"]
    if before and before != after:
        need(after and all(before[k] == after[k] for k in ("id", "target", "before")), "REPLACED_STATE")
        later = (new["request"]["kind"] == "config" and before["transaction"] == after["transaction"]
                 == "committed" and after["current"] > before["current"])
        need(before["transaction"] == "unknown" or later, "REPLACED_TRANSACTION")
    if old["receipts"] is not None:
        need(new["receipts"] is not None and Counter(map(digest, old["receipts"])) <=
             Counter(map(digest, new["receipts"])), "REMOVED_ROWS")
    if old["original"] and old["original"] != new["original"]:
        need(read(new, "original")["file"] == "matched", "REPLACED_ORIGINAL")
    delta = [key for key in ("state", "receipts", "original") if old[key] != new[key]]
    need(delta, "NO_NEW_EVIDENCE")
    return delta


def validate_origin(source, origin):
    if origin is None:
        return
    kind = source["request"]["kind"]
    if kind == "refund":
        fields(origin, "kind", "manifest_sha256", "events_sha256", "source_sha256", "turn")
        need(type(origin["turn"]) is int and 1 <= origin["turn"] <= 36, "TURN_RANGE")
        pins = [origin["manifest_sha256"], origin["events_sha256"]]
    else:
        fields(origin, "kind", "intent_sha256", "snapshot_sha256", "source_sha256", "reason")
        pins = [origin["intent_sha256"]]
        if origin["snapshot_sha256"] is not None:
            pins.append(origin["snapshot_sha256"])
        state = source["state"]
        if state:
            expected = ("ORIGINAL_RECEIPT_AND_HISTORY_MATCH" if state["transaction"] == "committed"
                        else "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE")
            need(len(pins) == 2 and origin["reason"] == expected, "SAVE_REASON")
        else:
            need(origin["reason"] in SAVE_CONFLICTS or origin["reason"] in {
                "READBACK_UNAVAILABLE", "TARGET_MISMATCH", "ORIGINAL_REQUEST_MISMATCH", "ORIGINAL_RECEIPT_MISSING"
            }, "SAVE_REASON")
    need(origin["kind"] == kind and origin["source_sha256"] == digest(source)
         and all(isinstance(p, str) and PIN.fullmatch(p) for p in pins), "ORIGIN_BINDING")


def entry(source, report, previous=None, origin=None):
    validate_origin(source, origin)
    if previous:
        prior = previous["origin"]
        need((origin is None) == (prior is None), "ORIGIN_CHANGED")
        if prior:
            need(origin["kind"] == "config" and origin["intent_sha256"] == prior["intent_sha256"],
                 "IMPORT_CHANGED")
            # The projected state is absent for both a missing snapshot and a disputed one.
            # Only the former can be resolved by simply supplying another successful readback.
            need(prior["reason"] not in SAVE_CONFLICTS, "PRIOR_SAVE_CONFLICT")
    return {"source": source, "report": report, "origin": origin, "handoff": handoff(report),
            "prior_sha256": digest(previous) if previous else None,
            "changed": changes(previous["source"], source) if previous else []}


def verify(packet):
    fields(packet, "format", "entries")
    entries = packet["entries"]
    need(packet["format"] == FORMAT and type(entries) is list and 1 <= len(entries) <= MAX_EDITS, "TICKET")
    need(len(canonical(packet)) <= MAX_BYTES, "TICKET_SIZE")
    prior, responses = None, set()
    for item in entries:
        fields(item, "source", "report", "origin", "prior_sha256", "changed", "handoff")
        source, report = validate(item["source"]), item["report"]
        replay(source, report, responses)
        need(canonical(item) == canonical(entry(source, report, prior, item["origin"])), "HANDOFF_CHANGED")
        prior = item
    return packet


def issue(source, report=None, previous=None, origin=None):
    source = validate(deepcopy(source))
    old = deepcopy(verify(previous)["entries"]) if previous is not None else []
    result = rule(source, ADAPTIVE) if report is None else deepcopy(report)
    replay(source, result, set())
    item = entry(source, result, old[-1] if old else None, origin)
    return verify({"format": FORMAT, "entries": [*old, item]})


def load(path, expected):
    raw = read_bytes(path, MAX_BYTES)
    need(sha256(raw).hexdigest() == expected, "WRONG_TICKET")
    packet = strict(raw)
    need(canonical(packet) == raw, "TICKET_BYTES")
    return verify(packet)


def supplement(previous, original):
    source = deepcopy(verify(previous)["entries"][-1]["source"])
    need(digest(original) == source["original_sha256"], "NOT_THE_ORIGINAL")
    source["original"] = original
    return issue(source, previous=previous)


def summary(packet):
    last = verify(packet)["entries"][-1]
    report = last["report"]
    return {"integrity": "RECOMPUTED", "ticket_sha256": digest(packet), "revisions": len(packet["entries"]),
            "request": report["request"], "engine": report["engine"], "proposal": report["proposal"],
            "assessment": report["assessment"], "handoff": last["handoff"], "changed": last["changed"],
            "origin": last["origin"], "scope": "SUPPLIED_SOURCES_ONLY", "issuer_verified": False, "new_model_execution": False}
