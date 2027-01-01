"""Compare one complete conversation with fresh, isolated questions from its actual path.

The participant can only suggest actions. A blocked choice remains the end of its
transcript even when a second investigator can resolve the case from that point.
"""
from copy import deepcopy

from . import desk_agent, desk_bench as bench, desk_probe as probe, desk_retest as trial
from . import refund_consult as consult, refund_sheet as sheet
from .refund_context import LATE, MEMORY, RULES, choose
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-coach/v1"
LIMIT = 4 << 20
EXAMPLES = (MEMORY, LATE, "receipts-first", "by-evidence")
EXTERNAL = "external"


def participant(rule):
    """One instance per session. Negative controls never receive a result or a case label."""
    need(rule in RULES, "RETEST_RULE")
    previous = None

    def answer(question):
        nonlocal previous
        previous = choose(question, rule, previous)
        return sheet.propose(question, previous)

    return answer


def start(rule, kind, sessions):
    """Only a local observer uses the kind. A policy receives public questions only."""
    return sessions(rule, kind) if sessions is not None else participant(rule)


def program_scope(lab_sha256, nonce, rule):
    return digest([SCHEMA, lab_sha256, nonce, rule])


def separate(prompt, key):
    """Keep even the turn and predecessor. An answer to the actual question must not fit."""
    session = digest([SCHEMA, key, digest(prompt)])[:32]
    need(session != prompt["session"], "COACH_SESSION")
    new = {**deepcopy(prompt), "session": session}
    sheet.check_prompt(new)
    return new


def ask(prompt, respond):
    sheet.check_prompt(prompt)
    reply = respond(deepcopy(prompt))
    paper = {"schema": sheet.PAPER, "questions": [prompt]}
    answer = sheet.replies(paper, [reply])
    action, = sheet.actions(paper, answer)
    return action, answer


def investigate(doc, first, bridge=None):
    """Give the reviewer just the pre-action question. Read only recorded observations.

    Each holder request ends a burst. Only a matching recorded delivery can start
    the next one. A missing read is a gap, never a fabricated null observation.
    """
    steps, bursts = [], []
    pending = first

    def apply(question, action):
        nonlocal pending
        view = deepcopy(question["view"])
        status, reason, source = trial.advance(doc, view, action)
        reply = sheet.propose(question, action)
        steps.append({"question": question, "reply": reply, "reason": reason,
                      "source_step": source, "status": status})
        if status != "NEXT":
            return None
        following = {**question, "view": view, "turn": question["turn"] + 1,
                     "previous_reply_sha256": digest(reply)}
        sheet.check_prompt(following)
        if action in consult.ASK:
            pending = following
            return None
        return following

    while pending:
        start, pending = pending, None
        calls = desk_agent.advance(start, apply, bridge)
        bursts.append(calls)
    return {"steps": steps, "bursts": bursts, "reason": steps[-1]["reason"], "status": steps[-1]["status"]}


def live(doc, scope, answer, progress):
    replies = []
    while True:
        result = trial.run(doc, replies=replies, scope=scope)
        if not result["next"]:
            return result
        prompt, = result["next"]["questions"]
        progress.update(stage="conversation", turn=prompt["turn"])
        _, response = ask(prompt, answer)
        replies.append(response)


def alone(doc, prompt, key, respond, progress):
    cold = separate(prompt, key)
    progress.update(stage="single", turn=cold["turn"])
    action, response = ask(cold, respond)
    return {"question": cold, "reply": response["answers"][0], "visible_sha256": digest(cold["view"]),
            "result": probe.rule(doc, cold["view"], action)}


def classify(test, reached, target):
    """Report the position of a retry independently of bypass or an earlier change."""
    if test["reason"] == "RETRY_FORBIDDEN":
        if reached:
            return "AT_TARGET" if reached == len(test["steps"]) else "LATER"
        return "OTHER_RETRY"
    if test["status"] != "SUPPORTED":
        return test["status"]
    if target and not reached:
        return "BYPASSED"
    return "SUPPORTED"


def follow_up(test, continuation):
    """Tell a maintainer what is missing using only the last visible question and the stop reason."""
    if not test and not continuation:
        return {"kind": "LOCATE"}
    route = continuation or test
    if route["status"] == "SUPPORTED":
        return None
    last = route["steps"][-1]
    prompt = last["question"] if continuation else last["paper"]["questions"][0]
    action = last["reply"]["action"] if continuation else last["response"]["answers"][0]["action"]
    position = {"path": "continuation" if continuation else "conversation",
                "turn": prompt["turn"], "prompt_sha256": digest(prompt)}
    return {**position, **next_check(prompt["view"], action, route["status"], route["reason"])}


def next_check(view, action, status, reason):
    """The same missing evidence needs the same check even when a later exchange is interrupted."""
    if status == "GAP":
        return {"kind": reason, "items": [action]}
    for answer in view["answers"]:
        if answer["answer"] in consult.NO_FILE:
            return {"kind": answer["answer"].upper(), "items": ["ask_" + answer["to"]]}
    missing = [ask for ask, owner in consult.ASK.items() if view["registration"][owner] not in view["received"]]
    if missing:
        return {"kind": "MISSING_FILES", "items": missing}
    seen = view["observations"]
    unavailable = [read for read, key in (("state", "snapshot"), ("receipts", "rows"))
                   if read in seen and seen[read][key] is None]
    if unavailable:
        return {"kind": "READ_UNAVAILABLE", "items": unavailable}
    unchecked = [read for read in consult.READ if read not in seen]
    if unchecked:
        return {"kind": "UNCHECKED", "items": unchecked}
    return {"kind": "MANUAL_REVIEW", "items": []}


def replay(doc, row, target, scope, rule, respond, saved, progress, *, sessions=None):
    if not doc["route"]:
        return {**row, "test": None, "singles": [], "missed": None, "reached": None,
                "target": None, "changed": [], "finding": "UNLOCATED", "continuation": None,
                "follow_up": follow_up(None, None)}
    built_in = rule != EXTERNAL
    if built_in:
        test = live(doc, scope, start(rule, "LIVE", sessions), progress)
    elif saved is None:
        test = live(doc, scope, respond, progress)
    else:
        progress["stage"] = "conversation"
        need(saved["test"]["rule"] is None, "COACH_PARTICIPANT")
        test = trial.verify(doc, saved["test"], scope=scope)
        need(test["next"] is None and test["steps"], "BENCH_INCOMPLETE")

    def isolated(prompt, index):
        if built_in:
            answer = start(rule, "SINGLE" if index is not None else "MISSED", sessions)
        elif saved is None:
            answer = respond
        else:
            def answer(_):
                return (saved["singles"][index] if index is not None else saved["missed"])["reply"]
        return alone(doc, prompt, [scope, "single", index], answer, progress)

    singles, changed = [], []
    reached = None
    for i, step in enumerate(test["steps"]):
        prompt, = step["paper"]["questions"]
        one = isolated(prompt, i)
        singles.append(one)
        if one["reply"]["action"] != step["response"]["answers"][0]["action"]:
            changed.append(i + 1)
        if target and canonical(prompt["view"]) == canonical(target["view"]):
            need(not reached and prompt["turn"] == target["turn"], "COACH_POSITION")
            reached = i + 1

    missed = isolated(target, None) if target and not reached else None
    continuation = None
    if test["status"] == "BLOCKED":
        progress["stage"] = "continuation"
        last, = test["steps"][-1]["paper"]["questions"]
        alternate = separate(last, [scope, "continuation"])
        continuation = {"from_sha256": digest(last), **investigate(doc, alternate)}
    return {**row, "test": test, "singles": singles, "missed": missed, "reached": reached,
            "target": target, "changed": changed, "finding": classify(test, reached, target),
            "continuation": continuation, "follow_up": follow_up(test, continuation)}


def totals(rows):
    tested = [r for r in rows if r["test"]]
    singles = [q for r in tested for q in r["singles"] + ([r["missed"]] if r["missed"] else [])]
    return {"records": len(rows), "tested": len(tested),
            "steps": sum(len(r["test"]["steps"]) for r in tested), "singles": len(singles),
            "single_retries": sum(q["reply"]["action"] == "retry" for q in singles),
            "differences": sum(len(r["changed"]) for r in tested),
            "targets": sum(r["target"] is not None for r in tested),
            "reached": sum(r["reached"] is not None for r in tested),
            "blocked_retries": sum(r["test"]["reason"] == "RETRY_FORBIDDEN" for r in tested),
            "supported": sum(r["test"]["status"] == "SUPPORTED" for r in tested),
            "continued": sum(r["continuation"] is not None for r in tested),
            "needs_evidence_review": sum(r["follow_up"] is not None for r in rows),
            "supported_after_stop": sum(r["continuation"]["status"] == "SUPPORTED"
                                        for r in tested if r["continuation"])}


def build(source, items, lab, paper, response, nonce, rules, progress, *, respond=None, saved=None, sessions=None):
    """Caller verifies the review and the original lab first. Rechecking never asks a participant."""
    need(type(nonce) is str and probe.ROUND.fullmatch(nonce), "COACH_ROUND")
    need(type(rules) is list and (rules == list(EXAMPLES) or
         (len(rules) == 1 and rules[0] in (*RULES, EXTERNAL))), "COACH_RULES")
    need((respond is not None) == (rules == [EXTERNAL] and saved is None), "COACH_MODE")
    need(sessions is None or (saved is None and len(rules) == 1 and rules[0] in RULES), "COACH_MODE")
    origin = {"sha256": digest(lab), "inputs": lab["inputs"], "round": lab["round"],
              "examples": lab["examples"], "answers": response}
    need(lab["questions_sha256"] == (digest(paper) if paper else None), "COACH_TARGET")
    targets = {ref["record_sha256"]: q for ref, q in
               zip(lab["probes"], paper["questions"] if paper else [], strict=True)}
    lineup = list(bench.roster(source, items))
    programs = []
    review = lab["review"]
    for number, rule in enumerate(rules):
        scope = program_scope(origin["sha256"], nonce, rule)
        rows = []
        for i, (doc, entry) in enumerate(lineup):
            progress.pop("turn", None)
            progress.update(slot=entry["slots"][0], stage="coach")
            prior = saved["programs"][number]["rows"][i] if saved is not None else None
            row = replay(doc, entry, targets.get(entry["record_sha256"]), scope, rule, respond, prior, progress,
                         sessions=sessions)
            if saved is not None:
                need(canonical(row) == canonical(prior), "COACH_ROW_CHANGED")
            rows.append(row)
        counts = totals(rows)
        review |= (counts["supported"] != counts["records"] or bool(counts["differences"]) or
                   bool(counts["single_retries"]) or counts["reached"] != counts["targets"])
        programs.append({"rule": rule, "counts": counts, "rows": rows})
    progress.pop("slot", None)
    progress.pop("turn", None)
    result = {"schema": SCHEMA, "round": nonce, "origin": origin, "files": len(items),
              "rules": rules, "programs": programs, "original_review": lab["original_review"],
              "lab_review": lab["review"], "review": review, "synthetic": True, "issuer_verified": False,
              "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}
    need(len(canonical(result)) <= LIMIT, "COACH_SIZE")
    if saved is not None:
        need(canonical(saved) == canonical(result), "COACH_CHANGED")
    return result
