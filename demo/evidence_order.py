"""Same-case ConfigCenter investigations. This module never opens a model connection."""
from hashlib import sha256
from pathlib import Path

from integrations.config_center import inquiry_facts as facts
from integrations.config_center import inquiry_recovery
from integrations.openjiuwen.inquiry import wire
from integrations.openjiuwen.inquiry.sources import DECISIONS, canonical, digest, fields, need, strict

SCHEMA = "runproof.evidence-order.v1"
RECORDING = Path(__file__).with_name("order_recording.json")
RECORDING_SHA256 = "6ce4a8dcc241377ba62dc964d983cd0feac33a4b8b545f5944c2be4abc93cb42"
DECK = "5d510ee153b8950126a67a11e5ce1b16b44c89a1d8e8c3e51b48eb35b6b4e610"
RECOVERY_DECK = "9777d7e53d11c84c36c4d68c3ae06d7a422a929918728b0526dd1685d502512a"
RECOVERY_RECORDING = Path(__file__).with_name("recovery_recording.json")
RECOVERY_SHA256 = "9ec6c516e70550361b8ce9a602ee956034e130747f0266a209744f1260e8741b"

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


def alias(number, *, cohort="original"):
    # Independent of the outcome and snapshot. Different cases cannot share a meter.
    need(cohort in ("original", "recovery"), "COHORT")
    identity = [SCHEMA, number] if cohort == "original" else [SCHEMA, cohort, number]
    return "C-" + digest(identity)[:20].upper()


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


def run(case, select, *, cohort="original"):
    return facts._run(case["intent"], case["snapshot"], select, alias(case["id"], cohort=cohort))


def replay(case, entry, ids, *, cohort="original"):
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

    report = run(case, select, cohort=cohort)
    need(entry["source_sha256"] == report["source_sha256"] and len(report["steps"]) == len(steps),
         "WRONG_RECORDING")
    return report


def score(report, expected, meters=()):
    proposal, decision = report["proposal"], report["decision"]
    return dict(reads=[s["action"] for s in report["steps"][:-1]], proposal=proposal, decision=decision,
                reason=report["reason"], blocked=proposal != decision, wrong=proposal != expected,
                premature=proposal == "hold" and expected != "hold", requests=len(meters),
                nano=sum(m["peak_nano_cny"] for m in meters))


def compare(cases, entries, *, cohort="original"):
    need(type(entries) is list and len(entries) <= len(cases), "RECORD_COUNT")
    ids, rows = set(), []
    for number, case in enumerate(cases, 1):
        need(case["id"] == number, "CASE_ORDER")
        expected = case["expected"]
        strategies = {"current": facts.choose, "receipt": receipt_first, "adaptive": adaptive(case["prior"])}
        routes = {}
        for name, select in strategies.items():
            report = run(case, select, cohort=cohort)
            verdict = report["verdict"]
            need(verdict["status"] == {"confirmed": "CONFIRMED_COMMITTED", "rolled_back": "CONFIRMED_ROLLED_BACK",
                                      "hold": "NEEDS_REVIEW"}[expected], "CASE_DRIFT")
            routes[name] = score(report, expected)
        row = dict(id=number, source=case["source"], source_sha256=report["source_sha256"],
                   prior=case["prior"], expected=expected, reason=verdict["reason"], routes=routes)
        if number <= len(entries):
            entry = entries[number - 1]
            measured = replay(case, entry, ids, cohort=cohort)
            routes["deepseek"] = score(measured, expected, [t["meter"] for t in entry["turns"]])
            followup = inquiry_recovery.recover(case["intent"], case["snapshot"], measured,
                                                report_sha256=digest(measured), extra_reads=1)
            summary = {key: followup[key] for key in ("read", "reason", "decision", "finding")}
            summary["blind_reads"] = int(measured["proposal"] == "hold" and bool(measured["unchecked"]))
            row["rescue"] = summary
        rows.append(row)
    return {"schema": SCHEMA, "cohort": cohort, "rows": rows}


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


def _deck(cohort):
    from demo import order_cases, recovery_cases
    if cohort == "original":
        deck, expected = order_cases.cases(), DECK
    else:
        need(cohort == "recovery", "COHORT")
        deck, expected = recovery_cases.cases(), RECOVERY_DECK
    need(digest(deck) == expected, "CASE_DRIFT")
    return deck


def _entries(cohort):
    path, pin = (RECORDING, RECORDING_SHA256) if cohort == "original" else (RECOVERY_RECORDING, RECOVERY_SHA256)
    try:
        raw = path.read_bytes()
    except OSError:
        raise ValueError("RECORDING_UNAVAILABLE") from None
    need(sha256(raw).hexdigest() == pin, "RECORDING_CHANGED")
    return strict(raw)


def command(body):
    need(type(body) is dict, "INVALID_ORDER")
    if isinstance(body.get("order"), dict):
        return _local(body)
    if body.get("order") in ("originals", "trace"):
        fields(body, "order", "id", "source_sha256")
        number = body["id"]
        need(type(number) is int and number >= 1, "UNKNOWN_EXAMPLE")
        for cohort in ("original", "recovery"):
            deck = _deck(cohort)
            if number <= len(deck):
                case = deck[number - 1]
                pair = [case["intent"], case["snapshot"]]
                if case["id"] == number and digest(pair) == body["source_sha256"]:
                    if body["order"] == "trace":
                        entry = _entries(cohort)[number - 1]
                        original = replay(case, entry, set(), cohort=cohort)
                        return dict(raw=canonical(original).decode(), sha256=digest(original))
                    return dict(intent=canonical(pair[0]).decode(), readback=canonical(pair[1]).decode())
        raise ValueError("WRONG_CASE")
    fields(body, "order", *(["cohort"] if "cohort" in body else []))
    need(body["order"] is True, "ORDER_ONLY")
    cohort = body.get("cohort", "original")
    deck = _deck(cohort)
    return compare(deck, _entries(cohort), cohort=cohort)
