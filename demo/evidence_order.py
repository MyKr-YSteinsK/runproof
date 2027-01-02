"""Same-case ConfigCenter investigations. This module never opens a model connection."""
from hashlib import sha256
from pathlib import Path

from integrations.config_center import inquiry_facts as facts
from integrations.openjiuwen.inquiry import wire
from integrations.openjiuwen.inquiry.sources import DECISIONS, canonical, digest, fields, need, strict

SCHEMA = "runproof.evidence-order.v1"
RECORDING = Path(__file__).with_name("order_recording.json")
RECORDING_SHA256 = "6ce4a8dcc241377ba62dc964d983cd0feac33a4b8b545f5944c2be4abc93cb42"
DECK = "5d510ee153b8950126a67a11e5ce1b16b44c89a1d8e8c3e51b48eb35b6b4e610"

PROMPT = (
    "Investigate one synthetic configuration save. Use the select function exactly once, no prose. "
    "Minimize reads. prior shows how often current or receipt was missing across n earlier cases from "
    "this source. Check the more often missing first. Read each source at most once. "
    "If current is null or the receipt observation is null or unbound, hold immediately. "
    "Unless rollback is explicit, a null receipt or one not matching desired also requires immediate hold. "
    "Only if viable, check history. A non-hold proposal requires all three reads. "
    "Confirm only if bound MATCHING_RECEIPT result and original history both equal desired, count and "
    "revision positive, and current equals desired or has a later version. "
    "Propose rolled_back only with explicit rollback, no receipt, no original and current equal to before. "
    "Otherwise hold. Content letters are equality labels. Never retry."
)


def payload(view, prior):
    """Rebuild one model turn from visible observations only."""
    choices = [k for k in facts.READS if k not in view["observations"]] + list(DECISIONS)
    function = {"name": "select", "parameters": {"type": "object", "required": ["action"],
                "properties": {"action": {"type": "string", "enum": choices}}, "additionalProperties": False}}
    body = {"model": wire.MODEL, "thinking": {"type": "disabled"}, "stream": False,
            "max_tokens": wire.OUTPUT, "temperature": 0,
            "tools": [{"type": "function", "function": function}],
            "messages": [{"role": "system", "content": PROMPT},
                         {"role": "user", "content": canonical(view | {"prior": prior}).decode()}]}
    need(len(canonical(body)) + 1024 <= wire.INPUT, "PROMPT_TOO_LARGE")
    return body


def alias(number):
    # Independent of the outcome and snapshot. Different cases cannot share a meter.
    return "C-" + digest([SCHEMA, number])[:20].upper()


def receipt_first(view):
    seen = view["observations"]
    if "receipt" not in seen:
        return "receipt"
    row = seen["receipt"]
    if not row or not row["bound"]:
        return "hold"
    receipt = row["receipt"]
    if row["rollback"]:
        if receipt:
            return "hold"
    elif not receipt or receipt["status"] != "MATCHING_RECEIPT" or receipt["result"] != view["request"]["desired"]:
        return "hold"
    return facts.choose(view)


def adaptive(prior):
    fields(prior, "n", "current", "receipt")
    n = prior["n"]
    need(type(n) is int and 0 < n <= 999999 and all(type(prior[k]) is int and 0 <= prior[k] <= n
                                         for k in ("current", "receipt")), "INVALID_PRIOR")
    return receipt_first if prior["receipt"] > prior["current"] else facts.choose


def run(case, select):
    return facts._run(case["intent"], case["snapshot"], select, alias(case["id"]))


def replay(case, entry, ids):
    fields(entry, "id", "source_sha256", "turns")
    steps = entry["turns"]
    need(type(steps) is list and 1 <= len(steps) <= 4 and entry["id"] == case["id"], "TURN_COUNT")
    remaining = iter(steps)

    def select(view):
        step = next(remaining, None)
        fields(step, "action", "meter")
        meter = step["meter"]
        wire.check_usage(meter, digest(payload(view, case["prior"])))
        identity = meter["response_id_sha256"]
        need(identity not in ids, "DUPLICATE_RESPONSE")
        ids.add(identity)
        return step["action"]

    report = run(case, select)
    need(entry["source_sha256"] == report["source_sha256"] and len(report["steps"]) == len(steps),
         "WRONG_RECORDING")
    return report


def score(report, expected, meters=()):
    proposal, decision = report["proposal"], report["decision"]
    return dict(reads=[s["action"] for s in report["steps"][:-1]], proposal=proposal, decision=decision,
                reason=report["reason"], blocked=proposal != decision, wrong=proposal != expected,
                premature=proposal == "hold" and expected != "hold", requests=len(meters),
                nano=sum(m["peak_nano_cny"] for m in meters))


def compare(cases, entries):
    need(type(entries) is list and len(entries) <= len(cases), "RECORD_COUNT")
    ids, rows = set(), []
    for number, case in enumerate(cases, 1):
        need(case["id"] == number, "CASE_ORDER")
        expected = case["expected"]
        strategies = {"current": facts.choose, "receipt": receipt_first, "adaptive": adaptive(case["prior"])}
        routes = {}
        for name, select in strategies.items():
            report = run(case, select)
            verdict = report["verdict"]
            need(verdict["status"] == {"confirmed": "CONFIRMED_COMMITTED", "rolled_back": "CONFIRMED_ROLLED_BACK",
                                      "hold": "NEEDS_REVIEW"}[expected], "CASE_DRIFT")
            routes[name] = score(report, expected)
        if number <= len(entries):
            entry = entries[number - 1]
            measured = replay(case, entry, ids)
            routes["deepseek"] = score(measured, expected, [t["meter"] for t in entry["turns"]])
        rows.append(dict(id=number, source=case["source"], source_sha256=report["source_sha256"],
                         prior=case["prior"], expected=expected,
                         reason=verdict["reason"], routes=routes))
    return {"schema": SCHEMA, "rows": rows}


def _local(body):
    """Reuse the native checks and bind a what-if to the exact displayed review."""
    from demo import native_review
    fields(body, "order", "prior", "review_sha256")
    request = body["order"]
    fields(request, "native", "files")
    need(request["native"] == "config", "CONFIG_REQUIRED")
    pick = adaptive(body["prior"])
    report = native_review.command(request)
    need(digest(report) == body["review_sha256"], "REPORT_MISMATCH")
    files = request["files"]
    intent = strict(files["intent"].encode())
    rows = []
    for idx, review in enumerate(report["reviews"]):
        key = "supplement" if idx else "readback"
        shot = strict(files[key].encode()) if key in files else None
        routes = {}
        for label, select in (("current", facts.choose), ("receipt", receipt_first)):
            trial = facts.run_case(intent, shot, select=select)
            need(trial["decision"] == review["decision"], "DECISION_CHANGED")
            routes[label] = [step["action"] for step in trial["steps"][:-1]]
        rows.append(routes)
    return dict(schema=SCHEMA, review_sha256=digest(report), rows=rows, prior=body["prior"],
                first="receipt" if pick is receipt_first else "current")


def command(body):
    need(type(body) is dict, "INVALID_ORDER")
    if isinstance(body.get("order"), dict):
        return _local(body)
    from demo.order_cases import cases
    deck = cases()
    need(digest(deck) == DECK, "CASE_DRIFT")
    if body.get("order") == "originals":
        fields(body, "order", "id", "source_sha256")
        number = body["id"]
        need(type(number) is int and 1 <= number <= len(deck), "UNKNOWN_EXAMPLE")
        case = deck[number - 1]
        pair = [case["intent"], case["snapshot"]]
        need(case["id"] == number and digest(pair) == body["source_sha256"], "WRONG_CASE")
        return dict(intent=canonical(pair[0]).decode(), readback=canonical(pair[1]).decode())
    fields(body, "order")
    need(body["order"] is True, "ORDER_ONLY")
    try:
        raw = RECORDING.read_bytes()
    except OSError:
        raise ValueError("RECORDING_UNAVAILABLE") from None
    need(sha256(raw).hexdigest() == RECORDING_SHA256, "RECORDING_CHANGED")
    return compare(deck, strict(raw))
