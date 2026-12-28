"""Closed DeepSeek tool calls. No files, environment, incident labels or authority verdicts on the wire."""
from hashlib import sha256

from runtime.runproof_runtime.effectwitness import rpf119_protocol as api
from .sources import DECISIONS, PIN, READS, canonical, digest, fields, need, strict

OUTPUT = 192
INPUT = 4096
MODEL = "deepseek-flash"
COST_NANO = 13_000_000  # reserve at least 4096 * 2000 + 512 * 8000
SYSTEM = (
    "Investigate one synthetic timeout. Call exactly one function per turn. No parallel calls or prose. "
    "Use only observations. Never retry. State unavailable, unknown or wrong id/target => propose hold immediately. "
    "Otherwise check BOTH state and receipts before concluding. Read original only if receipts require it, "
    "then require a matched file. Missing index or conflicting proof => hold. "
    "Confirm only committed + exactly one distinct matching receipt ref across rows and required original. "
    "Match request id, target and value. Identical copies count once. Never use another id as proof. "
    "Refund: current must equal before plus value (CNY minor units). Config: current version >= requested value. "
    "Rolled_back requires explicit rollback, unchanged state, empty rows and no required original. "
    "When evidence is sufficient or no further useful checks exist call propose. "
    "Pass the exact request id. Never read a source twice."
)


def tool(name):
    props = {"id": {"type": "string"}}
    if name == "propose":
        props["decision"] = {"type": "string", "enum": list(DECISIONS)}
    return {"type": "function", "function": {
        "name": name, "parameters": {"type": "object", "properties": props,
                                     "required": list(props), "additionalProperties": False}}}


def call_for(action, identity):
    need(action in (*READS, *DECISIONS), "UNKNOWN_ACTION")
    if action in READS:
        return action, {"id": identity}
    return "propose", {"id": identity, "decision": action}


INDEXED_SYSTEM = (
    "Investigate one timeout. Call exactly one function per turn. No prose. Never retry. "
    "Use state first. For missing state, unknown transaction or state_for_request=false, propose hold. "
    "Otherwise inspect receipts. Missing index => hold. When original_required, read original and require matched. "
    "Then choose one disposition. "
    "1. rolled_back: explicit rolled_back transaction, unchanged current, empty receipts, no required file. "
    "2. confirmed: committed, state_for_request true, current consistent, exactly ONE distinct exact_ref, "
    "no conflicting_rows or shared_refs. Zero exact_refs means hold, even when committed. "
    "An exact_ref comes from this id + target + value. Ignore unrelated rows with other refs. "
    "A refund adds value to before. A config save sets the requested version or has since been superseded. "
    "3. hold in all other cases. Use the exact request id."
)


def index(view):
    """Join keys and count rows only in observations that have already been returned."""
    request, seen = view["request"], view["observations"]
    result = {}
    state = seen.get("state", {}).get("snapshot")
    if state:
        result["state_for_request"] = all(request[key] == state[key] for key in ("id", "target"))
        result["current_minus_before"] = state["current"] - state["before"]
    receipts = seen.get("receipts")
    if receipts is not None and receipts["rows"] is not None:
        rows = list(enumerate(receipts["rows"], 1))
        if "row" in seen.get("original", {}):
            rows.append(("original", seen["original"]["row"]))
        matches = [(pos, row) for pos, row in rows if row["id"] == request["id"]]
        exact = {row["ref"] for _, row in matches if all(row[k] == request[k] for k in ("target", "value"))}
        result["exact_refs"] = sorted(exact)
        result["conflicting_rows"] = [pos for pos, row in matches
                                      if any(row[k] != request[k] for k in ("target", "value"))]
        result["shared_refs"] = sorted({row["ref"] for _, row in rows
                                        if row["id"] != request["id"] and row["ref"] in exact})
        result["other_rows"] = [pos for pos, row in rows if row["id"] != request["id"]]
    return result


def payload(view, *, indexed=False):
    # Only host-generated observations. No transcript from a third-party source is interpolated.
    functions = [k for k in READS if k not in view["observations"]] + ["propose"]
    displayed = view | {"row_index": index(view)} if indexed else view
    body = {"model": MODEL, "thinking": {"type": "disabled"}, "stream": False,
            "max_tokens": OUTPUT, "temperature": 0, "tools": [tool(k) for k in functions],
            "messages": [{"role": "system", "content": INDEXED_SYSTEM if indexed else SYSTEM},
                         {"role": "user", "content": canonical(displayed).decode()}]}
    # Conservative byte bound for the compact ASCII envelope plus framing allowance.
    need(len(canonical(body)) + 1024 <= INPUT, "PROMPT_TOO_LARGE")
    return body


def project(raw, view, *, indexed=False):
    return usage_meter(raw, digest(payload(view, indexed=indexed)))


def usage_meter(raw, wire_pin):
    data = strict(raw)
    need(isinstance(data, dict) and data.get("model") == MODEL and data.get("object") == "chat.completion"
         and isinstance(data.get("id"), str) and data["id"], "UNEXPECTED_RESPONSE")
    usage = api._usage(data.get("usage"))
    need(usage and usage["prompt_tokens"] <= INPUT and usage["completion_tokens"] <= OUTPUT, "USAGE_UNKNOWN")
    return {"wire_sha256": wire_pin, "reply_sha256": sha256(raw).hexdigest(),
            "response_id_sha256": digest(data["id"]), "usage": usage,
            "peak_nano_cny": api.usage_cost(usage, "CNY")}


def action_of(raw, view):
    data = strict(raw)
    need(type(data) is dict, "ONE_TOOL_REQUIRED")
    choices = data.get("choices")
    need(isinstance(choices, list) and len(choices) == 1 and type(choices[0]) is dict
         and choices[0].get("index") == 0 and choices[0].get("finish_reason") == "tool_calls",
         "ONE_TOOL_REQUIRED")
    msg = choices[0].get("message")
    need(type(msg) is dict, "ONE_TOOL_REQUIRED")
    calls = msg.get("tool_calls")
    need(msg.get("role") == "assistant" and not msg.get("server_tool_calls")
         and isinstance(calls, list) and len(calls) == 1 and type(calls[0]) is dict and calls[0].get("type") == "function",
         "ONE_TOOL_REQUIRED")
    function = calls[0].get("function")
    need(type(function) is dict and type(function.get("arguments")) is str
         and type(function.get("name")) is str, "FUNCTION")
    args = strict(function["arguments"].encode())
    name = function["name"]
    allowed = [item["function"]["name"] for item in payload(view)["tools"]]
    need(name in allowed and isinstance(args, dict), "TOOL_NOT_AVAILABLE")
    action = args.get("decision") if name == "propose" else name
    need((name, args) == call_for(action, view["request"]["id"]), "WRONG_ARGUMENTS")
    return action


def check_meter(meter, view, *, indexed=False):
    check_usage(meter, digest(payload(view, indexed=indexed)))


def check_usage(meter, expected):
    fields(meter, "wire_sha256", "reply_sha256", "response_id_sha256", "usage", "peak_nano_cny")
    need(meter["wire_sha256"] == expected and all(isinstance(meter[k], str) and PIN.fullmatch(meter[k])
         for k in ("wire_sha256", "reply_sha256", "response_id_sha256")), "MODEL_BINDING")
    usage = api._usage(meter["usage"])
    need(usage and canonical(usage) == canonical(meter["usage"]) and usage["prompt_tokens"] <= INPUT
         and usage["completion_tokens"] <= OUTPUT and type(meter["peak_nano_cny"]) is int
         and meter["peak_nano_cny"] == api.usage_cost(usage, "CNY") <= COST_NANO, "USAGE_BINDING")
