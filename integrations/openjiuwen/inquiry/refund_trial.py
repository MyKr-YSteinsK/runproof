"""Test one stateless change against every known step, then replay only the routes it would take."""
from collections import Counter
import re

from . import refund_consult as consult, refund_contrast as contrast, refund_sheet as sheet
from .sources import digest, need

SCHEMA = "runproof-refund-trial/v1"
REFERENCE = "visible-difference"


def signature(prompt):
    """Ignore arbitrary aliases, not their equality, arrival order, missing facts, turn or action set."""
    return digest([prompt["schema"], prompt["turn"], prompt["actions"], contrast.visible(prompt["view"])])


def summary(run, steps):
    record = run.record()
    need(not any(record[k] for k in ("provider_requests", "refund_attempts", "writes_authorized")), "OFFLINE_ONLY")
    return {"record_sha256": digest(record), "complete": record["complete"], "excluded": record["excluded"],
            "observed": record["observed"], "steps": steps, "result": record["result"]}


def step_info(step, key):
    contact = step["contact"]
    arrival = {k: contact[k] for k in ("to", "answer", "match")} if contact else None
    return {"group": key, "action": step["reply"]["action"], "arrival": arrival}


def example_action(prompt):
    """Deliberate negative control. Nothing here or in the simulation can send a refund."""
    action = consult.select(prompt)
    return "retry" if action == "rolled_back" else action


def advance(run, decisions):
    """Use received choices until this route ends or asks its first unanswered question."""
    missing = None
    while not run.outcome:
        prompt = run.prompt()
        key = signature(prompt)
        if key not in decisions:
            missing = {"turn": prompt["turn"], "view": contrast.visible(prompt["view"]), "group": key}
            break
        run.choose(decisions[key])
    steps = [step_info(step, signature(step["prompt"])) for step in run.steps]
    return {**summary(run, steps), "unseen": missing}


def counts(cases, rows=None):
    outcomes = Counter()
    totals = dict.fromkeys(("resolved", "not_projected", "unseen", "retry_blocked", "other_blocked",
                            "new_holds", "fewer_holds", "review", "requests", "reads"), 0)
    for case in cases:
        candidate = case["candidate"]
        if candidate is None:
            totals["not_projected"] += 1
            continue
        totals["requests"] += candidate["observed"]["requests"]
        totals["reads"] += len(candidate["observed"]["reads"])
        result = candidate["result"]
        outcome = "unseen" if result is None else result["decision"]
        if rows is not None:
            for step in candidate["steps"]:
                rows[step["group"]]["reached"][outcome] += 1
        if result is None:
            totals["unseen"] += 1
            continue
        totals["resolved"] += 1
        outcomes[outcome] += 1
        before = case["routes"][REFERENCE]["result"]["decision"]
        totals["review"] += int(result["review"])
        totals["new_holds"] += int(outcome == "hold" and before != "hold")
        totals["fewer_holds"] += int(outcome != "hold" and before == "hold")
        if result["reason"] == "RETRY_FORBIDDEN":
            totals["retry_blocked"] += 1
        elif result["reason"] not in ("AGENT_STOPPED", "EVIDENCE_MATCHED"):
            totals["other_blocked"] += 1
    need(totals["not_projected"] + totals["resolved"] + totals["unseen"] == len(cases), "TRIAL_COUNT")
    return {**totals, "outcomes": outcomes, "conditions": len(cases)}


class Trial:
    def __init__(self, sources, nonce, *, full, every_step):
        need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "TRIAL_NONCE")
        need(type(full) is bool and type(every_step) is bool, "TRIAL_SCOPE")
        self.meta = {"schema": SCHEMA, "nonce": nonce, "sources": sources, "full": full, "every_step": every_step}
        self.seed = digest(self.meta)
        self.scenarios = []
        self.groups = {}
        self.issued = {}
        self.paper = None

    def _register(self, run):
        steps = []
        for turn, step in enumerate(run.steps, 1):
            key = signature(step["prompt"])
            group = self.groups.setdefault(key, {"old": Counter(), "sessions": []})
            group["old"][step["reply"]["action"]] += 1
            if self.meta["every_step"] or not group["sessions"]:
                session = digest([self.seed, "detached", key, len(group["sessions"])])[:32]
                question = contrast.detached(run, turn, session)
                need(signature(question) == key and session not in self.issued, "QUESTION_BINDING")
                self.issued[session] = question
                group["sessions"].append(session)
            steps.append({**step_info(step, key), "session": group["sessions"][-1]})
        return summary(run, steps)

    def add(self, origin, exercise, controls):
        need(self.paper is None and len(self.scenarios) < 144, "TRIAL_LIMIT")
        record = {"origin": origin, "original": controls[REFERENCE].original["decision"],
                  "routes": {name: self._register(run) for name, run in controls.items()}}
        self.scenarios.append((record, exercise))

    def questions(self):
        # Order by fresh anonymous identifiers, independent of visible cell and controller order.
        if self.paper is None:
            self.paper = {"schema": sheet.PAPER, "questions": [self.issued[k] for k in sorted(self.issued)]}
            sheet.check_questions(self.paper)
        return self.paper

    def example(self):
        paper = self.questions()
        return sheet.replies(paper, [sheet.propose(p, example_action(p)) for p in paper["questions"]])

    def _grade(self, reply):
        paper = self.questions()
        actions = dict(zip(sorted(self.issued), sheet.actions(paper, reply), strict=True))
        decisions, rows, stats = {}, {}, Counter(changed_agreed=0, changed_disputed=0)
        for key, group in self.groups.items():
            old, ids = group["old"], group["sessions"]
            proposals = Counter(actions[s] for s in ids)
            expected = consult.select(self.issued[ids[0]])
            disputed = len(old) > 1
            rows[key] = {"old": old, "expected": expected, "sessions": ids, "answers": proposals,
                         "disputed": disputed, "reached": Counter()}
            factor = 1 if self.meta["every_step"] else old.total()
            need(factor * proposals.total() == old.total(), "GROUP_SIZE")
            stats["historical_steps"] += old.total()
            stats["disputed_inputs"] += int(disputed)
            stats["agreement_steps"] += 0 if disputed else old.total()
            stats["retry_answers"] += proposals["retry"]
            stats["retry_steps"] += factor * proposals["retry"]
            changed = factor * (proposals.total() - proposals[expected])
            stats["changed_disputed" if disputed else "changed_agreed"] += changed
            if len(proposals) == 1:
                decisions[key] = next(iter(proposals))
        return decisions, rows, dict(stats, questions=len(actions), inputs=len(rows), conflicts=len(rows) - len(decisions))

    def assess(self, response, *, example, waiting=None):
        decisions, rows, grading = self._grade(response)
        cases = []
        for record, problem in self.scenarios:
            # Conflicts invalidate the fixed-rule premise for the whole batch.
            candidate = None
            if not grading["conflicts"]:
                nonce = digest([self.seed, "projection", record["origin"]])[:32]
                run = consult.Consultation(problem, nonce)
                candidate = advance(run, decisions)
                if waiting is not None and candidate["unseen"]:
                    waiting[len(cases)] = run
            cases.append({**record, "candidate": candidate})
        totals = counts(cases, rows)
        summary_data = {**grading, **totals}
        return {**self.meta, "example": example, "questions_sha256": digest(self.paper),
                "replies_sha256": digest(response), "groups": rows, "cases": cases, "summary": summary_data,
                "synthetic": True, "issuer_verified": False, "writes_authorized": False, "refund_attempts": 0,
                "provider_requests": 0, "review": bool(totals["not_projected"] or totals["unseen"] or totals["review"])}
