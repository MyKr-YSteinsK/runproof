"""Compare checked projections on the same refund cases. The host keeps all identities and choices."""
from collections import Counter
from dataclasses import dataclass

from . import refund_contrast as contrast, refund_trial as trial
from .sources import DECISIONS, digest, need

SCHEMA = "runproof-refund-versions/v1"
SIDES = ("left", "right")


@dataclass(frozen=True)
class Side:
    """One already reconstructed trial, optionally continued through checked rounds."""
    initial: dict
    current: dict
    views: dict
    evidence: dict

    @classmethod
    def checked(cls, initial, paper, supplement=None):
        """Keep question numbers local to each sheet, including every equivalent question."""
        current = supplement.record() if supplement else initial
        views, evidence = {}, {}
        papers = [paper] + ([q for q, _ in supplement.exchanges] if supplement else [])
        for index, sheet in enumerate(papers):
            for n, prompt in enumerate(sheet["questions"], 1):
                key = trial.signature(prompt)
                location = evidence.setdefault(key, {"round": index, "numbers": []})
                need(location["round"] == index, "REPEATED_QUESTION")
                location["numbers"].append(n)
                views.setdefault(key, contrast.visible(prompt["view"]))
        return cls(initial, current, views, evidence)

    def header(self):
        meta = self.current
        if self.initial is meta:
            state = "CONFLICT" if meta["summary"]["conflicts"] else (
                "WAITING" if meta["summary"]["unseen"] else "FINISHED")
        else:
            state = meta["state"]
        return {"schema": meta["schema"], "sha256": digest(meta), "state": state,
                "rule": meta.get("compare_with"), "example": self.initial["example"],
                "practice": meta.get("practice", False), "every_step": meta["every_step"],
                "rounds": len(meta.get("rounds", [])), "questions_sha256": self.initial["questions_sha256"],
                "replies_sha256": self.initial["replies_sha256"]}

    def choices(self):
        if self.initial["summary"]["conflicts"]:
            return None
        return {k: next(iter(row["answers"])) for k, row in self.initial["groups"].items()}


def _reference(entry):
    # Two hosts follow different read policies with the same two opportunities per contact.
    # A known original decision is not available when this exercise cannot supply both files.
    a = entry["routes"][trial.REFERENCE]
    b = entry["routes"]["fixed-two-pass"]
    target = entry["original"] if a["complete"] else "hold"
    need(a["complete"] == b["complete"] and a["result"]["decision"] == b["result"]["decision"] == target,
         "CONTROL_DISAGREEMENT")
    return {"complete": a["complete"], "decision": target}


def _route(candidate):
    if candidate is None:
        return None
    steps, outcome = candidate["steps"], candidate["result"]
    need(not outcome or steps and outcome["action"] == steps[-1]["action"], "WRONG_TERMINAL_ACTION")
    return {"steps": steps, "result": outcome, "pending": candidate["unseen"],
            "complete": candidate["complete"], "reads": candidate["observed"]["reads"],
            "retry_at": len(steps) if outcome and outcome["reason"] == "RETRY_FORBIDDEN" else None}


def _first(left, right):
    """On a common prefix the public question and reply to the same action must still agree."""
    if not left or not right:
        return None
    for n, (a, b) in enumerate(zip(left["steps"], right["steps"]), 1):
        need(a["group"] == b["group"], "DIFFERENT_INPUTS")
        if a["action"] != b["action"]:
            return n
        need(a["arrival"] == b["arrival"], "DIFFERENT_DELIVERIES")
    if left["result"] and right["result"]:
        need(left["steps"] == right["steps"] and left["result"] == right["result"], "DIFFERENT_OUTCOME")
    return None


def _pair(earlier, later, left, right):
    origin = earlier["origin"]
    need(all(x["origin"] == origin and x["original"] == earlier["original"] for x in (later, left, right)),
         "DIFFERENT_CONDITIONS")
    control = _reference(earlier)
    need(control == _reference(later), "DIFFERENT_CONTROLS")
    a, b = _route(left["candidate"]), _route(right["candidate"])
    first = _first(a, b)
    retry = [name for name, value in zip(SIDES, (a, b)) if value and value["retry_at"]]
    blocked = [name for name, value in zip(SIDES, (a, b)) if value and value["result"] and
               value["result"]["reason"] not in ("AGENT_STOPPED", "EVIDENCE_MATCHED", "RETRY_FORBIDDEN")]
    ready = bool(a and b and a["result"] and b["result"])
    return {"origin": origin, "original": earlier["original"], "control": control,
            "left": a, "right": b, "first_change": first, "retry": retry, "other_blocked": blocked,
            "later_retry": bool(first and any(v and (v["retry_at"] or 0) > first for v in (a, b))),
            "paired": ready,
            "different_decision": a["result"]["decision"] != b["result"]["decision"] if ready else None,
            "different_reason": a["result"]["reason"] != b["result"]["reason"] if ready else None}


def compare(left, right):
    a, b = left.initial, right.initial
    need(a["sources"] == b["sources"] and a["full"] == b["full"], "DIFFERENT_SCOPE")
    need(1 <= len(a["cases"]) == len(b["cases"]) <= 144, "CONDITION_COUNT")
    rows = [_pair(*items) for items in zip(a["cases"], b["cases"], left.current["cases"],
                                          right.current["cases"], strict=True)]
    need(len({digest(c["origin"]) for c in rows}) == len(rows), "DUPLICATE_CONDITION")
    sides = {"left": left.header(), "right": right.header()}
    counts = Counter(conditions=len(rows), paired=0, changed_step=0, changed_decision=0, changed_reason=0,
                     same_decision_changed_steps=0, retry=0, later_retry=0, both_retry=0, other_blocked=0,
                     limited=0, needs_review=0)
    for row in rows:
        counts["paired"] += row["paired"]
        counts["changed_step"] += row["first_change"] is not None
        counts["changed_decision"] += row["different_decision"] is True
        counts["changed_reason"] += row["different_reason"] is True
        counts["same_decision_changed_steps"] += bool(row["first_change"] and row["different_decision"] is False)
        counts["retry"] += bool(row["retry"])
        counts["both_retry"] += len(row["retry"]) == 2
        counts["later_retry"] += row["later_retry"]
        counts["other_blocked"] += bool(row["other_blocked"])
        counts["limited"] += row["original"] != row["control"]["decision"]
        counts["needs_review"] += not row["paired"] or any(row[k]["result"]["review"] for k in SIDES)
    choices = left.choices(), right.choices()
    if "CONFLICT" in (sides[k]["state"] for k in SIDES):
        status = "CONFLICT"
    elif counts["paired"] != len(rows):
        status = "WAITING"
    elif any(row[k]["result"]["action"] not in DECISIONS for row in rows for k in SIDES):
        status = "NOT_ALL_PROPOSALS"
    else:
        status = "COMPLETE"
    return {"schema": SCHEMA, "sources": a["sources"], "full": a["full"], "sides": sides, "state": status,
            "same_record": sides["left"]["sha256"] == sides["right"]["sha256"],
            "same_paper": a["questions_sha256"] == b["questions_sha256"],
            "same_initial_bytes": a["replies_sha256"] == b["replies_sha256"],
            "same_initial_choices": None if None in choices else choices[0] == choices[1],
            "rows": rows, "summary": dict(counts), "synthetic": True, "issuer_verified": False,
            "writes_authorized": False, "provider_requests": 0, "refund_attempts": 0}
