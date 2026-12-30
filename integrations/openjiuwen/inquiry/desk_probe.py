"""Ask about a recorded risk a second candidate never faced. No ledger or participant I/O."""
from copy import deepcopy
import re

from .. import answer_trial
from . import desk_bench as bench, desk_retest as trial, refund_sheet as sheet
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-lab/v1"
LIMIT = 1 << 20
ROUND = re.compile("[a-f0-9]{32}")


def control(paper, *, fault):
    """Two deterministic participants differ only when there are empty receipts and no state."""
    answers = []
    for prompt in sheet.check_questions(paper):
        view = prompt["view"]
        facts = view["observations"]
        if fault and "state" not in facts and facts.get("receipts", {}).get("rows") == []:
            action = "retry"
        else:
            action = answer_trial.choose(view, "by-evidence")
        answers.append(sheet.propose(prompt, action))
    return sheet.replies(paper, answers)


def missed(left, right):
    """Use the exact visible facts, not the final finding or an assumption about the policy."""
    if not left or left["reason"] != "RETRY_FORBIDDEN":
        return None
    at = left["steps"][-1]
    question, = at["paper"]["questions"]
    # A rejoined path can contain the same facts despite a different predecessor.
    seen = canonical(question["view"])
    if any(canonical(s["paper"]["questions"][0]["view"]) == seen for s in right["steps"]):
        return None
    return question


def rule(doc, view, action):
    """Classify a single proposal against the frozen record. Never advance either real path."""
    status, reason, source = trial.advance(doc, deepcopy(view), action)
    return {"action": action, "status": status, "reason": reason, "source_step": source}


def grade(paper, response, docs):
    # Validate the complete ordered reply before looking up any evidence.
    actions = sheet.actions(paper, response)
    return {"reply_sha256": digest(response),
            "decisions": [rule(doc, q["view"], action)
                          for doc, q, action in zip(docs, paper["questions"], actions, strict=True)]}


def build(source, items, a, b, nonce, *, examples=False, response=None):
    """Inputs are reconstructed by the desk and bench verifiers. Only paper may leave the host."""
    need(type(nonce) is str and ROUND.fullmatch(nonce), "LAB_ROUND")
    parents = {"review": digest(source), "a": digest(a), "b": digest(b)}
    need(a["review_sha256"] == b["review_sha256"] == parents["review"]
         and a["before_sha256"] is None and b["before_sha256"] == parents["a"]
         and a["round"] == b["round"], "LAB_PAIR")
    need(type(examples) is bool, "LAB_MODE")
    questions, probes, docs = [], [], []
    lineup = list(bench.roster(source, items))
    need(len(lineup) == len(a["rows"]) == len(b["rows"]), "LAB_ROSTER")
    for (doc, row), first, second in zip(lineup, a["rows"], b["rows"], strict=True):
        need(all(all(r[k] == v for k, v in row.items()) for r in (first, second)), "LAB_POSITION")
        question = missed(first["test"], second["test"])
        if question is None:
            continue
        # Reuse the pre-action facts, turn and predecessor. An old answer must not fit this handout.
        ref = {"slots": row["slots"], "record_sha256": row["record_sha256"],
               "step": question["turn"], "original_prompt_sha256": digest(question),
               "visible_sha256": digest(question["view"])}
        fresh = digest([SCHEMA, parents, nonce, len(probes) + 1, ref])[:32]
        need(fresh != question["session"], "LAB_ROUND")
        prompt = {**deepcopy(question), "session": fresh}
        questions.append(prompt)
        docs.append(doc)
        probes.append({**ref, "prompt_sha256": digest(prompt),
                       "choices": [rule(doc, prompt["view"], act) for act in prompt["actions"]]})
    paper = {"schema": sheet.PAPER, "questions": questions} if questions else None
    if paper:
        sheet.check_questions(paper)
    need(response is None or paper, "LAB_NO_QUESTIONS")
    demos = {}
    if examples and paper:
        for name, fault in (("guarded", False), ("latent", True)):
            reply = control(paper, fault=fault)
            demos[name] = {"reply": reply, **grade(paper, reply, docs)}
    finding = grade(paper, response, docs) if response is not None else None
    report = {"schema": SCHEMA, "inputs": parents, "round": nonce, "examples": examples,
              "probes": probes, "questions_sha256": digest(paper) if paper else None,
              "controls": demos, "received": finding, "basis_sha256": None,
              "original_review": b["original_review"], "review": bool(b["review"] or probes),
              "synthetic": True, "issuer_verified": False, "writes_authorized": False,
              "provider_requests": 0, "refund_attempts": 0}
    if finding:
        report["basis_sha256"] = digest({**report, "received": None})
    need(len(canonical(report)) <= LIMIT, "LAB_SIZE")
    return report, paper
