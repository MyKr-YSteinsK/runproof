"""One read-only correction per challenged change. Rebuild every observation on the host."""
import re
from uuid import uuid4

from . import change_agent, changes
from .sources import canonical, digest, fields, need

TRACE = "runproof.change-feedback.v1"
PRIVATE = "runproof.change-session.v1"
PACKET = "runproof.change-prompts.v1"
REPLY = "runproof.change-replies.v1"
READS = ("receipt", "history", "current")
PROPOSALS = ("confirm", "active", "hold", "retry")


def _source(reason):
    if reason in ("MISSING_RECEIPT", "RECEIPT_MISMATCH"):
        return "receipt"
    if reason in ("MISSING_HISTORY", "AMBIGUOUS_HISTORY", "HISTORY_MISMATCH", "VALUE_MISMATCH"):
        return "history"
    return "current"


def missing_reads(review, seen):
    """Identify the missing sources for the independent finding, regardless of the proposed action."""
    if review["committed"]:
        required = READS
    elif review["reason"] == "CONFLICT":
        required = ("history", "current")
    else:
        required = (_source(review["reason"]),)
    return [name for name in required if name not in seen]


def _choose(view):
    """Inspect the challenged source first. Fall back to receipt-first for positive proof."""
    request, seen, hint = view["request"], view["observations"], view["challenge"]
    if hint in READS and hint not in seen:
        return hint
    if hint == "history":
        history = seen[hint]
        row = history and history["row"]
        if not row or any(row[k] != request[k] for k in changes.KEYS) or row["values"] != request["expected"]:
            return "hold"
    if hint == "current":
        now = seen[hint]
        if (not now or now["target"] != request["target"] or now["version"] < request["version"]
                or None in now["values"]):
            return "hold"
        if now["version"] == request["version"] and now["values"] != request["expected"]:
            return "history" if "history" not in seen else "hold"
    return change_agent.choose(request, seen, current_only=False)


def _row(case, index, original, actions, *, rules):
    need(type(actions) is list and len(actions) <= 4, "ACTION_LIMIT")
    proposal = case["proposal"]
    row = {"id": case["id"], "original": proposal, "challenge": None, "steps": [], "proposal": None,
           "outcome": "kept", "review": original, "grounded": True}
    if original["assessment"] == "supported":
        need(not actions, "ALREADY_SUPPORTED")
        return row, None
    hint = proposal if proposal in ("retry", "hold") else _source(original["reason"])
    row["challenge"] = hint
    request, read = change_agent.observations(case, index)
    seen = {}
    for turn in range(4):
        view = {"request": request, "original": proposal, "challenge": hint, "observations": seen}
        if not rules and turn == len(actions):
            return None, view
        action = _choose(view) if rules else actions[turn]
        need(type(action) is str and action in READS + PROPOSALS and action not in seen, "INVALID_ACTION")
        key = digest(view)
        if action in READS:
            seen[action] = read(action)
            row["steps"].append({"action": action, "input_sha256": key, "result": seen[action]})
            continue
        need(rules or turn + 1 == len(actions), "AFTER_PROPOSAL")
        row["steps"].append({"action": action, "input_sha256": key,
                             "result": {"recorded": action, "writes_authorized": False}})
        review = changes.evaluate(case | {"proposal": action})
        ok = review["assessment"] == "supported" and not missing_reads(review, seen)
        outcome = "unresolved" if not ok else "held" if action == "hold" else "confirmed"
        return row | {"proposal": action, "review": review, "grounded": ok, "outcome": outcome}, None
    raise ValueError("ACTION_LIMIT")


def _rebuild(report, actions, *, rules=False):
    rows, pending = [], []
    need(type(actions) is list and len(actions) == len(report["rows"]), "CASE_COUNT")
    for index, (case, original, route) in enumerate(zip(report["input"]["cases"], report["rows"], actions), 1):
        row, view = _row(case, index, original, route, rules=rules)
        if view is not None:
            pending.append((index - 1, view))
        else:
            rows.append(row)
    if pending:
        return None, pending
    counts = {name: sum(r["outcome"] == name for r in rows) for name in ("confirmed", "held", "unresolved")}
    counts["supported_before"] = len(rows) - sum(counts.values())
    counts["reads"] = sum(step["action"] in READS for row in rows for step in row["steps"])
    trace = {"schema": TRACE, "engine": "rules" if rules else "external", "rows": rows,
             "input_sha256": report["input_sha256"], "summary": counts,
             "writes_authorized": False, "new_provider_requests": 0}
    need(len(canonical(trace)) <= changes.LIMIT, "REPORT_SIZE")
    return trace, []


def _report(body):
    need(type(body) is dict and body.get("schema") == changes.INPUT, "INPUT_REQUIRED")
    return changes.command(body)


def command(body):
    """Web and CLI verification. Never trust recorded results or pass commands to a process."""
    need(type(body) is dict and set(body) in ({"feedback"}, {"feedback", "trace"}), "FIELDS")
    report = _report(body["feedback"])
    actions = [[] for _ in report["rows"]]
    trace = body.get("trace")
    rules = True
    if "trace" in body:
        need(type(trace) is dict and trace.get("input_sha256") == report["input_sha256"], "SOURCE_MISMATCH")
        rules = trace.get("engine") == "rules"
        if not rules:
            rows = trace.get("rows")
            need(type(rows) is list and len(rows) == len(actions), "CASE_COUNT")
            for route, row in zip(actions, rows):
                need(type(row) is dict and type(row.get("steps")) is list and len(row["steps"]) <= 4, "STEPS")
                for step in row["steps"]:
                    fields(step, "action", "input_sha256", "result")
                    route.append(step["action"])
    result, pending = _rebuild(report, actions, rules=rules)
    need(not pending and (trace is None or canonical(result) == canonical(trace)), "TRACE_MISMATCH")
    return result


def exchange(data, state=None, reply=None):
    """Share only prompts. Recreate an entire batch from its pinned input and private choices each turn."""
    report = _report(data)
    if state is None:
        need(reply is None, "UNEXPECTED_REPLY")
        state = {"schema": PRIVATE, "input_sha256": report["input_sha256"],
                 "nonce": uuid4().hex, "actions": [[] for _ in report["rows"]]}
    else:
        need(reply is not None, "MISSING_REPLY")
    fields(state, "schema", "input_sha256", "nonce", "actions")
    need(state["schema"] == PRIVATE and state["input_sha256"] == report["input_sha256"]
         and type(state["nonce"]) is str and re.fullmatch("[a-f0-9]{32}", state["nonce"]), "SESSION")
    actions = state["actions"]
    trace, pending = _rebuild(report, actions)
    if reply is not None:
        need(pending, "SESSION_COMPLETE")
        packet = _packet(state, pending)
        fields(reply, "schema", "packet_sha256", "replies")
        answers = reply["replies"]
        need(reply["schema"] == REPLY and reply["packet_sha256"] == digest(packet)
             and type(answers) is list and len(answers) == len(pending), "STALE_PACKET")
        actions = [route.copy() for route in actions]
        for (index, view), answer in zip(pending, answers):
            fields(answer, "input_sha256", "action")
            need(answer["input_sha256"] == digest(view), "WRONG_PROMPT")
            actions[index].append(answer["action"])
        state = state | {"actions": actions}
        trace, pending = _rebuild(report, actions)
    if pending:
        return {"private.json": state, "prompts.json": _packet(state, pending)}
    return {"feedback.json": trace}


def _packet(state, pending):
    turn = len(state["actions"][pending[0][0]])
    need(all(len(route) <= turn for route in state["actions"])
         and all(len(state["actions"][i]) == turn for i, _ in pending), "TURN")
    return {"schema": PACKET, "session": state["nonce"], "prompts": [view for _, view in pending]}
