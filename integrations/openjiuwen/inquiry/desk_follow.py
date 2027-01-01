"""Replay later handoffs against the questions visible at each receipt, without rewriting a shift."""
from . import desk_arrival, desk_join, desk_review, desk_shift
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-follow/v1"
LIMIT = desk_review.LIMIT


def _questions(view, paths):
    """Bind a question to its full prefix and opening. A file reference alone can recur."""
    live = {}
    for row in view["rows"]:
        path = paths[row["path"]]
        q = path["waiting"]
        # An applicant clarification can leave the same holder request in
        # the record. It is a separate task, not a second request for a file.
        if row["continued_in"] or not q or q["to"] == "registration" or row["evidence"][-1]["outcome"] != "waiting":
            continue
        current = live.setdefault(row["path"], {
            "path": row["path"], "question": q["question"], "step": q["step"], "owner": q["to"],
            "prompt_sha256": q["prompt_sha256"], "case_sha256": path["case_sha256"], "turn": path["turn"],
            "request": path["request"], "slots": [],
        })
        current["slots"].extend(row["slots"])
    for q in live.values():
        q["slots"].sort()
    return live


def _answers(q, paths, rows):
    """A refusal answers a question but supplies no file. Another opening answers neither."""
    replies = {}
    for row in rows:
        if row["path"] not in paths[q["path"]]["continued_in"]:
            continue
        for reply in paths[row["path"]]["answers"]:
            if reply["question"] != q["question"]:
                continue
            # Repeating a wrong attachment is still an answer to the new
            # question. COPY at receipt level means the entire handoff recurred.
            if reply["answer"] in ("file", "copy"):
                code = "MATCH" if reply["match"] else "MISMATCH"
            else:
                need(reply["answer"] in ("declined", "unavailable"), "FOLLOW_ANSWER")
                code = reply["answer"].upper()
            group = replies.setdefault(reply["item"], {"outcome": code, "item": reply["item"], "slots": []})
            group["slots"].extend(row["slots"])
    choices = sorted(replies.values(), key=lambda x: min(x["slots"]))
    for choice in choices:
        choice["slots"].sort()
    status = "WAITING" if not choices else choices[0]["outcome"] if len(choices) == 1 else "DISPUTED"
    return {**q, "status": status, "answers": choices}


def build(batch, parts, joined, arrivals):
    """Inputs are replayed by the host. Keep the same slots when the next colleague takes over."""
    need(1 <= len(arrivals) <= LIMIT, "FOLLOW_COUNT")
    source = batch.inputs.source or desk_review.compare(batch.inputs.items)
    current, paths, _ = desk_join.position(batch, source, parts)
    need(joined["schema"] == desk_join.SCHEMA and joined["before_sha256"] == digest(batch.report)
         and all(canonical(current[k]) == canonical(joined[k]) for k in current if k != "receipts"),
         "FOLLOW_PARENT")
    origin = digest(joined)
    # The ledger may now be known even though the earlier holder access is still unverified.
    unconfirmed = [{"part": i, **{k: r[k] for k in ("case_sha256", "turn", "origin_slot", "owner")}}
                   for i, r in enumerate(joined["receipts"], 1) if r["kind"] == "UNCONFIRMED"]
    previous = joined
    watched = _questions(current, paths)
    timeline, deliveries = [], []
    for item in arrivals:
        prior, earlier = current, paths
        focus = next((key for key, q in watched.items() if prior["suggested_slot"] in q["slots"]), None)
        need(not prior["suggested_slot"] or focus, "FOLLOW_QUESTION")
        delivery = desk_arrival.delivery(batch.report, item)
        deliveries.append(delivery)
        current, paths, slots = desk_join.position(batch, source, parts, later=deliveries)
        kind, answered = desk_arrival.relation(prior["rows"], earlier, paths, delivery.row)
        slot = slots[item.handoff_sha256]
        request = delivery.original
        # Record what this file addresses even after another answer ended the live path.
        # Seeing two different answers changes the review; it never creates a second vote.
        # Refresh the slots of an open question if another engine recorded
        # the same prefix. Snapshot them now so later copies cannot appear
        # in an earlier receipt. Do not drop a question after it is answered.
        focused_slots = watched[focus]["slots"] if focus else []
        watched.update(_questions(current, paths))
        observed = [_answers(q, paths, current["rows"]) for q in watched.values()]
        links = [{"path": q["path"], "slots": q["slots"], "outcome": a["outcome"], "status": q["status"]}
                 for q in observed for a in q["answers"] if slot in a["slots"]]
        timeline.append({
            "previous_sha256": digest(previous), "handoff_sha256": item.handoff_sha256, "slot": slot,
            "case_sha256": request["case_sha256"], "turn": request["turn"], "request": request["request"],
            "focus": focus, "focus_slots": focused_slots, "relation": kind, "answered_slots": answered, "replies": links,
            "before": desk_join.status(prior, request), "after": desk_join.status(current, request),
            "outlook": current["outlook"],
        })
        previous = {
            "schema": SCHEMA, "original_sha256": origin, "original": joined["outlook"],
            "interrupted": joined["interrupted"], "unconfirmed": unconfirmed,
            "timeline": list(timeline), "questions": observed,
            **{k: v for k, v in current.items() if k != "receipts"},
            "review": bool(joined["review"] or any(g["attention"] for g in current["queue"])),
            "synthetic": True, "issuer_verified": False, "scope_complete": False, "latest_verified": False,
            "customer_settlement_verified": False, "writes_authorized": False, "pickup_authorized": False,
            "holder_access_verified": False, "provider_requests": 0, "refund_attempts": 0,
        }
        need(len(canonical(previous)) <= desk_shift.LIMIT, "FOLLOW_SIZE")
    return previous
