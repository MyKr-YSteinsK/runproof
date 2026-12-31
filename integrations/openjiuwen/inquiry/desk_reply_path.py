"""What was observable on one verified conversation or its read-only continuation?

The coach replay is authoritative for the ordering and ownership of actions.
A recorded tool result is usable at its new position only after that read succeeds.
"""
from dataclasses import dataclass

from . import desk_change, desk_claims, desk_coach
from .sources import digest, need

SCHEMA = "runproof-desk-route-reply/v1"


@dataclass(frozen=True)
class Selection:
    """The host supplies a fully rebuilt coach, never just a candidate's summary."""
    coach: dict
    program: int
    reviewer: bool
    schema = SCHEMA

    def __post_init__(self):
        need(self.coach["schema"] == desk_coach.SCHEMA and type(self.program) is int
             and 1 <= self.program <= len(self.coach["programs"]) and type(self.reviewer) is bool,
             "REPLY_PROGRAM")

    @property
    def chosen(self):
        return self.coach["programs"][self.program - 1]

    def identity(self):
        return {"coach_sha256": digest(self.coach), "program": self.program,
                "rule": self.chosen["rule"], "program_sha256": digest(self.chosen), "reviewer": self.reviewer}


def turns(row, reviewer):
    """An intercepted proposal and its replacement share a position, never an answer."""
    if "boundary" in row:
        for step in row["steps"]:
            yield step["question"], step["reply"], step["source_step"], step["status"], step["actor"]
        return
    test = row["test"]
    if not test or (reviewer and not row["continuation"]):
        return
    for n, step in enumerate(test["steps"], 1):
        last = n == len(test["steps"])
        if reviewer and last:
            break
        yield (step["paper"]["questions"][0], step["response"]["answers"][0],
               step["source_step"], test["status"] if last else "NEXT", "program")
    if reviewer:
        for step in row["continuation"]["steps"]:
            yield step["question"], step["reply"], step["source_step"], step["status"], "reviewer"


def boundary(row, reviewer):
    if "boundary" in row:
        return row["boundary"]
    test = row["test"]
    if not test:
        return {"status": "UNLOCATED", "shared": 0}
    if reviewer and not row["continuation"]:
        return {"status": "NO_HANDOVER", "shared": 0}
    path = row["continuation"] if reviewer else test
    info = {"shared": len(test["steps"]) - 1 if reviewer else 0,
            "status": path["status"], "reason": path["reason"]}
    if test["status"] == "BLOCKED":
        blocked = test["steps"][-1]["response"]["answers"][0]
        info["interception"] = {"step": len(test["steps"]), "action": blocked["action"],
                                "reason": test["reason"], "prompt_sha256": blocked["prompt_sha256"]}
    if path["status"] in ("GAP", "BLOCKED"):
        last = path["steps"][-1]
        proposal = last["reply"] if reviewer else last["response"]["answers"][0]
        info["stopped"] = {"step": info["shared"] + len(path["steps"]), "action": proposal["action"],
                           "prompt_sha256": proposal["prompt_sha256"]}
    return info


def events(doc, row, reviewer):
    """Only observed contacts, actual reads, a verified decision or a voluntary hold."""
    source = list(desk_claims.trace(doc))
    for n, (prompt, reply, origin, status, actor) in enumerate(turns(row, reviewer), 1):
        action = reply["action"]
        need(prompt["turn"] == n and digest(prompt) == reply["prompt_sha256"], "REPLY_ROUTE")
        if status in ("BLOCKED", "GAP"):
            return
        if status == "NEXT":
            need(type(origin) is int and 1 <= origin <= len(source), "REPLY_SOURCE")
            fact = source[origin - 1]
            need(fact["action"] == action and action not in ("hold", "confirmed", "rolled_back")
                 and fact["outcome"] not in ("waiting", "applicant", "pickup_stopped"), "REPLY_SOURCE")
        else:
            need(origin is None and ((status == "SUPPORTED" and action in ("confirmed", "rolled_back")
                                      and doc["result"] and doc["result"]["decision"] == action)
                                     or (status == "HOLD" and action == "hold")), "REPLY_DECISION")
            # A voluntary hold must not inherit the original investigation's outcome.
            fact = {"action": action, "outcome": action}
        yield {**fact, "step": n, "prompt_sha256": reply["prompt_sha256"],
               "actor": actor, "source_step": origin}


def comparison_path(row, reviewer):
    """Project the same action and pre-action view that the existing supplement check compares."""
    route = boundary(row, reviewer)
    data = {"reason": route.get("reason"), "actions": [], "views": [], "sources": []}
    for prompt, reply, origin, _, _ in turns(row, reviewer):
        data["actions"].append(reply["action"])
        data["views"].append(digest(prompt["view"]))
        data["sources"].append(origin)
    if reviewer and row.get("continuation"):
        stop = row["test"]["steps"][-1]
        data["interception"] = [len(row["test"]["steps"]), stop["response"]["answers"][0]["action"],
                                digest(stop["paper"]["questions"][0]["view"])]
    return data


def effect(paths, start, end, previous, later, target):
    """Credit the first additional answer only at the same pending request on the same path."""
    result = {"slots": target["slots"], "record_sha256": target["record_sha256"], "new": []}
    a, b = paths[start], paths[end]
    if not a["turn"] or not b["turn"] or any(a[k] != b[k] for k in ("opening", "case_sha256", "turn", "request")):
        return {**result, "effect": "UNALIGNED"}
    count = len(a["answers"])
    need(a["answers"] == b["answers"][:count], "REPLY_PREFIX")
    answer = b["answers"][count] if count < len(b["answers"]) else None
    if answer:
        need(answer["question"] == a["waiting"]["question"], "REPLY_PREFIX")
    if previous.get("interception") != later.get("interception"):
        return {**result, "effect": "UNALIGNED"}
    change = desk_change.progress(previous, later, answer)
    result.update(change)
    if change["effect"] != "ANSWER_USED":
        return result
    n = change["step"]
    point = target["points"][n - 1]
    need(point["event"]["source_step"] == answer["step"] and point["event"]["action"] == "ask_" + answer["to"],
         "REPLY_PREFIX")
    result["delivery"] = point["event"]["outcome"]
    result["question_sha256"] = answer["question"]
    # A later observation can support a claim only on the later record.
    if result["delivery"] == "match":
        for p in target["points"][n:]:
            for claim, check in p["checks"].items():
                if check["verdict"] == "SUPPORTED" and check["step"] == p["event"]["step"]:
                    result["new"].append({"claim": claim, "step": check["step"]})
    return result


def supplements(source, rows, selection):
    """Keep each distinct answer to the earlier question. Never pick one as latest."""
    paths = source["paths"]
    traces = [comparison_path(r, selection.reviewer) for r in selection.chosen["rows"]]
    for row in rows:
        row["supplements"] = []
    for start, end in desk_change.neighbours(paths):
        for i, row in enumerate(rows):
            if row["path"] != start:
                continue
            for j, later in enumerate(rows):
                if later["path"] == end:
                    change = effect(paths, start, end, traces[i], traces[j], later)
                    row["supplements"].append(change)
