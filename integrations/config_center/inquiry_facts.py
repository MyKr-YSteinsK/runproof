"""Ask for raw ConfigCenter facts one at a time. Only the host adjudicates the proposal."""
from copy import deepcopy
import re
from uuid import uuid4

from integrations.openjiuwen.inquiry.sources import DECISIONS, canonical, digest, need
from . import save_evidence as evidence


READS = ("current", "receipt", "history")


def choose(view):
    """A replaceable, offline policy. Content equality does not establish attribution."""
    request, seen = view["request"], view["observations"]
    if "current" not in seen:
        return "current"
    current = seen["current"]
    if not current:
        return "hold"
    if "receipt" not in seen:
        return "receipt"
    record = seen["receipt"]
    if not record or not record["bound"]:
        return "hold"
    receipt, desired = record["receipt"], request["desired"]
    if record["rollback"]:
        if receipt or current != request["before"]:
            return "hold"
    elif not receipt or receipt["status"] != "MATCHING_RECEIPT" or receipt["result"] != desired:
        return "hold"
    if "history" not in seen:
        return "history"
    history = seen["history"]
    if not history:
        return "hold"
    if record["rollback"]:
        return "rolled_back" if history["original"] is None else "hold"
    if (history["original"] == desired and history["count"] and history["revision"]
            and (current == desired or current["version"] > desired["version"])):
        return "confirmed"
    return "hold"


def _run(intent, snapshot, select, alias):
    intent = evidence._intent(deepcopy(intent))
    if snapshot is not None:
        snapshot = evidence._snapshot(deepcopy(snapshot))
    labels = {}

    def state(row):
        if row is None:
            return None
        # Allocate equality labels only when requested. Even the label must not
        # reveal that a different, still hidden version exists in the snapshot.
        label = labels.setdefault(row["settingsSha256"], chr(65 + len(labels)))
        return {"version": row["version"], "content": label}

    def read(action):
        if snapshot is None:
            return None
        if action == "current":
            return state(snapshot["current"])
        if action == "history":
            return {"original": state(snapshot["originalHistory"]), "count": snapshot["historyCount"],
                    "revision": snapshot["namespaceRevision"]}
        row = snapshot["receipt"]
        return {"bound": all(intent[k] == snapshot[k] for k in ("operation", "target")),
                "receipt": None if not row else {"status": row["status"], "result": state(row["result"])},
                "rollback": "rollback" in snapshot}

    request = {"kind": "config_save", "id": alias, "before": state(intent["before"]),
               "desired": state(intent["desired"])}
    seen, steps = {}, []
    while True:
        view = {"request": request, "observations": seen}
        action = select(deepcopy(view))
        need(type(action) is str and action in (*READS, *DECISIONS), "UNKNOWN_ACTION")
        step = {"input_sha256": digest(view), "action": action}
        if action in DECISIONS:
            steps.append(step | {"result": {"recorded": action, "writes_authorized": False}})
            break
        need(action not in seen, "DUPLICATE_READ")
        seen[action] = read(action)
        steps.append(step | {"result": seen[action]})

    # No precomputed transaction, oracle, file path or source fingerprint enters the selector.
    result = evidence.inspect_save(intent, snapshot)
    result.pop("requestNumber")
    expected = {"CONFIRMED_COMMITTED": "confirmed", "CONFIRMED_ROLLED_BACK": "rolled_back",
                "NEEDS_REVIEW": "hold"}[result["status"]]
    missing = [k for k in READS if k not in seen]
    if action == "retry":
        reason = "RETRY_FORBIDDEN"
    elif action == "hold":
        reason = "AGENT_STOPPED"
    elif missing:
        reason = "INCOMPLETE_INQUIRY"
    elif action != expected:
        reason = "UNSUPPORTED_PROPOSAL"
    else:
        reason = "EVIDENCE_MATCHED"
    return {"request": request, "steps": steps, "source_sha256": digest([intent, snapshot]),
            "proposal": action, "decision": action if reason == "EVIDENCE_MATCHED" else "hold",
            "reason": reason, "verdict": result, "unchecked": missing, "writes_authorized": False}


def run_case(intent, snapshot=None, *, select=choose):
    return _run(intent, snapshot, select, "C-" + uuid4().hex[:20].upper())


def recheck(intent, snapshot, report, *, policy=None):
    """Reconstruct every observed result from pinned originals, without running an agent."""
    need(type(report) is dict and type(report.get("request")) is dict, "INVALID_REPORT")
    alias = report["request"].get("id")
    need(type(alias) is str and re.fullmatch("C-[A-F0-9]{20}", alias), "INVALID_ALIAS")
    steps = report.get("steps")
    need(type(steps) is list and 1 <= len(steps) <= 4 and all(type(s) is dict for s in steps), "INVALID_STEPS")
    actions = iter(step.get("action") for step in steps)

    def replay(view):
        action = next(actions, None)
        if policy:
            need(action == policy(view), "POLICY_MISMATCH")
        return action

    rebuilt = _run(intent, snapshot, replay, alias)
    need(canonical(report) == canonical(rebuilt), "FACT_TRACE_MISMATCH")
    return rebuilt
