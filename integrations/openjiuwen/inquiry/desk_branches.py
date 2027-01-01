"""Compare what one reply can change with the very next step in a checked investigation."""
from . import desk_agent, desk_arrival, desk_claims, desk_pickup, desk_pickup_agent as agent, desk_review
from . import desk_shift, desk_shift_cases as cases, refund_consult as consult, refund_desk as desk
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-choices/v1"
OUTCOMES = ("MATCH", "MISMATCH", "DECLINED", "UNAVAILABLE")


def remaining(question):
    """Drop all identifiers. A known original needs no questions. A pending one includes this ask."""
    view = question["view"]
    need(not view["observations"] and not any(a["answer"] in consult.NO_FILE for a in view["answers"]),
         "BRANCH_CLOSED")
    counts = {}
    for owner, label in consult.ROLES.items():
        present = view["registration"][owner] in view["received"]
        used = sum(a["to"] == owner for a in view["answers"])
        need(0 <= used <= consult.MAX_ASKS and (present or used < consult.MAX_ASKS), "BRANCH_LIMIT")
        counts[label] = 0 if present else consult.MAX_ASKS - used
    need(any(counts.values()), "BRANCH_CLOSED")
    return counts


def _check(question, owner, plan):
    # Independent constraints on advice. No branch can predict a ledger result.
    counts, reply = plan["input"], plan["proposal"]
    need(desk_agent.plan(question)[0] == "ask_" + owner and counts == remaining(question), "BRANCH_HOLDER")
    left = counts[consult.ROLES[owner]]
    other = [k for k, label in consult.ROLES.items() if owner != k and counts[label]]
    need(left and reply == {
        "MATCH": "ask_" + other[0] if other else "state",
        "MISMATCH": "ask_" + owner if left > 1 else "hold",
        "DECLINED": "hold", "UNAVAILABLE": "hold",
    }, "BRANCH_ACTION")


def at_desk(doc):
    """Only for an open direct handover. Clue and private-archive protocols have different limits."""
    question = doc["steps"][-1]["question"]
    plan = agent.alternatives(remaining(question))
    _check(question, doc["waiting"]["to"], plan)
    return plan["proposal"]


def forecast(batch, channel=None):
    """The worker sees counts, then distinct opportunities in a stable order. No receipt argument."""
    choice = desk_pickup.choices(batch.report, batch.inputs.items, channel=channel)
    positions, distinct = [], {}
    for group, option in zip(batch.report["queue"], choice["options"], strict=True):
        q = option["question"]
        context = {k: group[k] for k in ("case_sha256", "turn", "request", "slots", "tasks", "merchant", "state")}
        row = {"group": context, "reason": option["reason"], "question": q}
        positions.append(row)
        if q is None:
            continue
        doc = batch.inputs.items[q["slots"][0] - 1].record
        counts = remaining(doc["steps"][-1]["question"])
        key = canonical(counts)
        distinct[key] = counts
        row["key"] = key
    calls = {k: agent.alternatives(distinct[k], channel) for k in sorted(distinct)}
    for row in positions:
        if q := row["question"]:
            question = batch.inputs.items[q["slots"][0] - 1].record["steps"][-1]["question"]
            key = row.pop("key")
            _check(question, q["owner"], calls[key])
            row["plan"] = list(calls).index(key)
    return {"priority": choice["priority"], "suggested": choice["suggested"],
            "options": positions, "calls": list(calls.values())}


def _compare(original, answered, action, handoff):
    step = len(original["steps"])
    count = len(original["deliveries"])
    delivery = answered["deliveries"][count]
    contact = delivery["contact"]
    # Match the complete outstanding question including its prior conversation.
    need(delivery["step"] == step and len(answered["steps"]) > step and
         desk_review.question(original, count, step, original["waiting"]) ==
         desk_review.question(answered, count, step, contact), "BRANCH_QUESTION")
    kind = contact["answer"].upper()
    if kind in ("FILE", "COPY"):
        kind = "MATCH" if contact["match"] else "MISMATCH"
    need(kind in OUTCOMES, "BRANCH_ANSWER")
    trail = list(desk_claims.trace(answered))[step - 1:]
    actual = trail[1]["action"]
    result = answered["result"]
    decision = result and result["decision"]
    return {"handoff_sha256": handoff, "record_sha256": digest(answered),
            "kind": kind, "answer": contact["answer"], "step": step,
            "expected": action[kind], "actual": actual, "agrees": action[kind] == actual,
            "later_deliveries": len(answered["deliveries"]) - count - 1, "trail": trail,
            "merchant": decision if decision in cases.PROVEN else "UNKNOWN",
            "pending": bool(answered["waiting"]), "review": bool(not result or result["review"])}


def _observed(batch, forecast, incoming):
    arrival = desk_arrival.reconcile(batch, incoming)["arrival"]
    candidates = [(i, q) for i, row in enumerate(forecast["options"]) if (q := row["question"])
                  and set(q["slots"]).intersection(arrival["answered_slots"])]
    need(len(candidates) <= 1, "BRANCH_AMBIGUOUS")
    comparison = None
    if candidates:
        i, q = candidates[0]
        slot = q["slots"][0]
        plan = forecast["calls"][forecast["options"][i]["plan"]]
        original = batch.inputs.items[slot - 1].record
        comparison = {"index": i, **_compare(original, incoming.record, plan["proposal"], incoming.handoff_sha256)}
    return {"arrival": arrival, "comparison": comparison}


def turns(case):
    rows = {r["cell"]: r["turn"] for r in case.rows}
    suffix = "-sequence" if len(case.rows) == 6 else "-follow"
    return tuple(rows[k + suffix] for k in "ABC")


def _practice(batch, forecast, case):
    """A closed exercise. Fork the same verified prefix four ways, never a holder's files."""
    a, b, c = turns(case)
    docs = [v.record for v in batch.inputs.items]
    need(len(docs) == 5 and docs[0] == docs[4] and forecast["priority"]["input"] == {"one": 3, "two": 0}
         and len(forecast["options"]) == 3, "BRANCH_EXERCISE")
    for doc, turn in zip(docs[:3], (a, b, c), strict=True):
        need(doc["case_sha256"] == case.pin and doc["route"]["turn"] == turn and doc["route"]["start"] == "ticket"
             and not doc["deliveries"] and doc["waiting"]["to"] == "operator", "BRANCH_EXERCISE")
    need(docs[3] == desk.deliver(case, docs[1], a), "BRANCH_EXERCISE")
    trials = []
    for row in forecast["options"]:
        q = row["question"]
        doc = docs[q["slots"][0] - 1]
        turn = doc["route"]["turn"]
        action = forecast["calls"][row["plan"]]["proposal"]
        replies = (turn, b if turn == a else a, "declined", "unavailable")
        runs = {}
        for kind, answer in zip(OUTCOMES, replies, strict=True):
            returned = desk.deliver(case, doc, answer)
            entry = _compare(doc, returned, action, None)
            need(entry["kind"] == kind and not entry["later_deliveries"], "BRANCH_EXERCISE")
            runs[kind] = entry
        trials.append(runs)
    return trials


def report(batch, plan, *, example=None, incoming=None):
    need(example is None or incoming is None, "BRANCH_SOURCE")
    before = batch.report
    record = {"schema": SCHEMA, "before_sha256": digest(before), "forecast": plan,
              "forecast_sha256": digest(plan), "interrupted": before["interrupted"],
              "practice": _practice(batch, plan, example) if example is not None else None,
              "received": _observed(batch, plan, incoming) if incoming is not None else None,
              "review": True, "synthetic": True, "issuer_verified": False,
              "holder_access_verified": False, "customer_settlement_verified": False,
              "latest_verified": False, "scope_complete": False, "pickup_authorized": False,
              "writes_authorized": False, "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(record)) <= desk_shift.LIMIT, "BRANCH_SIZE")
    return record
