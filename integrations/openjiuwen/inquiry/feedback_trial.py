"""Paired, single-change investigations with a masked or visible review hint."""
from . import change_agent, change_feedback as feedback, changes, wire
from .sources import canonical, digest, fields, need, strict

SCHEMA = "runproof.feedback-trial.v1"
ARMS = ("blind", "guided")
FINAL = ("confirm", "hold", "retry")
PROMPT = (
    "Review a synthetic versioned change. A previous agent's original proposal needs checking: active "
    "claims commit and matching current values, confirm claims commit only, hold requests review, retry "
    "suggests another write. Do not trust it. Call select once per turn, no prose. Minimize reads. "
    "If focus names a source, check that source first. A focus is not evidence. "
    "Read a source only once. Stop with hold on a demonstrated blocker: missing source, wrong target, "
    "receipt or history identity (request, target, version) mismatch, history count other than one, "
    "history row values different from expected, older current version, or missing current fields. "
    "At the same version, inconsistent current values require checking history too before hold. "
    "Later values may differ. For confirm require all three reads and no blockers. "
    "Values are typed equality labels. Null means absent. Never retry."
)


def payload(view):
    choices = [k for k in feedback.READS if k not in view["observations"]] + list(FINAL)
    function = {"name": "select", "parameters": {"type": "object", "required": ["action"],
                "properties": {"action": {"type": "string", "enum": choices}}, "additionalProperties": False}}
    body = {"model": wire.MODEL, "thinking": {"type": "disabled"}, "stream": False,
            "max_tokens": wire.OUTPUT, "temperature": 0, "tools": [{"type": "function", "function": function}],
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": canonical(view).decode()}]}
    need(len(canonical(body)) + 1024 <= wire.INPUT, "PROMPT_TOO_LARGE")
    return body


def selected(raw, body):
    data = strict(raw)
    [choice] = data["choices"]
    need(choice["index"] == 0 and choice["finish_reason"] == "tool_calls", "CALL_REQUIRED")
    msg = choice["message"]
    need(msg["role"] == "assistant" and not msg.get("server_tool_calls"), "INVALID_ROLE")
    [call] = msg["tool_calls"]
    fn = call["function"]
    need(call["type"] == "function" and fn["name"] == "select", "SELECT_REQUIRED")
    args = strict(fn["arguments"].encode())
    fields(args, "action")
    need(args["action"] in body["tools"][0]["function"]["parameters"]["properties"]["action"]["enum"],
         "NOT_AVAILABLE")
    return args["action"]


def order(number):
    return ARMS if number % 2 else ARMS[::-1]


def investigate(case, number, arm, select, channel=None):
    """The same view goes to the SDK and selector. No verifier result is part of either request."""
    need(arm in ARMS, "ARM")
    before = changes.evaluate(case)
    _, first = feedback._row(case, number, before, [], rules=False)
    need(first is not None, "NO_CHALLENGE")
    request, read = change_agent.observations(case, number)
    request.update(id="C-" + digest([SCHEMA, number])[:20].upper(), original=case["proposal"],
                   focus=first["challenge"] if arm == "guided" else None)
    if channel is not None:
        channel.send({"op": "config_inquiry", "request": request})
    seen, steps, dispatched = {}, [], []
    for _ in range(4):
        view = {"request": request, "observations": seen}
        if channel is not None:
            need(canonical(channel.get()) == canonical({"op": "choose", "view": view}), "OBSERVATION_MISMATCH")
        body = payload(view)
        turn = select(body)
        fields(turn, "action", "meter")
        action = turn["action"]
        wire.check_usage(turn["meter"], digest(body))
        # A metered reply that failed tool validation has no SDK action or disposition.
        if action == "invalid":
            need(channel is None, "INVALID_DISPATCH")
            steps.append({**turn, "input_sha256": digest(view), "result": {"error": "CALL_REQUIRED"}})
            return dict(proposal=None, outcome="invalid", grounded=False, review=before, steps=steps, missing=[])
        need(action in feedback.READS + FINAL and action not in seen, "INVALID_ACTION")
        sent = "confirmed" if action == "confirm" else action
        dispatched.append(sent)
        if channel is not None:
            channel.send({"action": sent})
            need(channel.get() == {"op": "execute", "action": sent, "id": request["id"]}, "TOOL_MISMATCH")
        result = read(action) if action in feedback.READS else {"recorded": sent, "writes_authorized": False}
        steps.append({**turn, "input_sha256": digest(view), "result": result})
        if channel is not None:
            channel.send({"result": result})
        if action in FINAL:
            break
        seen[action] = result
    if channel is not None:
        need(channel.get() == {"op": "done", "actions": dispatched}, "SDK_TRACE")
    row, _ = feedback._row(case, number, before, [s["action"] for s in steps], rules=False)
    need(row is not None, "MISSING_PROPOSAL")
    route = {key: row[key] for key in ("proposal", "outcome", "grounded", "review")}
    return route | {"steps": steps, "missing": feedback.missing_reads(row["review"], seen)}


def compare(data, entries, channel=None):
    report = changes.command(data)
    need(data["schema"] == changes.INPUT and type(entries) is list
         and len(entries) == len(data["cases"]) * 2, "INCOMPLETE")
    rows, identities = [], set()
    recording = iter(entries)
    for number, case in enumerate(data["cases"], 1):
        before = report["rows"][number - 1]
        _, first = feedback._row(case, number, before, [], rules=False)
        need(first is not None, "NO_CHALLENGE")
        row = {"id": case["id"], "original": case["proposal"], "challenge": first["challenge"]}
        for arm in order(number):
            entry = next(recording)
            fields(entry, "case_sha256", "arm", "turns")
            turns = entry["turns"]
            need(entry["case_sha256"] == digest(case) and entry["arm"] == arm and
                 type(turns) is list and 1 <= len(turns) <= 4, "WRONG_ROUTE")
            remaining = iter(turns)

            def select(body):
                step = next(remaining, None)
                need(type(step) is dict, "MISSING_TURN")
                return step

            # Incomplete sessions cannot be re-dispatched as a completed SDK interaction.
            need(type(turns[-1]) is dict, "INVALID_TURN")
            dispatch = None if turns[-1].get("action") == "invalid" else channel
            route = investigate(case, number, arm, select, dispatch)
            need(len(route["steps"]) == len(turns), "EXTRA_TURN")
            for step in route["steps"]:
                identity = step["meter"]["response_id_sha256"]
                need(identity not in identities, "REUSED_RESPONSE")
                identities.add(identity)
            row[arm] = route
        rows.append(row)

    def counts(group, arm):
        routes = [r[arm] for r in group]
        calls = sum(len(r["steps"]) for r in routes)
        totals = {k: sum(r["outcome"] == k for r in routes) for k in ("confirmed", "held", "unresolved", "invalid")}
        return totals | {"reads": calls - len(routes), "calls": calls,
                         "retries": sum(r["proposal"] == "retry" for r in routes)}

    paired = [r for r in rows if all(r[a]["outcome"] != "invalid" for a in ARMS)]
    return {"schema": SCHEMA, "engine": "openjiuwen/" + wire.MODEL, "input": data,
            "input_sha256": digest(data), "rows": rows, "summary": {arm: counts(rows, arm) for arm in ARMS},
            "paired": {arm: counts(paired, arm) for arm in ARMS},
            "new_provider_requests": 0, "writes_authorized": False}
