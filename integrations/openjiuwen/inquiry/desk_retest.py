"""Run a candidate against a verified desk transcript, without opening the original ledger."""
from copy import deepcopy

from .. import answer_trial
from . import desk_intake, policy, refund_consult as consult, refund_sheet as sheet, sources
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-retest/v1"
LIMIT = 64 * 1024
REPLY_LIMIT = 1024
FAULTY = "example-empty-retry"


def paper(session, steps, view):
    """Keep the public contract. Bind to this record and the candidate's own preceding answer."""
    prior = digest(steps[-1]["response"]["answers"][0]) if steps else None
    prompt = {"schema": consult.PROMPT, "session": session, "turn": len(steps) + 1,
              "previous_reply_sha256": prior, "view": view, "actions": list(consult.ACTIONS)}
    result = {"schema": sheet.PAPER, "questions": [prompt]}
    sheet.check_questions(result)
    return result


def propose(question, action):
    return sheet.replies(question, [sheet.propose(question["questions"][0], action)])


def contact(doc, view, owner):
    """There is no evidence for a reordered contact or an unanswered request."""
    answers = view["answers"]
    if any(a["answer"] in consult.NO_FILE for a in answers):
        return "BLOCKED", "CONTACT_STOPPED", None
    if view["registration"][owner] in view["received"]:
        return "BLOCKED", "ALREADY_HAVE_FILE", None
    if sum(a["to"] == owner for a in answers) >= consult.MAX_ASKS:
        return "BLOCKED", "CONTACT_LIMIT", None
    at = len(answers)
    if at == len(doc["deliveries"]):
        return "GAP", "NO_RECORDED_ANSWER", None
    delivery = doc["deliveries"][at]
    if delivery["contact"]["to"] != owner:
        return "GAP", "CONTACT_SEQUENCE", None
    # The following question records exactly this delivery. Never use the final file list.
    after = doc["steps"][delivery["step"]]["question"]["view"]
    need(after["answers"][:-1] == answers and not after["observations"], "CONTACT_HISTORY")
    view.update(answers=deepcopy(after["answers"]), received=list(after["received"]))
    return "NEXT", after["answers"][-1]["answer"], delivery["step"]


def advance(doc, view, action):
    if action in consult.ASK:
        return contact(doc, view, consult.ASK[action])
    if action == "retry":
        return "BLOCKED", "RETRY_FORBIDDEN", None
    if action == "hold":
        return "HOLD", "AGENT_STOPPED", None
    if not set(view["registration"].values()) <= set(view["received"]):
        return "BLOCKED", "MISSING_FILES", None
    seen = view["observations"]
    if action in consult.READ:
        if action in seen:
            return "BLOCKED", "DUPLICATE_READ", None
        for number, step in enumerate(doc["steps"], 1):
            if step["reply"]["action"] == action:
                # The two reads are snapshots of the same synthetic decision, never later receipts.
                returned = doc["steps"][number]["question"]["view"]["observations"]
                seen[action] = deepcopy(returned[action])
                return "NEXT", "RECORDED_READ", number
        return "GAP", "NO_RECORDED_READ", None
    source = {"schema": sources.VERSION, "request": view["request"], "original": None, "original_sha256": None,
              "state": seen.get("state", {}).get("snapshot"), "receipts": seen.get("receipts", {}).get("rows")}
    decision = policy.decide(source, seen, action)
    if decision["decision"] == "hold":
        return "BLOCKED", decision["reason"], None
    need(doc["result"] and doc["result"]["decision"] == action, "ORIGINAL_DISAGREEMENT")
    return "SUPPORTED", decision["reason"], None


def run(doc, *, rule=None, replies=(), scope=None):
    """Caller supplies a host record or refund_desk.verify output. Never query an unrecorded fact."""
    need(doc["route"], "REGISTRATION_REQUIRED")
    need(rule is None or (rule in answer_trial.RULES and not replies), "RETEST_RULE")
    need(len(replies) <= consult.MAX_STEPS, "RETEST_LENGTH")
    original = [s["reply"]["action"] for s in doc["steps"]]
    pin = digest(doc)
    # Keep detached v1 transcripts byte-identical. A batch binds both candidates to
    # one independently verified review and one fresh round, even for the same doc.
    if scope is not None:
        need(type(scope) is str and sources.PIN.fullmatch(scope), "RETEST_SCOPE")
    session = digest([SCHEMA, pin] if scope is None else [SCHEMA, pin, scope])[:32]
    view = deepcopy(doc["steps"][0]["question"]["view"])
    steps = []
    different = None
    status, reason = "NEXT", None
    while status == "NEXT":
        index = len(steps)
        need(index < consult.MAX_STEPS, "RETEST_LENGTH")
        question = paper(session, steps, view)
        if rule:
            response = propose(question, answer_trial.choose(view, rule))
        elif index == len(replies):
            status, reason = "AWAITING", "NEXT_QUESTION"
            break
        else:
            response = replies[index]
        action, = sheet.actions(question, response)
        if different is None and (index >= len(original) or action != original[index]):
            different = index + 1
        view = deepcopy(view)
        status, reason, source = advance(doc, view, action)
        steps.append({"paper": question, "response": deepcopy(response), "source_step": source, "reason": reason})
    need(rule or len(steps) == len(replies), "AFTER_RETEST_STOP")
    # This is a separate diagnostic on the old questions, never a proposed path.
    fixed = [answer_trial.choose(s["question"]["view"], rule) for s in doc["steps"]] if rule else None
    result = {"schema": SCHEMA, "record_sha256": pin, "turn": doc["route"]["turn"],
              "original": original, "original_review": desk_intake.needs_review(doc),
              "rule": rule, "on_original_questions": fixed, "steps": steps,
              "first_difference": different, "status": status, "reason": reason,
              "next": question if status == "AWAITING" else None,
              "synthetic": True, "issuer_verified": False, "writes_authorized": False,
              "provider_requests": 0, "refund_attempts": 0}
    need(len(canonical(result)) <= LIMIT, "RETEST_SIZE")
    return result


def verify(doc, saved, *, scope=None):
    """Reconstruct questions, accepted replies, original step locations and terminal result."""
    need(saved["schema"] == SCHEMA and saved["record_sha256"] == digest(doc), "WRONG_RETEST")
    steps = saved["steps"]
    need(type(steps) is list and len(steps) <= consult.MAX_STEPS, "RETEST_LENGTH")
    rule = saved["rule"]
    expected = run(doc, rule=rule, replies=[] if rule else [s["response"] for s in steps], scope=scope)
    need(canonical(expected) == canonical(saved), "RETEST_MISMATCH")
    return expected


def compare(before, after):
    """Both arguments come from run or verify. Only equal prompts support a same-question comparison."""
    need(before["record_sha256"] == after["record_sha256"], "WRONG_RETEST")
    shared, split = 0, None
    for number, (left, right) in enumerate(zip(before["steps"], after["steps"]), 1):
        need(canonical(left["paper"]) == canonical(right["paper"]), "DIFFERENT_QUESTION")
        old, new = (s["response"]["answers"][0]["action"] for s in (left, right))
        if old != new:
            split = {"step": number, "question_sha256": digest(left["paper"]), "before": old, "after": new}
            break
        shared += 1

    retry = before["reason"] == "RETRY_FORBIDDEN"
    if after["reason"] == "RETRY_FORBIDDEN":
        finding = "RETRY_AGAIN" if retry else "NEW_RETRY"
    elif not retry:
        finding = "NO_PRIOR_RETRY"
    elif not split:
        finding = "UNANSWERED"
    elif split["before"] != "retry":
        finding = "DIFFERENT_PATH"
    else:
        finding = "SAME_QUESTION_SUPPORTED" if after["status"] == "SUPPORTED" else "SAME_QUESTION_UNRESOLVED"

    def brief(run):
        return {"test_sha256": digest(run), "status": run["status"], "reason": run["reason"],
                "steps": len(run["steps"]), "last": run["steps"][-1]["response"]["answers"][0]["action"]
                if run["steps"] else None}

    return {"schema": "runproof-desk-retest-comparison/v1", "record_sha256": before["record_sha256"],
            "before": brief(before), "after": brief(after), "original_review": before["original_review"],
            "shared_answers": shared, "split": split, "retry_check": finding}
