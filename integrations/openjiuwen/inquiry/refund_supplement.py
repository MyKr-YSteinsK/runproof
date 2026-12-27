"""Continue a verified fixed-rule trial, revealing only the next unanswered views."""
from copy import deepcopy
import re

from . import refund_consult as consult, refund_contrast as contrast, refund_sheet as sheet, refund_trial as trial
from .sources import digest, need

SCHEMA = "runproof-refund-supplement/v1"


class Supplement:
    """Private, replayable host state. Only the current paper is sent outside."""

    def __init__(self, initial, waiting, nonce, *, compare_with=None, practice=False):
        need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "SUPPLEMENT_NONCE")
        need(not initial["summary"]["conflicts"], "CONFLICTING_BASE")
        need(waiting and len(waiting) == initial["summary"]["unseen"], "NO_NEW_QUESTIONS")
        self.meta = {"schema": SCHEMA, "nonce": nonce, "trial_sha256": digest(initial),
                     "every_step": initial["every_step"], "full": initial["full"], "compare_with": compare_with}
        if practice:
            self.meta["practice"] = True
        self.cases = [dict(entry) for entry in initial["cases"]]
        self.decisions = {key: next(iter(row["answers"])) for key, row in initial["groups"].items()}
        self.waiting = waiting
        self.initial = len(waiting)
        self.exchanges = []
        self.rounds = []
        self.parent = None
        self.conflicts = 0
        self._issue()

    @property
    def pending(self):
        return self.exchanges[-1][0] if self.waiting else None

    def _issue(self):
        number = len(self.rounds) + 1
        need(number <= consult.MAX_STEPS, "ROUND_LIMIT")
        # A new activity on the same trial also has a fresh nonce. A sibling with different
        # answers has a different parent. Never reuse the consultation's own session.
        replies = self.rounds[-1]["replies_sha256"] if self.rounds else None
        seed = digest([self.meta, self.parent, replies, number])
        groups, issued = {}, {}
        for index, run in self.waiting.items():
            gap = self.cases[index]["candidate"]["unseen"]
            key = gap["group"]
            need(key not in self.decisions and key == trial.signature(run.prompt()), "NOT_A_NEW_QUESTION")
            row = groups.setdefault(key, {"cases": [], "numbers": [], "answers": []})
            row["cases"].append(index + 1)
            if self.meta["every_step"] or not row["numbers"]:
                session = digest([seed, key, len(row["numbers"])])[:32]
                prompt = contrast.pending(run, session)
                need(trial.signature(prompt) == key and session not in issued, "QUESTION_BINDING")
                issued[session] = prompt
                row["numbers"].append(session)
        positions = {session: n for n, session in enumerate(sorted(issued), 1)}
        for row in groups.values():
            row["numbers"] = [positions[s] for s in row["numbers"]]
        paper = {"schema": sheet.PAPER, "questions": [issued[s] for s in positions]}
        sheet.check_questions(paper)
        self.exchanges.append((paper, None))
        self.rounds.append({"round": number, "waiting": len(self.waiting), "groups": groups,
                            "questions": len(issued), "questions_sha256": digest(paper), "replies_sha256": None})

    def accept(self, response):
        paper = self.pending
        need(paper, "NOT_WAITING")
        actions = sheet.actions(paper, response)
        previous = digest(self.record())
        page = self.rounds[-1]
        updates = {}
        for key, row in page["groups"].items():
            row["answers"] = [actions[n - 1] for n in row["numbers"]]
            if len(set(row["answers"])) == 1:
                updates[key] = row["answers"][0]
        self.parent = previous
        self.exchanges[-1] = (paper, response)
        page["replies_sha256"] = digest(response)
        self.conflicts = len(page["groups"]) - len(updates)
        if self.conflicts:
            # No majority, partial grade or continued use of even the earlier projected outcomes.
            self.waiting.clear()
            for case in self.cases:
                case["candidate"] = None
            return
        self.decisions.update(updates)
        for i, run in list(self.waiting.items()):
            candidate = trial.advance(run, self.decisions)
            self.cases[i]["candidate"] = candidate
            if not candidate["unseen"]:
                del self.waiting[i]
        if self.waiting:
            self._issue()

    def record(self):
        totals = trial.counts(self.cases)
        need(totals["unseen"] == len(self.waiting), "SUPPLEMENT_COUNT")
        state = "CONFLICT" if self.conflicts else "WAITING" if self.waiting else "FINISHED"
        summary = {**totals, "initially_unseen": self.initial, "conflicts": self.conflicts,
                   "answered": sum(p["questions"] for p in self.rounds if p["replies_sha256"]),
                   "issued": sum(p["questions"] for p in self.rounds),
                   "additional_inputs": sum(len(p["groups"]) for p in self.rounds),
                   "pending": self.rounds[-1]["questions"] if self.waiting else 0}
        cases = [{"origin": c["origin"], "original": c["original"], "candidate": c["candidate"]}
                 for c in self.cases]
        return deepcopy({**self.meta, "parent_sha256": self.parent, "state": state, "rounds": self.rounds,
                "cases": cases, "summary": summary, "synthetic": True, "issuer_verified": False,
                "writes_authorized": False, "refund_attempts": 0, "provider_requests": 0,
                "review": bool(self.conflicts or self.waiting or totals["review"] or not self.meta["compare_with"])})
