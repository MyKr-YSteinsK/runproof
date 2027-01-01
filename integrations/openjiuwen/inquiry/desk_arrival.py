"""Compare one already delivered handoff against a sealed shift. No holder or SDK is involved."""
from . import desk_pickup, desk_rescue, desk_review, desk_shift, desk_shift_cases as cases
from .sources import need


def reconcile(batch, incoming):
    """Append one verified item without replacing any file, stop, control or earlier session.

    Keep the shift's twelve-file limit separate from the single new delivery. Link the
    two verified histories, then use the same request grouping and evidence rules.
    """
    before, inputs = batch.report, batch.inputs
    source = inputs.source or desk_review.compare(inputs.items)
    extra = desk_review.compare([incoming])
    added, = desk_shift.build(desk_rescue.Inputs([incoming], extra))["rows"]
    key = added["path"]
    slot = len(inputs.items) + 1
    need(len(inputs.items) == before["counts"]["files"] and slot <= desk_review.LIMIT + 1, "PICKUP_INPUT")
    paths = {k: dict(row) for k, row in source["paths"].items()}
    path = paths.setdefault(key, extra["paths"][key])
    need(path["turn"] is not None, "ARRIVAL_NOT_LOCATED")
    old = next((g for g in before["queue"] if g["case_sha256"] == path["case_sha256"]
                and g["turn"] == path["turn"] and g["request"] == incoming.request), None)
    need(old is not None, "ARRIVAL_OTHER_REQUEST")

    differences = desk_review.link(paths)
    rows = [dict(r, slots=list(r["slots"])) for r in before["rows"]]
    same = next((r for r in rows if r["record_sha256"] == added["record_sha256"]), None)
    if same:
        same["slots"].append(slot)
    else:
        rows.append(dict(added, slots=[slot]))
    for row in rows:
        history = paths[row["path"]]
        row["continued_in"] = sorted(n for r in rows if r["path"] in history["continued_in"] for n in r["slots"])
        row["issues"] = cases.issues(history, row["evidence"])
    queue, changes = cases.queue({**source, "paths": paths, "differences": differences}, rows)
    group, = [g for g in queue if slot in g["slots"]]
    support = sorted(s["step"] for s in group["support"] if slot in s["slots"])
    # Count answers only at the exact outstanding question, never by file digest,
    # request number, a later decision or a common ticket across two histories.
    answered = {answer["question"] for answer in path["answers"]}
    prior = [r for r in before["rows"] if not r["continued_in"] and key in paths[r["path"]]["continued_in"]]
    answered_slots = sorted(n for r in prior if (q := paths[r["path"]]["waiting"]) and
                            q["question"] in answered for n in r["slots"])
    if same:
        relation = "COPY"
    elif key in source["paths"]:
        relation = "SAME_HISTORY"
    elif path["continued_in"]:
        relation = "EARLIER"
    elif prior:
        relation = "CONTINUATION"
    elif any(row["opening"] == path["opening"] for row in source["paths"].values()):
        relation = "BRANCH"
    else:
        relation = "SEPARATE"
    arrival = {"slot": slot, "handoff_sha256": incoming.handoff_sha256, "record_sha256": added["record_sha256"],
               "before_slots": old["slots"], "relation": relation, "answered_slots": answered_slots,
               "steps": added["evidence"], "support_steps": support, "queue": queue, "differences": changes,
               "added_disputes": [c["question"] for c in changes if [slot] in c["slots"]],
               "merchant_changed": old["merchant"] != group["merchant"]}
    # Historical opportunity only. Receiving an existing investigation selects no new request.
    choice = {**desk_pickup.choices(before, inputs.items), "selected": None}
    report = desk_pickup.report(before, inputs.items, choice, None)
    return {**report, "arrival": arrival, "review": bool(before["review"] or any(g["attention"] for g in queue)),
            "follow_requests": sum(g["state"] in ("CHECK", "TRACE") for g in queue),
            "unresolved": sum(g["state"] == "CHECK" for g in queue)}
