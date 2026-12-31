"""A separate, read-only agent for the unfinished conversations in a verified handover."""
from . import desk_agent, desk_bench, desk_claims, desk_coach as coach, desk_reply_rescue
from . import desk_rescue, desk_retest, desk_review, desk_shift_cases as cases
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-shift/v1"
LIMIT = 1 << 20


def _turn(step, actor):
    result = step.get("result", step)
    return {"actor": actor, "step": step["question"]["turn"], "action": step["reply"]["action"],
            "prompt_sha256": digest(step["question"]), "reply_sha256": digest(step["reply"]),
            **{key: result[key] for key in ("status", "reason", "source_step")}}


def _work(doc, row, scope):
    """Choose one starting *question*, never a proposed answer or a later observation."""
    edge, steps = row["boundary"], row["steps"]
    if edge["status"] == "UNLOCATED":
        return "LOCATE", None
    if edge["status"] == "SUPPORTED":
        return "KEEP", None
    if edge["status"] == "INTERRUPTED":
        need(edge["pending"]["stage"] == "conversation", "SHIFT_PENDING")
        return "RESUME", row["pending"]
    if edge["status"] == "NOT_REACHED":
        first = desk_retest.run(doc, scope=scope)["next"]["questions"][0]
        return "START", first
    # The proposed action that stopped this path did not produce an observation.
    # A retry of that same missing read, unanswered request or hold adds nothing.
    last = steps[-1]
    question = last["question"]
    if desk_agent.plan(question)[0] == last["reply"]["action"]:
        return "STOP", None
    return "RECHECK", question


def _take(doc, row, scope, saved):
    """Single-question answers, including a reviewer probe, never advance the conversation."""
    key = row["record_sha256"]
    work, question = _work(doc, row, scope)
    singles = [_turn(s, "program") for s in saved["accepted"]
               if s["stage"] == "single" and s["record_sha256"] == key]
    at = row["boundary"].get("pending")
    reviewer = saved["reviewer"]
    if at and at["stage"] == "single" and reviewer:
        need(reviewer["mode"] == "single", "SHIFT_PROBE")
        singles.append(_turn(reviewer, "reviewer"))
    previous = [_turn(s, s["actor"]) for s in row["steps"]]
    route = None
    if question:
        # Only the verified visible prefix crosses the boundary. The old session and
        # its unanswered slot (if any) remain bound to the untouched rescue receipt.
        first = coach.separate(question, [SCHEMA, scope, key, row["slots"], work])
        route = {**coach.investigate(doc, first), "from_sha256": digest(question)}
    return {"work": work, "route": route, "boundary": row["boundary"], "previous": previous,
            "singles": singles, "next_check": coach.follow_up(None, route) if route else
            row["boundary"].get("follow_up")}


def _records(inputs, source, saved):
    if saved:
        chosen = desk_reply_rescue.Interrupted(inputs, saved, saved["reviewer"] is not None).chosen
        scope = digest([SCHEMA, digest(source), digest(saved)])
    rows = []
    for i, (doc, ref) in enumerate(desk_bench.roster(source, inputs.items)):
        history = source["paths"][ref["path"]]
        events = list(desk_claims.trace(doc))
        amount = doc["steps"][0]["question"]["view"]["request"]["value"] if doc["route"] else None
        row = {**ref, "turn": history["turn"], "amount_fen": amount, "evidence": events,
               "issues": cases.issues(history, events)}
        if "change" in source and doc["route"]:
            control = source["change"]
            row["controls"] = [{"rule": policy, "status": run["status"], "reason": run["reason"],
                                "action": run["actions"][-1], "step": len(run["actions"])}
                               for policy, run in zip(control["rules"], control["rows"][ref["path"]]["runs"],
                                                      strict=True)]
        if saved:
            reached = chosen["rows"][i]
            need(all(reached[k] == v for k, v in ref.items()), "SHIFT_RECORD")
            row.update(_take(doc, reached, scope, saved))
        else:
            row.update(work="ARCHIVE" if doc["route"] else "LOCATE", route=None, boundary=None,
                       previous=[], singles=[], next_check=None)
        rows.append(row)
    return rows


def build(inputs, saved=None):
    """Use only fully reconstructed inputs and a verified rescue, if supplied."""
    if saved is None:
        need(inputs.a is inputs.b is None, "SHIFT_INPUT")
    else:
        need(inputs.pins() == saved["inputs"] and saved["schema"] == desk_rescue.SCHEMA, "SHIFT_INPUT")
    source = inputs.source or desk_review.compare(inputs.items)
    rows = _records(inputs, source, saved)
    queue, differences = cases.queue(source, rows)
    counts = cases.totals(source, rows, queue)
    interrupted = None
    if saved:
        pending = saved["pending"]
        interrupted = {"kind": saved["kind"], "answered": len(saved["accepted"]),
                       "earlier_stops": len(saved["earlier_stops"]), "stage": pending["stage"],
                       "step": pending["question"]["turn"], "slots": pending["slots"],
                       "prompt_sha256": pending["prompt_sha256"], "parent_sha256": saved["parent_sha256"],
                       "reviewer": saved["reviewer"] and saved["reviewer"]["mode"], "completed": False}
    report = {"schema": SCHEMA, "inputs": inputs.pins(), "review_sha256": digest(source),
              "rescue_sha256": digest(saved) if saved else None, "interrupted": interrupted,
              "history_sha256": source["history_sha256"], "rows": rows, "queue": queue,
              "differences": differences, "counts": counts,
              "review": bool(saved or source["review"] or any(q["attention"] for q in queue)),
              "original_review": source["review"], "scope_complete": False, "latest_verified": False,
              "issuer_verified": False, "customer_settlement_verified": False, "writes_authorized": False,
              "synthetic": True, "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(report)) <= LIMIT, "SHIFT_SIZE")
    return report


def rebuild(inputs, interrupted, saved):
    need(saved["schema"] == SCHEMA, "SHIFT_SCHEMA")
    report = build(inputs, interrupted)
    need(canonical(report) == canonical(saved), "SHIFT_CHANGED")
    return report


def dispatch_plan(report):
    """A missing answer or read is a local finding, not a dispatchable SDK return."""
    routes, gaps = [], []
    for row in report["rows"]:
        route = row["route"]
        if not route:
            continue
        ref = {"rule": "by-evidence", "branch": row["work"], "slots": row["slots"],
               "record_sha256": row["record_sha256"]}
        if route["status"] == "GAP":
            gaps.append({**ref, "reason": route["reason"]})
        else:
            routes.append((ref, route))
    return routes, gaps
