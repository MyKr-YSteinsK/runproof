"""Recover a prefix of an actual public conversation. A reviewer never completes the original."""
from dataclasses import dataclass

from . import desk_agent, desk_bench as bench, desk_coach as coach, desk_intake, desk_probe as probe
from . import desk_review as review, refund_consult as consult, refund_sheet as sheet
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-desk-interruption/v1"
LIMIT = 8 << 20
MAX_QUESTIONS = review.LIMIT * (2 * consult.MAX_STEPS + 1)


@dataclass(frozen=True)
class Inputs:
    """Each handoff, review and control has already been verified against its own originals."""
    items: list
    source: dict | None = None
    a: dict | None = None
    b: dict | None = None

    @property
    def kind(self):
        if self.source is None:
            return "retest"
        return "coach" if self.b is not None else "bench"

    def pins(self):
        return {"entries": [item.handoff_sha256 for item in self.items],
                "review": digest(self.source) if self.source is not None else None,
                "a": digest(self.a) if self.a is not None else None,
                "b": digest(self.b) if self.b is not None else None}


class Pending(Exception):
    """Internal stop at the first prompt for which no answer was received."""


def observation(record, number):
    """The return from one reached read, without other facts in the original session."""
    action = record["steps"][number - 1]["reply"]["action"]
    after = record["steps"][number]["question"]["view"]
    value = after["answers"][-1] if action.startswith("ask_") else after["observations"][action]
    return {"action": action, "value": value}


def replay(inputs, nonce, lab, respond, progress):
    """Use the original programs to determine which question could actually come next."""
    if inputs.kind == "coach":
        fields(lab, "round", "examples", "answers", "sha256")
        origin, paper = probe.build(inputs.source, inputs.items, inputs.a, inputs.b, lab["round"],
                                    examples=lab["examples"], response=lab["answers"])
        need(digest(origin) == lab["sha256"], "RESCUE_LAB")
        coach.build(inputs.source, inputs.items, origin, paper, lab["answers"], nonce, [coach.EXTERNAL],
                    progress, respond=respond)
    elif inputs.kind == "bench":
        need(lab is None, "RESCUE_LAB")

        def collect(record, scope, slot):
            return coach.live(record, scope, respond, progress)

        bench.assemble(inputs.source, inputs.items, rule=None, progress=progress,
                       before=inputs.a, round_id=nonce, collect=collect)
    else:
        need(nonce is None and lab is None and inputs.a is inputs.b is None, "RESCUE_INPUTS")
        item, = inputs.items
        progress["slot"] = 1
        coach.live(item.record, None, respond, progress)
    raise ValueError("RESCUE_ALREADY_COMPLETE")


def interrupted(inputs, nonce, lab, pairs, pending):
    """Require the exact sent prompt and every preceding reply, including other sessions."""
    need(len(pairs) < MAX_QUESTIONS, "RESCUE_LENGTH")
    if inputs.source is not None:
        need(type(nonce) is str and probe.ROUND.fullmatch(nonce), "RESCUE_ROUND")
        slots = {entry["slots"][0]: entry["slots"] for _, entry in bench.roster(inputs.source, inputs.items)}
        original = inputs.source.get("original_review", inputs.source["review"])
    else:
        slots = {1: [1]}
        original = desk_intake.needs_review(inputs.items[0].record)
    progress, accepted = {}, []

    def respond(question):
        slot = progress["slot"]
        doc = inputs.items[slot - 1].record
        point = {"slots": slots[slot], "stage": progress["stage"], "record_sha256": digest(doc),
                 "question": question, "prompt_sha256": digest(question)}
        if len(accepted) == len(pairs):
            need(canonical(question) == canonical(pending), "RESCUE_PENDING")
            raise Pending(point)
        sent, reply = pairs[len(accepted)]
        need(canonical(question) == canonical(sent), "RESCUE_QUESTION")
        # The caller checks the reply before advancing to another question.
        accepted.append({**point, "reply": reply, "reply_sha256": digest(reply)})
        return reply

    try:
        replay(inputs, nonce, lab, respond, progress)
    except Pending as gap:
        point, = gap.args
    for event in accepted:
        doc = inputs.items[event["slots"][0] - 1].record
        event["result"] = probe.rule(doc, event["question"]["view"], event["reply"]["action"])
    # Count one stop per actual conversation. An isolated suggestion never advances the case.
    stops = []
    for i, event in enumerate(accepted):
        outcome = event["result"]
        if event["stage"] == "conversation" and outcome["status"] in ("BLOCKED", "GAP", "HOLD"):
            note = coach.next_check(event["question"]["view"], outcome["action"], outcome["status"], outcome["reason"])
            stops.append({"index": i, "follow_up": note})
    report = {"schema": SCHEMA, "kind": inputs.kind, "inputs": inputs.pins(), "round": nonce, "lab": lab,
              "accepted": accepted, "pending": point, "earlier_stops": stops,
              "original_review": original, "original_complete": False,
              "review": True, "parent_sha256": None, "reviewer": None,
              "synthetic": True, "issuer_verified": False, "writes_authorized": False,
              "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(report)) <= LIMIT, "RESCUE_SIZE")
    return report


def take_over(inputs, report):
    """A new session sees the unanswered question. A single-question probe stays a single answer."""
    need(report["reviewer"] is None, "RESCUE_ALREADY_REVIEWED")
    pin = digest(report)
    pending = report["pending"]
    doc = inputs.items[pending["slots"][0] - 1].record
    first = coach.separate(pending["question"], [SCHEMA, pin])
    if pending["stage"] == "single":
        action, _ = desk_agent.plan(first)
        reviewer = {"mode": "single", "question": first, "reply": sheet.propose(first, action),
                    "result": probe.rule(doc, first["view"], action)}
    else:
        branch = coach.investigate(doc, first)
        reviewer = {"mode": "conversation", "route": branch, "follow_up": coach.follow_up(None, branch)}
    result = {**report, "reviewer": reviewer, "parent_sha256": pin}
    need(len(canonical(result)) <= LIMIT, "RESCUE_SIZE")
    return result


def verify(inputs, saved):
    need(saved["schema"] == SCHEMA and saved["kind"] == inputs.kind, "RESCUE_SCHEMA")
    need(type(saved["accepted"]) is list and len(saved["accepted"]) < MAX_QUESTIONS, "RESCUE_LENGTH")
    pairs = [(entry["question"], entry["reply"]) for entry in saved["accepted"]]
    report = interrupted(inputs, saved["round"], saved["lab"], pairs, saved["pending"]["question"])
    if saved["reviewer"] is not None:
        report = take_over(inputs, report)
    need(canonical(saved) == canonical(report), "RESCUE_CHANGED")
    return report
