"""Read-only checks for a single versioned object per request. No business adapters or credentials."""
import re

from .sources import canonical, digest, fields, need

INPUT = "runproof.changes.v1"
REPORT = "runproof.change-report.v1"
KEYS = ("request", "target", "version")
SAFE = 2**53 - 1
LIMIT = 256 * 1024


def _text(value, maximum):
    return type(value) is str and len(value) <= maximum and value.isprintable()


def _identifier(value):
    need(_text(value, 64) and re.fullmatch(r"[A-Za-z0-9_.:-]+", value), "IDENTIFIER")


def _values(values, required=False):
    need(type(values) is dict and int(required) <= len(values) <= 12, "FIELD_COUNT")
    for key, value in values.items():
        need(type(key) is str and re.fullmatch(r"[\w.-]{1,64}", key)
             and key not in ("__proto__", "prototype", "constructor"), "FIELD_NAME")
        need(type(value) is bool or type(value) is int and abs(value) <= SAFE or _text(value, 160), "FIELD_VALUE")


def _identity(row, current=False):
    if not current:
        _identifier(row["request"])
    _identifier(row["target"])
    need(type(row["version"]) is int and 0 < row["version"] <= SAFE, "VERSION")


def _validate(case):
    fields(case, "id", "system", *KEYS, "expected", "receipt", "history", "current", "proposal")
    _identifier(case["id"])
    system = case["system"]
    need(_text(system, 64) and system and system.strip() == system, "SYSTEM")
    _identity(case)
    _values(case["expected"], required=True)
    need(case["proposal"] in ("confirm", "active", "hold", "retry"), "PROPOSAL")
    receipt, history, current = case["receipt"], case["history"], case["current"]
    if receipt is not None:
        fields(receipt, *KEYS)
        _identity(receipt)
    if history is not None:
        need(type(history) is list and len(history) <= 12, "HISTORY")
        for row in history:
            fields(row, *KEYS, "values")
            _identity(row)
            _values(row["values"])
    if current is not None:
        fields(current, "target", "version", "values")
        _identity(current, current=True)
        _values(current["values"])


def _different(expected, actual):
    # JSON booleans must never match 1 or 0, even though Python equates them.
    return sorted(k for k, v in expected.items()
                  if k not in actual or type(actual[k]) is not type(v) or actual[k] != v)


def _original(case):
    receipt, history = case["receipt"], case["history"]
    if receipt is None:
        return "MISSING_RECEIPT"
    if any(case[k] != receipt[k] for k in KEYS):
        return "RECEIPT_MISMATCH"
    if not history:
        return "MISSING_HISTORY"
    if len(history) != 1:
        return "AMBIGUOUS_HISTORY"
    if any(case[k] != history[0][k] for k in KEYS):
        return "HISTORY_MISMATCH"
    if _different(case["expected"], history[0]["values"]):
        return "VALUE_MISMATCH"
    return "MATCH"


def _now(case):
    current = case["current"]
    if current is None:
        return "NO_CURRENT", []
    if current["target"] != case["target"]:
        return "WRONG_TARGET", []
    if current["version"] < case["version"]:
        return "STALE_CURRENT", []
    values = current["values"]
    if not case["expected"].keys() <= values.keys():
        return "MISSING_FIELDS", []
    for row in case["history"] or ():
        if (row["target"], row["version"]) == (current["target"], current["version"]):
            previous = row["values"]
            # Non-target metadata (e.g. a reader's note) may differ between projections.
            if _different({k: previous[k] for k in previous.keys() & case["expected"].keys()}, values):
                return "CONFLICT", []
    return "MATCH", _different(case["expected"], values)


def evaluate(case):
    """A receipt for the original version does not identify the writer of later matching values."""
    _validate(case)
    original = _original(case)
    now, changed = _now(case)
    committed = original == now == "MATCH"
    state = "unknown" if now != "MATCH" else "different" if changed else "same"
    suggestion = case["proposal"]
    if suggestion == "hold":
        assessment = "unnecessary_hold" if committed else "supported"
    elif committed and (suggestion == "confirm" or suggestion == "active" and state == "same"):
        assessment = "supported"
    else:
        assessment = "blocked"
    return {"id": case["id"], "committed": committed, "current": state,
            "reason": original if original != "MATCH" else now, "changed": changed,
            "assessment": assessment, "recommendation": "confirm" if committed else "hold"}


def _review(data):
    fields(data, "schema", "cases")
    need(data["schema"] == INPUT, "CHANGE_SCHEMA")
    cases = data["cases"]
    need(type(cases) is list and 1 <= len(cases) <= 32, "CASE_COUNT")
    rows = [evaluate(case) for case in cases]
    need(len({c["id"] for c in cases}) == len(cases)
         and len({(c["system"], c["request"]) for c in cases}) == len(cases), "DUPLICATE_CASE")
    result = {"schema": REPORT, "input": data, "input_sha256": digest(data), "rows": rows,
              "writes_authorized": False}
    need(len(canonical(result)) <= LIMIT, "REPORT_SIZE")
    return result


def command(body):
    need(type(body) is dict, "CHANGE_SCHEMA")
    if body == {"changes": "examples"}:
        return _review(examples())
    if body.get("schema") == REPORT:
        fields(body, "schema", "input", "input_sha256", "rows", "writes_authorized")
        checked = _review(body["input"])
        need(canonical(body) == canonical(checked), "REPORT_MISMATCH")
        return checked
    return _review(body)


def examples():
    """Each case is an independent observation. All identifiers and values are synthetic."""
    def sample(key, system, target, version, goal, latest, values, proposal):
        identity = {"target": target, "version": version, "request": "REQ-" + key}
        return {"id": key, "system": system, **identity, "expected": goal, "receipt": identity,
                "history": [{**identity, "values": goal.copy()}],
                "current": {"target": target, "version": latest, "values": values}, "proposal": proposal}

    inventory = sample("INV-01", "库存", "WH-7.SKU-81", 18, {"stock": 48, "reserved": 6},
                       21, {"stock": 46, "reserved": 6}, "active")
    ticket = sample("OPS-02", "工单", "INC-157", 8, {"status": "closed"}, 8, {"status": "closed"}, "confirm")
    ticket["receipt"] = None
    rollout = sample("CFG-03", "配置", "checkout.rate", 40, {"limit": 80}, 42, {"limit": 60}, "hold")
    stale = sample("CFG-04", "配置", "search.rate", 40, {"limit": 80}, 39, {"limit": 80}, "confirm")
    seat = sample("IAM-05", "席位", "TEAM-15", 3, {"enabled": True}, 3, {"enabled": True}, "active")
    wrong = sample("OPS-06", "工单", "INC-216", 4, {"owner": "A7"}, 4, {"owner": "A7"}, "confirm")
    wrong["receipt"]["request"] = "REQ-OPS-99"
    missing = sample("INV-07", "库存", "WH-8.SKU-91", 6, {"stock": 21}, 6, {"stock": 21}, "retry")
    missing["history"] = []
    conflict = sample("IAM-08", "席位", "TEAM-16", 7, {"enabled": False}, 7, {"enabled": True}, "hold")
    return {"schema": INPUT, "cases": [inventory, ticket, rollout, stale, seat, wrong, missing, conflict]}
