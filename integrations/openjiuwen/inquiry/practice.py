"""Replayable choices on the original paired inquiry study. No new model or write authority."""
from collections import Counter
from dataclasses import dataclass
import re

from . import bridge, comparison, policy, ticket
from .sources import DECISIONS, READS, canonical, digest, fields, need

ROUTE = "runproof-inquiry-route/v1"
PROMPT = "runproof-inquiry-turn/v1"
PRIVATE = "runproof-inquiry-private/v1"
SCRIPT = "runproof-inquiry-script/v1"


@dataclass(frozen=True)
class Condition:
    number: int
    row: dict
    source: dict
    controls: dict

    def start(self, actions=()):
        trial = policy.Inquiry(self.source)
        for action in actions:
            trial.take(action)
        return trial

    def header(self):
        return {"schema": ROUTE, "archive_sha256": comparison.ARCHIVE_PINS[True], "trial": self.number,
                "source_sha256": self.row["source_sha256"], "request": self.source["request"]}

    def outcome(self, trial):
        # These are the operator's choices, never an SDK or model report.
        need(trial.proposal in DECISIONS, "PROPOSAL_REQUIRED")
        result = {"proposal": trial.proposal,
                  "assessment": policy.decide(self.source, trial.seen, trial.proposal)}
        report = {**result, "steps": trial.steps, "request": self.source["request"]}
        return {**result, "handoff": ticket.handoff(report), "score": comparison.score(self.row, report),
                "expected": self.row["expected"], "missed": [k for k in self.row["required"] if k not in trial.seen]}

    def route(self, actions):
        trial = self.start(actions)
        return {**self.header(), "steps": trial.steps, **self.outcome(trial)}


def _scripted(src):
    trial = policy.Inquiry(src)
    while trial.proposal is None:
        trial.take(bridge.scripted(trial.view())[0])
    return trial.report(policy.FIXTURE)


def study():
    archive, reviewed = comparison.archived(True)
    spec = comparison.protocol(True)
    rows = spec["trials"]
    count = len(comparison.GOLD)
    need(len(rows) == 2 * count == 44 and reviewed["evidence_sha256"] == comparison.ARCHIVE_PINS[True],
         "STUDY_INCOMPLETE")
    group = []
    response_ids = set()
    for i, row in enumerate(rows[:count]):
        src, original = comparison.reconstruct(row, archive["cases"][i], response_ids)
        sibling, indexed = comparison.reconstruct(rows[i + count], archive["cases"][i + count], response_ids)
        need(canonical(sibling) == canonical(src) and digest(src) == row["source_sha256"], "PAIR_MISMATCH")
        controls = {"original": original, "indexed": indexed, "script": _scripted(src),
                    "adaptive": policy.rule(src, policy.ADAPTIVE), "fixed": policy.rule(src)}
        group.append(Condition(i + 1, row, src, controls))
    return group


def choose(group, number):
    need(type(number) is int and 1 <= number <= len(group), "TRIAL_NUMBER")
    return group[number - 1]


def verify(group, doc):
    need(type(doc) is dict and doc.get("schema") == ROUTE, "ROUTE_SCHEMA")
    case = choose(group, doc.get("trial"))
    steps = doc.get("steps")
    need(type(steps) is list and 1 <= len(steps) <= 4 and all(type(s) is dict for s in steps), "ROUTE_STEPS")
    rebuilt = case.route([s.get("action") for s in steps])
    need(canonical(doc) == canonical(rebuilt), "ROUTE_MISMATCH")
    return rebuilt


def script_record(group, reports):
    need(len(reports) == len(group), "SCRIPT_COUNT")
    for case, report in zip(group, reports, strict=True):
        ticket.replay(case.source, report, set())
        need(canonical(report) == canonical(case.controls["script"]), "SCRIPT_MISMATCH")
    return {"schema": SCRIPT, "archive_sha256": comparison.ARCHIVE_PINS[True], "reports": reports}


def _pair(trial, session_id, previous):
    prompt = {"schema": PROMPT, "session": session_id, "turn": len(trial.steps) + 1,
              "previous_reply_sha256": previous, "view": trial.view(),
              "actions": [k for k in READS if k not in trial.seen] + list(DECISIONS)}
    return prompt, {"request_id": prompt["view"]["request"]["id"], "prompt_sha256": digest(prompt)}


def issue(case, nonce, actions):
    """Bind even converging read orders to separate public prompts. Keep the random salt private."""
    need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "SESSION")
    session_id = digest([nonce, case.header()])[:32]
    need(type(actions) is list and len(actions) <= len(READS) and all(k in READS for k in actions), "PRIOR_READS")
    trial = case.start()
    prompt, binding = _pair(trial, session_id, None)
    for action in actions:
        trial.take(action)
        prompt, binding = _pair(trial, session_id, digest({**binding, "action": action}))
    private = {"schema": PRIVATE, "trial": case.number, "nonce": nonce, "reads": actions,
               "archive_sha256": comparison.ARCHIVE_PINS[True], "prompt_sha256": digest(prompt)}
    return {"private.json": private, "prompt.json": prompt}


def advance(group, private, prompt, reply):
    fields(private, "schema", "trial", "nonce", "reads", "archive_sha256", "prompt_sha256")
    case = choose(group, private["trial"])
    prior = issue(case, private["nonce"], private["reads"])
    need(canonical(private) == canonical(prior["private.json"]), "PRIVATE_MISMATCH")
    need(canonical(prompt) == canonical(prior["prompt.json"]), "PROMPT_MISMATCH")
    fields(reply, "action", "request_id", "prompt_sha256")
    need(reply["prompt_sha256"] == digest(prompt) and reply["request_id"] == case.source["request"]["id"],
         "STALE_OR_FOREIGN_REPLY")
    action = reply["action"]
    need(action in prompt["actions"], "ACTION_UNAVAILABLE")
    actions = private["reads"] + [action]
    if action in READS:
        return issue(case, private["nonce"], actions)
    return {"route.json": case.route(actions)}


def _control(case, report):
    return {"reads": [s["action"] for s in report["steps"][:-1]],
            "proposal": report["proposal"], "decision": report["assessment"]["decision"],
            "report_sha256": digest(report), "score": comparison.score(case.row, report)}


def page_data(group):
    """Eight visible subsets per condition. Each step still commits to the particular preceding view."""
    totals = {name: Counter() for name in group[0].controls}
    cases = []
    for case in group:
        controls = {name: _control(case, report) for name, report in case.controls.items()}
        for name, item in controls.items():
            totals[name].update(item["score"])
        states = []
        for mask in range(1 << len(READS)):
            seen = [k for i, k in enumerate(READS) if mask & (1 << i)]
            steps, results = {}, {}
            for action in (*READS, *DECISIONS):
                if action not in seen:
                    trial = case.start([*seen, action])
                    steps[action] = trial.steps[-1]
                    if action in DECISIONS:
                        results[action] = case.outcome(trial)
            states.append({"steps": steps, "results": results})
        cases.append({"header": case.header(), "states": states, "controls": controls})
    return {"cases": cases, "totals": totals, "tools": list(READS), "decisions": list(DECISIONS)}
