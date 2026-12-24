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


def payload(view):
    # Only host-generated observations. No transcript from a third-party source is interpolated.
    functions = [k for k in READS if k not in view["observations"]] + ["propose"]
    body = {"model": MODEL, "thinking": {"type": "disabled"}, "stream": False,
            "max_tokens": OUTPUT, "temperature": 0, "tools": [tool(k) for k in functions],
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": canonical(view).decode()}]}
    # Conservative byte bound for the compact ASCII envelope plus framing allowance.
    need(len(canonical(body)) + 1024 <= INPUT, "PROMPT_TOO_LARGE")
    return body


def project(raw, view):
    data = strict(raw)
    need(isinstance(data, dict) and data.get("model") == MODEL and data.get("object") == "chat.completion"
         and isinstance(data.get("id"), str) and data["id"], "UNEXPECTED_RESPONSE")
    usage = api._usage(data.get("usage"))
    need(usage and usage["prompt_tokens"] <= INPUT and usage["completion_tokens"] <= OUTPUT, "USAGE_UNKNOWN")
    return {"wire_sha256": digest(payload(view)), "reply_sha256": sha256(raw).hexdigest(),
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


def check_meter(meter, view):
    check_usage(meter, digest(payload(view)))


def check_usage(meter, expected):
    fields(meter, "wire_sha256", "reply_sha256", "response_id_sha256", "usage", "peak_nano_cny")
    need(meter["wire_sha256"] == expected and all(isinstance(meter[k], str) and PIN.fullmatch(meter[k])
         for k in ("wire_sha256", "reply_sha256", "response_id_sha256")), "MODEL_BINDING")
    usage = api._usage(meter["usage"])
    need(usage and canonical(usage) == canonical(meter["usage"]) and usage["prompt_tokens"] <= INPUT
         and usage["completion_tokens"] <= OUTPUT and type(meter["peak_nano_cny"]) is int
         and meter["peak_nano_cny"] == api.usage_cost(usage, "CNY") <= COST_NANO, "USAGE_BINDING")
