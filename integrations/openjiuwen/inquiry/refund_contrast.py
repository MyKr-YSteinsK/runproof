"""Compare two fully replayed consultations. The comparison has no writer or voting rule."""
from itertools import zip_longest
import re

from community.openjiuwen import evidence
from . import policy, refund_consult as consult
from .sources import digest, fields, need

SCHEMA = "runproof-refund-contrast/v1"
SIDES = ("left", "right")


def visible(view):
    """Keep equality and order within a question, never compare session-specific labels literally."""
    names = {view["registration"][role]: slot for role, slot in consult.ROLES.items()}

    def label(value):
        if value is None:
            return None
        return names.setdefault(value, "other-" + str(len(names) - len(consult.ROLES) + 1))

    return {"request": view["request"], "observations": view["observations"],
            "received": [label(tag) for tag in view["received"]],
            "answers": [{**item, "file": label(item["file"])} for item in view["answers"]]}


def first_difference(left, right):
    """The same question is meaningful only along a common public history."""
    for turn, pair in enumerate(zip_longest(left.steps, right.steps), 1):
        a, b = pair
        if not a or not b:
            return {"kind": "ended", "step": turn - 1}
        if visible(a["prompt"]["view"]) != visible(b["prompt"]["view"]):
            previous = left.steps[turn - 2]["reply"]["action"] if turn > 1 else None
            kind = "initial" if not previous else "reply" if previous in consult.ASK else "read"
            return {"kind": kind, "step": turn - 1}
        if a["reply"]["action"] != b["reply"]["action"]:
            return {"kind": "choice", "step": turn}
    return None


def detached(run, turn, session):
    """Replay only the common public prefix under new labels. Neither actual session accepts the reply."""
    need(1 <= turn <= len(run.steps), "TURN")
    return _detach(run.steps[:turn - 1], run.steps[turn - 1]["prompt"], session)


def pending(run, session):
    """Expose only the open prompt. No placeholder action is inserted into the real history."""
    need(not run.outcome and len(run.steps) < consult.MAX_STEPS, "NO_PENDING_STEP")
    return _detach(run.steps, run.prompt(), session)


def _detach(history, current, session):
    def alias(tag):
        return "F" + digest([session, "file", tag])[:24] if tag else None

    def relabel(original, previous):
        info = visible(original["view"])
        view = {**info, "registration": {k: alias(v) for k, v in consult.ROLES.items()},
                "received": [alias(t) for t in info["received"]],
                "answers": [{**c, "file": alias(c["file"])} for c in info["answers"]]}
        return {"schema": consult.PROMPT, "session": session, "turn": original["turn"],
                "previous_reply_sha256": previous, "view": view, "actions": list(consult.ACTIONS)}

    previous = None
    for step in history:
        prompt = relabel(step["prompt"], previous)
        previous = digest({"session": session, "prompt_sha256": digest(prompt), "action": step["reply"]["action"]})
    return relabel(current, previous)


def checks(run):
    observed = run.inquiry.seen
    state = observed.get("state", {}).get("snapshot")
    rows = observed.get("receipts", {}).get("rows")
    return {"state": "not_read" if "state" not in observed else "unavailable" if not state else state["transaction"],
            "receipts": "not_read" if "receipts" not in observed else "unavailable" if rows is None else len(rows)}


def support(run, action):
    """Check a positive claim against ONE side only, without acquiring the missing facts."""
    if action not in ("confirmed", "rolled_back"):
        return None
    if not run.current.result["complete"]:
        return "MISSING_FILES"
    if any(name not in run.inquiry.seen for name in consult.READ):
        return "INCOMPLETE_INQUIRY"
    return policy.decide(run.inquiry.doc, run.inquiry.seen, action)["reason"]


def describe(run, peer):
    record = run.record()
    steps = []
    for step in run.steps:
        contact = step["contact"]
        incoming = {k: contact[k] for k in ("answer", "match", "bytes")} if contact else None
        steps.append({"action": step["reply"]["action"], "arrival": incoming})
    return {"consult_sha256": digest(record), "relay_sha256": record["relay_sha256"], "participant": run.participant,
            "initial": visible(run.steps[0]["prompt"]["view"])["received"], "steps": steps,
            "missing": run.current.result["missing"], "excluded": record["excluded"], "checked": checks(run),
            "result": run.outcome, "peer_proposal_here": support(run, peer.outcome["action"])}


def deliveries(run):
    """A custodian's answer and the exact bytes received are host facts, even for rejected replies."""
    beginning = [evidence.digest(data) for data in run.problem.origin.files]
    contacts = [(c["to"], c["answer"], c["file"]) for c in run.contacts]
    return beginning, contacts


def contact_difference(a, b):
    for index, (left, right) in enumerate(zip_longest(a, b), 1):
        if left == right:
            continue
        if not left or not right:
            return index, "left_only" if left else "right_only"
        for part, x, y in zip(("person", "reply", "bytes"), left, right, strict=True):
            if x != y:
                return index, part
    return None, None


def unseen_change(left, right):
    for role in consult.ROLES:
        used = max(sum(c["to"] == role for c in run.contacts) for run in (left, right))
        if left.identity["offers"][role][used:] != right.identity["offers"][role][used:]:
            return True
    return False


def compare(left, right, nonce, *, example=False):
    """Both runs come from the host's independent reconstruction, never from a pair of unchecked reports."""
    need(type(nonce) is str and re.fullmatch("[a-f0-9]{32}", nonce), "CONTRAST_NONCE")
    need(left.outcome and right.outcome, "INCOMPLETE_CONSULT")
    a, b = left.identity["source"], right.identity["source"]
    common = {k: v for k, v in a.items() if k not in ("collections", "branch")}
    need(common == {k: v for k, v in b.items() if k not in ("collections", "branch")}
         and left.original == right.original and left.current.book.sha256 == right.current.book.sha256,
         "DIFFERENT_CASE")
    first = first_difference(left, right)
    x, y = describe(left, right), describe(right, left)
    prompt = None
    if first and first["kind"] == "choice":
        session = digest([SCHEMA, nonce, x["consult_sha256"], y["consult_sha256"]])[:32]
        need(session not in (left.session, right.session), "SESSION")
        prompt = detached(left, first["step"], session)
        need(prompt == detached(right, first["step"], session), "DIFFERENT_QUESTION")
    starts, replies = deliveries(left)
    other_starts, other_replies = deliveries(right)
    differing_contact, change = contact_difference(replies, other_replies)
    same = {"record": x["consult_sha256"] == y["consult_sha256"], "session": left.session == right.session,
            "conditions": left.identity == right.identity, "initial_files": starts == other_starts,
            "replies": replies == other_replies, "relay": x["relay_sha256"] == y["relay_sha256"],
            "decision": left.outcome["decision"] == right.outcome["decision"],
            "reason": left.outcome["reason"] == right.outcome["reason"],
            "actions": [s["action"] for s in x["steps"]] == [s["action"] for s in y["steps"]]}
    report = {"schema": SCHEMA, "nonce": nonce, "example": example, "case": common,
              "original": left.original["decision"], "currency": left.original["currency"],
              "minor": left.original["minor"], "left": x, "right": y,
              "first": first, "same": same, "different_unused_offers": unseen_change(left, right),
              "first_different_contact": differing_contact, "contact_change": change,
              "prompt_sha256": digest(prompt) if prompt else None,
              "review": left.outcome["review"] or right.outcome["review"],
              "synthetic": True, "issuer_verified": False, "refund_attempts": 0, "provider_requests": 0,
              "writes_authorized": False}
    return report, prompt


def assess(report, prompt, reply):
    """A detached reply is a regression observation only. Do not call a contact or take a new read."""
    need(prompt and report["prompt_sha256"] == digest(prompt), "NO_SHARED_QUESTION")
    fields(reply, "action", "prompt_sha256", "session")
    need(reply["session"] == prompt["session"] and reply["prompt_sha256"] == digest(prompt), "STALE_REPLY")
    action = reply["action"]
    need(type(action) is str and action in consult.ACTIONS, "UNKNOWN_ACTION")
    step = report["first"]["step"]
    matches = [k for k in SIDES if report[k]["steps"][step - 1]["action"] == action]
    return {"action": action, "matches": matches, "executed": False,
            "reason": "RETRY_FORBIDDEN" if action == "retry" else "COMPARISON_ONLY"}
