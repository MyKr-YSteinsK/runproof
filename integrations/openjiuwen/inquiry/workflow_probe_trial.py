"""Replay a closed set of masked, two-read decisions. No live client in this module."""
from pathlib import Path

from . import wire
from .sources import canonical, digest, fields, need, strict

RECORDING = "06ae0411bf9b0928979c04e9bc39fc38c017e65a4c2b5f3c0e8cf15a74a52129"
PROMPT = (
    "Investigate current snapshots of one synthetic workflow. Call select once per turn. No prose. "
    "Find a contradictory pair in at most two reads. Choose which step numbers to read using the "
    "requests: only steps with a shared target and field can be compared. Requests describe intent, "
    "not observations. Read each step at most once. Labels compare by equality only. Report conflict "
    "only for two observed current snapshots with identical target and version and different non-null "
    "values of a shared field. Otherwise handoff after useful reads. Never confirm, retry or write."
)


def payload(intents, seen, limit):
    need(len(intents) == 5 and limit == 2 and len(seen) <= limit, "TRIAL_SCOPE")
    options = [] if len(seen) == limit else [str(i+1) for i in range(len(intents)) if i not in seen]
    options.extend(["conflict", "handoff"])
    view = dict(requests={str(i+1): item for i, item in enumerate(intents)},
                current={str(i+1): item for i, item in seen.items()}, remaining=limit-len(seen))
    function = {"name": "select", "parameters": {"type": "object", "required": ["action"],
                "properties": {"action": {"type": "string", "enum": options}}, "additionalProperties": False}}
    body = {"model": wire.MODEL, "thinking": {"type": "disabled"}, "stream": False,
            "max_tokens": wire.OUTPUT, "temperature": 0, "tools": [{"type": "function", "function": function}],
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": canonical(view).decode()}]}
    need(len(canonical(body)) + 1024 <= wire.INPUT, "PROMPT_TOO_LARGE")
    return body


def run(select):
    from .workflow_probe import EXAMPLES, example, investigate

    replies, identities, results = {}, set(), {}

    def choose(intents, seen, limit):
        body = payload(intents, seen, limit)
        key = digest(body)
        # Identical views get the very same reply, including the hidden-field controls.
        if key not in replies:
            turn = select(body)
            fields(turn, "action", "meter")
            meter = turn["meter"]
            wire.check_usage(meter, key)
            need(meter["response_id_sha256"] not in identities, "DUPLICATE_RESPONSE")
            identities.add(meter["response_id_sha256"])
            replies[key] = turn
        action = replies[key]["action"]
        allowed = body["tools"][0]["function"]["parameters"]["properties"]["action"]["enum"]
        need(action == "invalid" or action in allowed, "NOT_AVAILABLE")
        return int(action) - 1 if action.isdigit() else action

    for name in EXAMPLES:
        source = example(name)
        trace = investigate(source, 2, select=choose)
        results[digest(source)] = dict(name=wire.MODEL, calls=1 + len(trace["reads"]), trace=trace)
    return replies, results


def replay(replies):
    need(type(replies) is dict, "RECORDING")
    used, results = run(lambda body: replies[digest(body)])
    need(used == replies, "UNUSED_TURNS")
    return results


def recorded(data, limit):
    from .workflow_probe import EXAMPLES, example

    if limit != 2 or len(data["steps"]) != 5:
        return None
    pin = digest(data)
    if not any(pin == digest(example(name)) for name in EXAMPLES):
        return None
    try:
        records = strict(Path(__file__).with_name("workflow_probe_recording.json").read_bytes())
    except OSError:
        raise ValueError("TRIAL_UNAVAILABLE") from None
    need(digest(records) == RECORDING, "RECORDING_CHANGED")
    return replay(records)[pin]
