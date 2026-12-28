"""A finite, offline rehearsal compiled from the same consultation used for live turn taking."""
from copy import copy, deepcopy
import re

from . import refund_consult as consult, refund_contrast as contrast, refund_sheet as sheet, refund_trial as trial
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-refund-walk/v1"
RECORD = "runproof-refund-walk-progress/v1"
BOUNDARY = {"synthetic": True, "refund_attempts": 0, "provider_requests": 0,
            "writes_authorized": False, "issuer_verified": False}


def next_check(before):
    """One read at the fork. Neither outcome, the remaining offers nor a winning side is an input."""
    answers, seen = before["answers"], before["observations"]
    for reply in answers:
        if reply["answer"] in consult.NO_FILE:
            return {"action": None, "reason": reply["answer"].upper()}
    missing = [owner for owner, slot in consult.ROLES.items() if slot not in before["received"]]
    if any(sum(item["to"] == owner for item in answers) >= consult.MAX_ASKS for owner in missing):
        return {"action": None, "reason": "ASK_LIMIT"}
    if missing:
        return {"action": "ask_" + missing[0], "reason": "MISSING_ORIGINAL"}
    if "state" in seen:
        state = seen["state"]["snapshot"]
        if not state or state["transaction"] == "unknown":
            return {"action": None, "reason": "NO_STATE"}
        if any(state[k] != before["request"][k] for k in ("id", "target")):
            return {"action": None, "reason": "OTHER_STATE"}
    if "receipts" in seen and seen["receipts"]["rows"] is None:
        return {"action": None, "reason": "NO_RECEIPTS"}
    for read in consult.READ:
        if read not in seen:
            return {"action": read, "reason": read.upper() + "_NOT_READ"}
    return {"action": None, "reason": "READS_DONE"}


def branch(run, action):
    """Fork only the mutable history. Each accepted delivery produces a new immutable Relay."""
    child = copy(run)
    child.steps = run.steps.copy()
    child.contacts = run.contacts.copy()
    child.inquiry = deepcopy(run.inquiry)
    child.choose(action)
    return child


class Walk:
    """Keep what the participant can see separate from what each hidden source would return."""

    def __init__(self, nonce):
        need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "WALK_ID")
        self.nonce = nonce
        self.roots, self.nodes, self.stops = [], [], []
        self.questions, self.groups, self.ends, self.possible = [], {}, {}, {}
        self.exercises = {}

    def add(self, row, condition, problem):
        label = row["cell"], condition
        need(label not in self.exercises, "REPEATED_EXERCISE")
        seed = digest([self.nonce, "exercise", label])[:32]
        self.exercises[label] = problem, seed
        run = consult.Consultation(problem, seed, participant="interactive")
        need(run.original["turn"] == row["turn"], "WRONG_REQUEST")
        self.roots.append({"cell": row["cell"], "condition": condition, "start": self._node(run, None)})

    def _stop(self, outcome):
        key = digest(outcome)
        if key not in self.ends:
            self.stops.append(outcome)
            self.ends[key] = -len(self.stops)
        return self.ends[key]

    def _question(self, signature, prompt):
        if signature not in self.groups:
            need(trial.signature(prompt) == signature, "CHANGED_VIEW")
            self.groups[signature] = len(self.questions)
            self.questions.append(prompt)
        return self.groups[signature]

    def _node(self, run, history):
        if run.outcome:
            return self._stop(run.outcome)
        # The external policy is stateless. Two identical current views get one detached question.
        signature = trial.signature(run.prompt())
        if signature not in self.groups:
            session = digest([self.nonce, "prompt", signature])[:32]
            self._question(signature, contrast.pending(run, session))
        group = self.groups[signature]
        # The user may remember earlier choices. Only compare identical *ordered* visible histories.
        prefix = digest([history, signature])
        self.possible.setdefault(prefix, set()).add(run.original["decision"])
        index = len(self.nodes)
        node = {"q": group, "prefix": prefix}
        self.nodes.append(node)
        node["go"] = [self._node(branch(run, action), [prefix, action]) for action in consult.ACTIONS]
        return index

    def extend(self, part):
        """Append a private cell in source order. Preserve the serial numbering of shared questions and stops."""
        need(part.nonce == self.nonce, "WALK_ID")
        need(self.exercises.keys().isdisjoint(part.exercises), "REPEATED_EXERCISE")
        self.exercises.update(part.exercises)
        questions = {i: self._question(signature, part.questions[i]) for signature, i in part.groups.items()}
        stops = {-i: self._stop(outcome) for i, outcome in enumerate(part.stops, 1)}
        for prefix, decisions in part.possible.items():
            self.possible.setdefault(prefix, set()).update(decisions)
        start = len(self.nodes)
        for node in part.nodes:
            edges = [start + i if i >= 0 else stops[i] for i in node["go"]]
            self.nodes.append({**node, "q": questions[node["q"]], "go": edges})
        self.roots.extend({**row, "start": start + row["start"]} for row in part.roots)

    def paper(self):
        # Order by an exercise-specific pseudonym, not by the host's actual case or answer.
        paper = {"schema": sheet.PAPER, "questions": sorted(self.questions, key=lambda p: p["session"])}
        sheet.check_questions(paper)
        return paper

    def graph(self, replies):
        paper = self.paper()
        choices = {p["session"]: a for p, a in zip(paper["questions"], sheet.actions(paper, replies), strict=True)}
        questions = [{"id": p["session"], "view": contrast.visible(p["view"]), "advice": choices[p["session"]]}
                     for p in self.questions]
        nodes = [{"q": n["q"], "go": n["go"], "possible": sorted(self.possible[n["prefix"]])}
                 for n in self.nodes]
        # Start with the missing event log. Its first delivery is always unrelated.
        roots = sorted(self.roots, key=lambda r: (r["condition"] != 6,
                                                  r["condition"] == 6 and r["cell"].endswith("-follow"),
                                                  digest([self.nonce, r])))
        return {"actions": list(consult.ACTIONS), "questions": questions, "roots": roots,
                "nodes": nodes, "stops": self.stops}

    def replay(self, graph, pin, saved):
        """Re-run just the received choices from the actual originals. Do not trust the page's verdict."""
        fields(saved, "schema", "walk_sha256", "round", "steps", "pending", "outcome")
        need(saved["schema"] == RECORD and saved["walk_sha256"] == pin, "WRONG_WALK")
        index, steps = saved["round"], saved["steps"]
        need(type(index) is int and 1 <= index <= len(graph["roots"]), "UNKNOWN_ROUND")
        need(type(steps) is list and len(steps) <= consult.MAX_STEPS, "STEP_LIMIT")
        root = graph["roots"][index - 1]
        problem, seed = self.exercises[root["cell"], root["condition"]]
        run = consult.Consultation(problem, seed, participant="interactive")
        node = root["start"]
        for entry in steps:
            need(node >= 0 and not run.outcome, "EXTRA_STEP")
            fields(entry, "id", "position", "action", "source")
            need(type(entry["position"]) is int and entry["position"] == node, "WRONG_POSITION")
            group = graph["nodes"][node]["q"]
            question = graph["questions"][group]
            need(trial.signature(run.prompt()) == trial.signature(self.questions[group])
                 and entry["id"] == question["id"], "STALE_STEP")
            need(entry["source"] in ("manual", "advisor"), "UNKNOWN_SOURCE")
            action = entry["action"]
            if entry["source"] == "advisor":
                need(action == question["advice"], "WRONG_ADVICE")
            run.choose(action)
            node = graph["nodes"][node]["go"][consult.ACTIONS.index(action)]
        pending = None
        if run.outcome is None:
            need(node >= 0, "EARLY_STOP")
            group = graph["nodes"][node]["q"]
            need(trial.signature(run.prompt()) == trial.signature(self.questions[group]), "STALE_TURN")
            pending = graph["questions"][group]["id"]
        else:
            need(node < 0 and graph["stops"][-1 - node] == run.outcome, "WRONG_RESULT")
        need(saved["pending"] == pending and canonical(saved["outcome"]) == canonical(run.outcome), "WALK_RESULT")
        return root, run
