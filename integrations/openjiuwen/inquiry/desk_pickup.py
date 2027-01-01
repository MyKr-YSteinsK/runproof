"""One more original for a verified shift. Nothing here can open a holder's files."""
from . import desk_agent, desk_claims, desk_pickup_agent as agent, desk_review, desk_shift_cases as cases
from . import refund_consult as consult
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-pickup/v1"
# Only anomalies unrelated to permission can coexist with a currently open request.
ALLOWED = {"WAITING", "MISMATCH", "PROGRAM", "CONTROL"}


def _eligibility(group, rows, items):
    if group["state"] != "CHECK":
        return group["state"], None
    codes = [t["code"] for t in group["tasks"] if t["code"] not in ALLOWED]
    if codes:
        return codes[0], None
    live = [row for row in rows if not row["continued_in"]]
    # Two engines can record exactly the same history. Never take two independent
    # openings, answers or current questions as authority to pick the newest.
    if len({r["path"] for r in live}) != 1:
        return "MULTIPLE_PATHS", None
    slots = sorted(n for row in live for n in row["slots"])
    doc = items[slots[0] - 1].record
    waiting = doc["waiting"]
    if not waiting or doc["result"] or "clues" in doc:
        return "NO_OPEN_QUESTION", None
    question = doc["steps"][-1]["question"]
    owner, view = waiting["to"], question["view"]
    action, _ = desk_agent.plan(question)
    # Count missing registrations, not attachments. A wrong delivery adds bytes
    # without closing a gap. A past refusal or an exhausted question never reopens.
    missing = [key for key, pin in view["registration"].items() if pin not in view["received"]]
    if view["observations"] or owner not in missing or action != "ask_" + owner:
        return "NO_OPEN_QUESTION", None
    need({consult.ROLES[key] for key in missing} == set(doc["missing"]), "PICKUP_GAPS")
    for n in slots:
        copy = items[n - 1].record
        need(copy["waiting"] == waiting and copy["steps"] == doc["steps"], "PICKUP_HISTORY")
    return "ELIGIBLE", {"slots": slots, "missing": sorted(doc["missing"]), "owner": owner,
                        "step": len(doc["steps"]), "prompt_sha256": digest(question),
                        "reference": waiting["reference"], "expected": waiting["expected"]}


def choices(before, items, explicit=None, channel=None, *, held=()):
    """First remove ineligible requests. Only two counts go to the priority tool."""
    options, candidates = [], []
    for group in before["queue"]:
        rows = [r for r in before["rows"] if r["slots"][0] in group["slots"]]
        reason, question = _eligibility(group, rows, items)
        if question and (group["case_sha256"], group["turn"], question["owner"]) in held:
            # A public selection without a returned file may already have been attempted.
            # Keep it out of the tool input even when the same file has another slot.
            reason, question = "CHECK_HOLDER", None
        options.append({"reason": reason, "question": question})
        if question:
            candidates.append(question)
    last = [q for q in candidates if len(q["missing"]) == 1]
    call = agent.check({"one": len(last), "two": len(candidates) - len(last)}, channel)
    suggested = None
    if call["proposal"] == "LAST_FILE":
        need(len(last) == 1, "PRIORITY_AMBIGUOUS")
        suggested = last[0]["slots"][0]
    slot = explicit if explicit is not None else suggested
    selected = None
    if slot is not None:
        need(type(slot) is int and any(slot in q["slots"] for q in candidates), "SELECT_OPEN_FILE")
        item = items[slot - 1]
        selected = {"slot": slot, "record_sha256": digest(item.record), "handoff_sha256": item.handoff_sha256}
    return {"options": options, "priority": call, "suggested": suggested, "explicit": explicit, "selected": selected}


def _progress(original, previous, handoff):
    """Check the exact edge from the old record to a separately replayed new record."""
    doc = handoff["record"]
    route = original["route"]
    answer = {"to": original["waiting"]["to"], "item": route["turn"]}
    engine = doc["route"]["engines"][-1]
    step = len(original["steps"])
    expected = {**route, "answers": [*route["answers"], answer], "engines": [*route["engines"], engine]}
    need(canonical(doc["route"]) == canonical(expected) and
         doc["steps"][:step] == original["steps"] and
         doc["deliveries"][:-1] == original["deliveries"] and
         doc["dispatches"][:-1] == original["dispatches"] and
         doc.get("intake") == original.get("intake") and "clues" not in doc, "PICKUP_PREFIX")
    event = doc["deliveries"][-1]
    need(event["step"] == step and event["contact"]["match"] and
         event["contact"]["reference"] == original["waiting"]["reference"] and
         len(original["missing"]) == len(doc["missing"]) + 1, "PICKUP_DELIVERY")
    trace = list(desk_claims.trace(doc))
    fresh = trace[step:]
    reads = [e["action"] for e in fresh if e["action"] in consult.READ]
    need(bool(reads) == (not doc["missing"]) and len(reads) == len(set(reads)), "PICKUP_READS")
    history = desk_review.history(desk_review.Checked(digest(handoff), previous["request"], doc))
    history["reused_nonce"] = False  # rejected before selection
    tasks = cases.issues(history, trace)
    tasks.extend(t for t in previous["tasks"] if t["code"] in ("PROGRAM", "CONTROL"))
    decision = doc["result"] and doc["result"]["decision"]
    known = decision in cases.PROVEN
    return {"handoff_sha256": digest(handoff), "record_sha256": digest(doc), "engine": engine,
            "delivery": event, "steps": fresh, "reads": reads, "missing": doc["missing"], "tasks": tasks,
            "next_holder": doc["waiting"] and doc["waiting"]["to"], "merchant": decision if known else "UNKNOWN",
            "state": ("TRACE" if tasks else "KNOWN") if known else "CHECK"}


def report(before, items, choice, handoff):
    """Portable evidence says what is present. It cannot authenticate a private archive access."""
    selected = choice["selected"]
    after = None
    if handoff is not None:
        need(selected is not None, "UNREQUESTED_DELIVERY")
        slot = selected["slot"]
        group, = [g for g in before["queue"] if slot in g["slots"]]
        after = _progress(items[slot - 1].record, group, handoff)
    counts = before["counts"]
    return {"schema": SCHEMA, "before_sha256": digest(before), "choice": choice, "after": after,
            "unresolved": counts["unresolved"] - int(bool(after and after["merchant"] in cases.PROVEN)),
            "follow_requests": counts["follow_requests"] - int(bool(after and after["state"] == "KNOWN")),
            "review": bool(before["review"] or selected or after), "holder_access_verified": False,
            "issuer_verified": False, "scope_complete": False, "latest_verified": False,
            "customer_settlement_verified": False, "writes_authorized": False, "provider_requests": 0,
            "refund_attempts": 0, "synthetic": True}
