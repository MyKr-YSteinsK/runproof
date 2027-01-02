"""A single additional observation on an immutable, rechecked ConfigCenter inquiry.

This is offline. Replay reconstructs the existing prefix from pinned inputs. A new
read means one *additional* observation exposed to the host policy, not an RPC.
"""
from . import inquiry_facts as facts
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = "runproof.config-recovery.v1"


def _possible(request, seen):
    """Could any completion support a positive finding? Do not consult the full snapshot."""
    desired = request["desired"]
    commit = rollback = True
    if "current" in seen:
        state = seen["current"]
        if state is None:
            return False
        commit = state == desired or state["version"] > desired["version"]
        rollback = state == request["before"]
    if "receipt" in seen:
        row = seen["receipt"]
        if not row or not row["bound"]:
            return False
        receipt = row["receipt"]
        rollback = rollback and row["rollback"] and receipt is None
        commit = (commit and not row["rollback"] and receipt is not None
                  and receipt["status"] == "MATCHING_RECEIPT" and receipt["result"] == desired)
    if "history" in seen:
        history = seen["history"]
        if history is None:
            return False
        rollback = rollback and history["original"] is None
        commit = (commit and history["original"] == desired and history["count"] > 0
                  and history["revision"] > 0)
    return commit or rollback


def _plan(request, seen, proposal, budget):
    if proposal != "hold":
        return None, "NOT_HELD"
    gaps = [key for key in facts.READS if key not in seen]
    if not gaps:
        return None, "COMPLETE"
    if budget == 0:
        return None, "NO_BUDGET"
    if len(gaps) != 1:
        return None, "TOO_MANY_GAPS"
    if not _possible(request, seen):
        return None, "OBSERVED_CONFLICT"
    return gaps[0], "ONE_GAP"


def _finding(name, result, decision, rollback):
    if result is None:
        return "UNAVAILABLE"
    if name == "history":
        if result["original"] is None:
            return "HISTORY_ABSENT" if rollback else "HISTORY_MISSING"
        return "HISTORY_MATCH" if decision == "confirmed" else "HISTORY_CONFLICT"
    return name.upper() + ("_CONFLICT" if decision == "hold" else "_MATCH")


def recover(intent, snapshot, report, *, report_sha256, extra_reads=0, unavailable=()):
    """Preserve the Agent's proposal and record a distinct, deterministic host continuation.

    The caller supplies a separately held digest, a 0/1 read allowance and any
    unavailable sources. An unavailable history is never a negative history lookup.
    """
    need(type(extra_reads) is int and extra_reads in (0, 1), "READ_BUDGET")
    need(type(unavailable) in (list, tuple) and all(k in facts.READS for k in unavailable), "UNAVAILABLE_SOURCES")
    need(digest(report) == report_sha256, "REPORT_MISMATCH")
    original = facts.recheck(intent, snapshot, report)
    prefix = original["steps"][:-1]
    seen = {step["action"]: step["result"] for step in prefix}
    action, reason = _plan(original["request"], seen, original["proposal"], extra_reads)
    result = dict(schema=SCHEMA, original=original, report_sha256=report_sha256,
                  extra_reads=extra_reads, unavailable=list(unavailable), continuation=None,
                  read=action, reason=reason, finding=None, decision=original["decision"],
                  writes_authorized=False)
    if action is None:
        return result
    if action in unavailable:
        return result | {"finding": "UNAVAILABLE"}

    def resume(view):
        count = len(view["observations"])
        if count < len(prefix):
            return prefix[count]["action"]
        if count == len(prefix):
            return action
        return facts.choose(view)

    completed = facts._run(intent, snapshot, resume, original["request"]["id"])
    need(completed["source_sha256"] == original["source_sha256"]
         and completed["steps"][:-2] == prefix and completed["steps"][-2]["action"] == action,
         "PREFIX_CHANGED")
    finding = _finding(action, completed["steps"][-2]["result"], completed["decision"],
                       seen.get("receipt", {}).get("rollback"))
    return result | {"continuation": completed, "decision": completed["decision"], "finding": finding}


def verify(intent, snapshot, bundle, *, report_sha256, extra_reads=0, unavailable=()):
    """Recompute from the original report and its independent pin. Never call a provider."""
    need(type(bundle) is dict and {"original", "extra_reads", "unavailable"} <= bundle.keys(), "RECOVERY_FORMAT")
    checked = recover(intent, snapshot, bundle["original"], report_sha256=report_sha256,
                      extra_reads=extra_reads, unavailable=unavailable)
    need(canonical(checked) == canonical(bundle), "RECOVERY_MISMATCH")
    return checked
