"""Project actual, checked exchanges into an as-of reply exercise. No participant is called."""
from dataclasses import dataclass
from functools import cached_property

from . import desk_bench, desk_coach, desk_rescue, desk_review
from .sources import digest, need

SCHEMA = "runproof-desk-rescue-reply/v1"


def _turn(entry, actor):
    result = entry.get("result", entry)
    return {"question": entry["question"], "reply": entry["reply"], "actor": actor,
            **{k: result[k] for k in ("source_step", "status", "reason")}}


def _project(row, doc, accepted, pending, reviewer):
    """Keep a stopped proposal in the evidence, never in the set of observed answers."""
    steps = [_turn(e, "program") for e in accepted if e["stage"] == "conversation"]
    singles = len(accepted) - len(steps)
    edge = {"shared": 0, "singles": singles}
    if pending:
        edge["pending"] = {"step": pending["question"]["turn"], "prompt_sha256": pending["prompt_sha256"],
                           "stage": pending["stage"]}
        if pending["stage"] == "conversation":
            need(len(steps) + 1 == pending["question"]["turn"]
                 and all(s["status"] == "NEXT" for s in steps), "REPLY_ROUTE")
            if reviewer:
                edge["shared"] = len(steps)
                steps.extend(_turn(s, "reviewer") for s in reviewer["route"]["steps"])
            edge["pending"]["follow_up"] = desk_coach.next_check(pending["question"]["view"], None, None, None)
    if pending and pending["stage"] == "conversation" and not reviewer:
        edge.update(status="INTERRUPTED", reason="UNANSWERED")
    elif not steps:
        edge["status"] = "NOT_REACHED" if doc["route"] else "UNLOCATED"
    else:
        last = steps[-1]
        status = last["status"]
        need(status in ("SUPPORTED", "GAP", "HOLD", "BLOCKED"), "REPLY_ROUTE")
        edge.update(status=status, reason=last["reason"])
        if status != "SUPPORTED":
            edge["follow_up"] = desk_coach.next_check(last["question"]["view"], last["reply"]["action"],
                                                      status, last["reason"])
        if status in ("GAP", "BLOCKED"):
            reply = last["reply"]
            edge["stopped"] = {"step": len(steps), "action": reply["action"],
                               "actor": last["actor"], "prompt_sha256": reply["prompt_sha256"]}
            if status == "BLOCKED":
                edge["interception"] = {**edge["stopped"], "reason": last["reason"]}
    for step in steps:
        if step["source_step"] is not None:
            step["observed"] = desk_rescue.observation(doc, step["source_step"])
    return {**row, "turn": doc["route"] and doc["route"]["turn"], "boundary": edge, "steps": steps,
            "pending": pending and pending["question"]}


@dataclass(frozen=True)
class Interrupted:
    """Only construct after desk_rescue.verify or a checked desk-rescue receive."""
    inputs: desk_rescue.Inputs
    saved: dict
    reviewer: bool
    schema = SCHEMA

    def __post_init__(self):
        need(self.saved["schema"] == desk_rescue.SCHEMA and self.inputs.pins() == self.saved["inputs"]
             and type(self.reviewer) is bool, "REPLY_ROUTE")
        need(not self.reviewer or self.saved["reviewer"] is not None, "REPLY_NO_REVIEWER")

    @cached_property
    def chosen(self):
        # Exact copies share a conversation. Neither a masked request ID nor an amount identifies one.
        source = self.inputs.source or desk_review.compare(self.inputs.items)
        rows = []
        for doc, entry in desk_bench.roster(source, self.inputs.items):
            key = entry["record_sha256"]
            accepted = [e for e in self.saved["accepted"] if e["record_sha256"] == key]
            pending = self.saved["pending"]
            pending = pending if pending["record_sha256"] == key else None
            need(all(e["slots"] == entry["slots"] for e in accepted)
                 and (not pending or pending["slots"] == entry["slots"]), "REPLY_ROUTE")
            rows.append(_project(entry, doc, accepted, pending,
                                 self.saved["reviewer"] if self.reviewer else None))
        return {"rule": "interrupted", "rows": rows}

    def identity(self):
        pending = self.saved["pending"]
        return {"rescue_sha256": digest(self.saved), "parent_sha256": self.saved["parent_sha256"],
                "kind": self.saved["kind"], "slots": pending["slots"], "stage": pending["stage"],
                "turn": pending["question"]["turn"], "has_reviewer": self.saved["reviewer"] is not None,
                "program_sha256": digest(self.chosen), "rule": self.chosen["rule"], "reviewer": self.reviewer}
