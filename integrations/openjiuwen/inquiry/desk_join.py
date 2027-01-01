"""Read-only reconciliation of verified results on a single shift, with one omission at a time."""
from dataclasses import dataclass

from . import desk_arrival, desk_pickup, desk_review, desk_shift, desk_shift_cases as cases
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-join/v1"
LIMIT = desk_review.LIMIT


@dataclass(frozen=True)
class Progress:
    pin: str
    summary: dict
    delivery: desk_arrival.Delivery | None


def progress(before, report, item):
    """Only for a rebuilt result. An empty selection and an unconfirmed selection are different."""
    need(report["schema"] == desk_pickup.SCHEMA and report["before_sha256"] == digest(before), "JOIN_PARENT")
    selected = report["choice"]["selected"]
    arrival = report.get("arrival")
    added = arrival or report["after"]
    need(bool(added) == (item is not None), "JOIN_RETURN")
    delivery = desk_arrival.delivery(before, item) if item else None
    if delivery:
        need(added["handoff_sha256"] == item.handoff_sha256 and added["record_sha256"] == digest(item.record),
             "JOIN_RETURN")
    group = delivery.original if delivery else None
    question = None
    if selected:
        slot = selected["slot"]
        original, = (g for g in before["queue"] if slot in g["slots"])
        need(not group or original == group, "JOIN_REQUEST")
        group = original
        question, = (v["question"] for v in report["choice"]["options"]
                     if v["question"] and slot in v["question"]["slots"])
    if arrival:
        kind, answered = arrival["relation"], arrival["answered_slots"]
    elif added:
        kind, answered = "MATCHED", question["slots"]
    else:
        kind, answered = ("UNCONFIRMED" if selected else "NO_SELECTION"), []
    summary = {"report_sha256": digest(report), "kind": kind, "origin_slot": selected and selected["slot"],
               "case_sha256": group and group["case_sha256"], "turn": group and group["turn"],
               "request": group and group["request"], "answered_slots": answered,
               "owner": question and question["owner"], "prompt_sha256": question and question["prompt_sha256"],
               "handoff_sha256": item and item.handoff_sha256}
    return Progress(summary["report_sha256"], summary, delivery)


def _outlook(queue, choice, differences):
    """Use request identity, not a slot that may change when one contribution is absent."""
    question = None
    if slot := choice["suggested"]:
        group, = (g for g in queue if slot in g["slots"])
        live, = (o["question"] for o in choice["options"] if o["question"] and slot in o["question"]["slots"])
        question = {**{k: group[k] for k in ("case_sha256", "request", "turn")},
                    **{k: live[k] for k in ("owner", "step", "prompt_sha256")}}
    return {"priority": choice["priority"], "suggestion": question, "differences": len(differences),
            "unresolved": sum(g["state"] == "CHECK" for g in queue),
            "trace": sum(g["state"] == "TRACE" for g in queue),
            "held": sum(o["reason"] == "CHECK_HOLDER" for o in choice["options"])}


def numbers(items, pins):
    """Fixed host filenames. Preserve the old slot numbers, including gaps left by copies."""
    by_pin = {}
    for slot, item in enumerate(items, 1):
        by_pin.setdefault(item.handoff_sha256, slot)
    for i, pin in enumerate(sorted(set(pins).difference(by_pin)), len(items) + 1):
        by_pin[pin] = i
    return by_pin


def _review_evidence(before, queue):
    # Replaying the same answer with a second engine can change the record
    # digest. Retain both file references under the one observed path.
    for group in queue:
        support = {}
        for evidence in group["support"]:
            key = evidence["path"]
            fact = support.setdefault(key, dict(evidence, slots=[]))
            need((fact["step"], fact["decision"]) == (evidence["step"], evidence["decision"]), "JOIN_HISTORY")
            fact["slots"].extend(evidence["slots"])
        for fact in support.values():
            fact["slots"].sort()
        group["support"] = list(support.values())

    # The live path has moved on. An independent failed control on an earlier
    # path remains a task, never an observation of the merchant's ledger.
    for original in before["queue"]:
        for task in original["tasks"]:
            if task["code"] != "CONTROL":
                continue
            current, = (g for g in queue if original["slots"][0] in g["slots"])
            existing = next((t for t in current["tasks"] if t["code"] == "CONTROL"), None)
            if existing:
                existing["slots"] = sorted(set(existing["slots"] + task["slots"]))
            else:
                current["tasks"].append(task)
                current["tasks"].sort(key=lambda t: cases.NEXT.index(t["code"]))
            if current["state"] == "KNOWN":
                current.update(state="TRACE", attention=True)
    queue.sort(key=lambda g: (cases.ORDER.index(g["state"]), g["case_sha256"], g["turn"] or 0, g["opening"]))


def position(batch, source, parts, channel=None, *, later=()):
    """Keep the original and merged slots stable. New handoffs follow in local receipt order."""
    need(len(later) <= LIMIT, "FOLLOW_COUNT")
    before, items = batch.report, batch.inputs.items
    by_pin = numbers(items, (p.summary["handoff_sha256"] for p in parts if p.delivery))
    pending, additions = set(), {}
    for part in parts:
        row = part.summary
        if row["kind"] == "UNCONFIRMED":
            pending.add((row["case_sha256"], row["turn"], row["owner"]))
        if part.delivery and by_pin[row["handoff_sha256"]] > len(items):
            additions[row["handoff_sha256"]] = part.delivery
    extra = [additions[pin] for pin in sorted(additions)]
    fresh = []
    for entry in later:
        pin = entry.item.handoff_sha256
        if pin not in by_pin:
            fresh.append(entry)
            by_pin[pin] = len(items) + len(extra) + len(fresh)
    paths, rows, queue, differences = desk_arrival.extend(before, source, extra, later=fresh)
    _review_evidence(before, queue)
    combined = [*items, *(new.item for new in extra), *(new.item for new in fresh)]
    options = desk_pickup.choices({"queue": queue, "rows": rows}, combined, channel=channel, held=pending)
    outlook = _outlook(queue, options, differences)
    view = {"outlook": outlook, "options": options["options"], "suggested_slot": options["suggested"],
            "queue": queue, "differences": differences, "histories": len(paths),
            "receipts": [dict(p.summary, slot=by_pin.get(p.summary["handoff_sha256"])) for p in parts],
            "rows": [{k: r[k] for k in ("slots", "path", "record_sha256", "continued_in", "issues", "evidence")}
                     for r in rows]}
    return view, paths, by_pin


def status(combined, receipt):
    """Explain the same request in two views without comparing renumbered files."""
    if receipt["turn"] is None:
        return None
    for group, option in zip(combined["queue"], combined["options"], strict=True):
        if (group["case_sha256"], group["turn"]) == (receipt["case_sha256"], receipt["turn"]):
            question = option["question"]
            return {"merchant": group["merchant"], "reason": option["reason"],
                    "missing": question and question["missing"],
                    "tasks": sorted({t["code"] for t in group["tasks"]})}
    raise ValueError("JOIN_REQUEST")


def build(batch, submissions, channel=None):
    """The SDK, if requested, sees only the two counts for the full set. All comparisons are local."""
    need(1 <= len(submissions) <= LIMIT, "JOIN_COUNT")
    distinct = {p.pin: p for p in submissions}
    parts = [distinct[k] for k in sorted(distinct)]
    before = batch.report
    source = batch.inputs.source or desk_review.compare(batch.inputs.items)
    original = _outlook(before["queue"], desk_pickup.choices(before, batch.inputs.items), before["differences"])
    # Omit a distinct report, including all its literal copies. Never model absence as a refusal.
    without, omitted = [], []
    for i, part in enumerate(parts):
        partial, _, _ = position(batch, source, parts[:i] + parts[i+1:])
        without.append(partial["outlook"])
        omitted.append(status(partial, part.summary))
    current, _, _ = position(batch, source, parts, channel)
    for receipt, missing in zip(current["receipts"], omitted, strict=True):
        receipt["impact"] = {"without": missing, "with": status(current, receipt)} if missing else None
    report = {"schema": SCHEMA, "before_sha256": digest(before), "original": original, "without": without,
              "interrupted": before["interrupted"], **current,
              "review": bool(before["review"] or any(p.summary["kind"] == "UNCONFIRMED" for p in parts)
                             or any(g["attention"] for g in current["queue"])),
              "synthetic": True, "issuer_verified": False, "scope_complete": False, "latest_verified": False,
              "customer_settlement_verified": False, "writes_authorized": False, "pickup_authorized": False,
              "holder_access_verified": False, "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(report)) <= desk_shift.LIMIT, "JOIN_SIZE")
    return report
