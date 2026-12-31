"""Pause a verified full run before one answer and measure the work left for the next agent.

These are hypothetical forks. Neither one produces an interruption receipt or changes
the original participant's record. The reviewer only receives a public question.
"""
from . import desk_coach as coach, desk_context, desk_reply, desk_reply_path, refund_consult as consult
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-handover-drill/v1"
LIMIT = 128 << 10


def branch(doc, question, role, program, at):
    # Two slots may contain byte-identical handoffs. Bind both sessions to the
    # selected position without using an answer or any future step as a seed.
    first = coach.separate(question, [SCHEMA, role, program, at])
    return {**coach.investigate(doc, first), "from_sha256": digest(question)}


def cost(route):
    """Count proposals, including a request that had no answer. Do not count retries as payments."""
    actions = [s["reply"]["action"] for s in route["steps"]]
    return {"steps": len(actions), "requests": sum(a in consult.ASK for a in actions),
            "reads": sum(a in consult.READ for a in actions)}


def comparison(prefix, resume, restart):
    # Both paths are bound to one verified record. Match the original positions with
    # multiplicity, so that two requests to the same holder remain two observations.
    def sources(steps):
        return sorted((s["source_step"], s["reply"]["action"]) for s in steps if s["status"] == "NEXT")

    same = (resume["status"] == restart["status"] == "SUPPORTED"
            and resume["steps"][-1]["reply"]["action"] == restart["steps"][-1]["reply"]["action"]
            and sources(prefix + resume["steps"]) == sources(restart["steps"]))
    after, fresh = cost(resume), cost(restart)
    return {"resume": after, "restart": fresh, "same_verified_basis": same,
            "avoided": {key: fresh[key] - after[key] for key in fresh} if same else None}


def points(doc, prefix, route, step):
    """Use exactly the same evidence and six customer claim checks as the reply desk."""
    steps = [dict(s, actor="program") for s in prefix]
    steps.extend(dict(s, actor="reviewer") for s in route["steps"])
    trace = desk_reply_path.events(doc, {"boundary": {}, "steps": steps}, True)
    evidence = [point for _, point in desk_reply.prefixes(doc, SCHEMA, 1, trace=trace)]
    need(len(evidence) == len(steps) - int(route["status"] in ("GAP", "BLOCKED"))
         and len(prefix) == step - 1, "DRILL_POSITION")
    return evidence


def build(source, items, program, at):
    """The caller has rebuilt the coach, including the participant's original answers."""
    target = desk_context.select(source, items, program, at)
    doc, ref = target.doc, target.ref
    row = next(r for r in source["programs"][program - 1]["rows"] if at[0] in r["slots"])
    test = row["test"]
    prompt = target.prefix[-1]["prompt"]
    prefix = [{"question": s["prompt"], "reply": s["reply"], "status": "NEXT",
               "source_step": s["source_step"]} for s in target.prefix[:-1]]
    resume = branch(doc, prompt, "resume", program, at)
    restart = branch(doc, target.prefix[0]["prompt"], "restart", program, at)
    need(resume["steps"][0]["question"]["session"] != restart["steps"][0]["question"]["session"],
         "DRILL_SESSION")
    # The actual completion is for comparison only, never an input to either reviewer.
    original = {"status": test["status"], "reason": test["reason"], "steps": len(test["steps"]),
                "last": test["steps"][-1]["response"]["answers"][0]["action"]}
    report = {"schema": SCHEMA, "simulated": True, "target": ref, "original": original,
              "handoff_sha256": items[at[0] - 1].handoff_sha256,
              "resume": resume, "restart": restart, "comparison": comparison(prefix, resume, restart),
              "before": coach.next_check(prompt["view"], None, None, None),
              "after": coach.follow_up(None, resume), "points": points(doc, prefix, resume, target.step),
              "review": source["review"] or resume["status"] != "SUPPORTED" or restart["status"] != "SUPPORTED",
              "issuer_verified": False, "writes_authorized": False, "settlement_verified": False,
              "synthetic": True, "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(report)) <= LIMIT, "DRILL_LIMIT")
    return report


def rebuild(source, items, saved):
    need(saved["schema"] == SCHEMA and saved["simulated"] is True, "DRILL_SCHEMA")
    ref = saved["target"]
    report = build(source, items, ref["program"], ref["at"])
    need(canonical(report) == canonical(saved), "DRILL_CHANGED")
    return report
