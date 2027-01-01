"""Link separately verified deliveries to a sealed shift. Never splice two conversations."""
from dataclasses import dataclass

from . import desk_pickup, desk_rescue, desk_review, desk_shift, desk_shift_cases as cases
from .sources import need


@dataclass(frozen=True)
class Delivery:
    item: desk_review.Checked
    row: dict
    history: dict
    original: dict


def delivery(before, incoming):
    """Match the request using the verified case and turn, independently of its amount."""
    extra = desk_review.compare([incoming])
    added, = desk_shift.build(desk_rescue.Inputs([incoming], extra))["rows"]
    path = extra["paths"][added["path"]]
    need(path["turn"] is not None, "ARRIVAL_NOT_LOCATED")
    old = next((g for g in before["queue"] if g["case_sha256"] == path["case_sha256"]
                and g["turn"] == path["turn"] and g["request"] == incoming.request), None)
    need(old is not None, "ARRIVAL_OTHER_REQUEST")
    return Delivery(incoming, added, path, old)


def extend(before, source, deliveries, *, later=()):
    """Keep every original slot and control. Recompute the live ends across all new answers at once."""
    count = before["counts"]["files"]
    need(1 <= count <= desk_review.LIMIT and len(deliveries) <= desk_review.LIMIT
         and len(later) <= desk_review.LIMIT, "PICKUP_INPUT")
    paths = {k: dict(row) for k, row in source["paths"].items()}
    rows = [dict(r, slots=list(r["slots"])) for r in before["rows"]]
    for slot, addition in enumerate((*deliveries, *later), count + 1):
        added = addition.row
        paths.setdefault(added["path"], dict(addition.history))
        same = next((r for r in rows if r["record_sha256"] == added["record_sha256"]), None)
        if same:
            same["slots"].append(slot)
        else:
            rows.append(dict(added, slots=[slot]))
    differences = desk_review.link(paths)
    for row in rows:
        history = paths[row["path"]]
        row["continued_in"] = sorted(n for r in rows if r["path"] in history["continued_in"] for n in r["slots"])
        row["issues"] = cases.issues(history, row["evidence"])
    queue, changes = cases.queue({**source, "paths": paths, "differences": differences}, rows)
    return paths, rows, queue, changes


def relation(rows, earlier, paths, added):
    """Which live questions in the preceding view were answered by this particular history?"""
    key = added["path"]
    path = paths[key]
    same = any(r["record_sha256"] == added["record_sha256"] for r in rows)
    # Count answers only at the exact outstanding question, never by file digest,
    # request number, a later decision or a common ticket across two histories.
    answered = {answer["question"] for answer in path["answers"]}
    prior = [r for r in rows if not r["continued_in"] and key in paths[r["path"]]["continued_in"]]
    answered_slots = sorted(n for r in prior if (q := paths[r["path"]]["waiting"]) and
                            q["question"] in answered for n in r["slots"])
    if same:
        kind = "COPY"
    elif key in earlier:
        kind = "SAME_HISTORY"
    elif path["continued_in"]:
        kind = "EARLIER"
    elif prior:
        kind = "CONTINUATION"
    elif any(row["opening"] == path["opening"] for row in earlier.values()):
        kind = "BRANCH"
    else:
        kind = "SEPARATE"
    return kind, answered_slots


def reconcile(batch, incoming):
    """Rebuild the original one-delivery report, including the exact question it answered."""
    before, inputs = batch.report, batch.inputs
    source = inputs.source or desk_review.compare(inputs.items)
    need(len(inputs.items) == before["counts"]["files"], "PICKUP_INPUT")
    slot = len(inputs.items) + 1
    addition = delivery(before, incoming)
    old, added = addition.original, addition.row
    paths, _, queue, changes = extend(before, source, [addition])
    group, = [g for g in queue if slot in g["slots"]]
    support = sorted(s["step"] for s in group["support"] if slot in s["slots"])
    kind, answered_slots = relation(before["rows"], source["paths"], paths, added)
    arrival = {"slot": slot, "handoff_sha256": incoming.handoff_sha256, "record_sha256": added["record_sha256"],
               "before_slots": old["slots"], "relation": kind, "answered_slots": answered_slots,
               "steps": added["evidence"], "support_steps": support, "queue": queue, "differences": changes,
               "added_disputes": [c["question"] for c in changes if [slot] in c["slots"]],
               "merchant_changed": old["merchant"] != group["merchant"]}
    # Historical opportunity only. Receiving an existing investigation selects no new request.
    choice = {**desk_pickup.choices(before, inputs.items), "selected": None}
    report = desk_pickup.report(before, inputs.items, choice, None)
    return {**report, "arrival": arrival, "review": bool(before["review"] or any(g["attention"] for g in queue)),
            "follow_requests": sum(g["state"] in ("CHECK", "TRACE") for g in queue),
            "unresolved": sum(g["state"] == "CHECK" for g in queue)}
