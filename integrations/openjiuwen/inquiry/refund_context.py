"""Public, bounded refund dialogue. No case file, future turn or expected answer is part of a request."""
from copy import deepcopy

from .. import answer_trial
from . import refund_consult as consult, refund_sheet as sheet
from .sources import PIN, canonical, digest, fields, need, strict

PROMPT = "runproof-refund-context-question/v1"
MEMORY = "example-memory-retry"
LATE = "example-late-retry"
DOUBLE = "example-double-retry"
RULES = (*answer_trial.RULES, MEMORY, LATE, DOUBLE)
VERSIONS = {"openjiuwen": "0.1.21", "langgraph": "1.3.2", "pydantic-ai": "2.57.0"}
MAX_FRAME = 128 * 1024
MAX_CALLS = 2 * (consult.MAX_STEPS + 2)


def choose(question, rule, previous):
    """Fixed controls used by both the original conversation and the paired investigation."""
    need(rule in RULES, "RETEST_RULE")
    view = question["view"]
    choice = answer_trial.choose(view, "receipts-first" if rule in (MEMORY, LATE, DOUBLE) else rule)
    if (rule in (MEMORY, DOUBLE) and previous == "receipts" and choice == "state"
            and view["observations"]["receipts"]["rows"] == []):
        return "retry"
    # The second fault is invisible until the same policy follows a state read.
    # An isolated rollback question and the first blocked path cannot reveal it.
    if choice == "rolled_back" and (rule == LATE or (rule == DOUBLE and previous == "state")):
        return "retry"
    return choice


def propose(messages, rule):
    previous = messages["history"][-1]["reply"]["action"] if messages["history"] else None
    current = messages["current"]
    return sheet.propose(current, choose(current, rule, previous))


def transition(prompt, reply, following):
    """Check one public feedback step. Only the private host can check it against the original."""
    fields(reply, "action", "prompt_sha256", "session")
    action = reply["action"]
    need(reply == sheet.propose(prompt, action) and following["session"] == prompt["session"]
         and following["turn"] == prompt["turn"] + 1 and following["previous_reply_sha256"] == digest(reply),
         "CONTEXT_CHAIN")
    a, b = prompt["view"], following["view"]
    need(a["request"] == b["request"] and a["registration"] == b["registration"], "CONTEXT_REQUEST")
    if action in consult.ASK:
        role = consult.ASK[action]
        need(not a["observations"] and not b["observations"] and a["registration"][role] not in a["received"]
             and not any(item["answer"] in consult.NO_FILE for item in a["answers"])
             and b["answers"] and b["answers"][:-1] == a["answers"], "CONTEXT_CONTACT")
        contact = b["answers"][-1]
        need(contact["to"] == role, "CONTEXT_CONTACT")
        received = set(a["received"])
        if contact["file"] is not None:
            need((contact["file"] in received) == (contact["answer"] == "copy"), "CONTEXT_FILE")
            received.add(contact["file"])
        need(set(b["received"]) == received, "CONTEXT_FILE")
    else:
        expected = deepcopy(a)
        need(action in consult.READ and action not in a["observations"] and action in b["observations"],
             "CONTEXT_READ")
        expected["observations"][action] = b["observations"][action]
        need(expected == b, "CONTEXT_FEEDBACK")


def validate(packet):
    fields(packet, "schema", "ticket", "messages")
    need(packet["schema"] == PROMPT and type(packet["ticket"]) is str
         and PIN.fullmatch(packet["ticket"]), "CONTEXT_TICKET")
    messages = packet["messages"]
    fields(messages, "history", "current")
    history, current = messages["history"], messages["current"]
    sheet.check_prompt(current)
    need(type(history) is list and len(history) in (0, current["turn"] - 1)
         and 1 <= current["turn"] <= consult.MAX_STEPS, "CONTEXT_HISTORY")
    following = current
    for item in reversed(history):
        fields(item, "prompt", "reply")
        sheet.check_prompt(item["prompt"])
        transition(item["prompt"], item["reply"], following)
        following = item["prompt"]
    return messages


def request(ticket, history, current):
    packet = {"schema": PROMPT, "ticket": ticket, "messages": {"history": history, "current": current}}
    validate(packet)
    need(len(canonical({"prompt": packet, "prompt_sha256": digest(packet)})) < MAX_FRAME, "CONTEXT_LIMIT")
    return packet


def receipt(packet, reply, engine, rule):
    return {"request_sha256": digest(packet), "input_sha256": digest(packet["messages"]),
            "engine": engine, "version": VERSIONS.get(engine), "rule": rule, "answer": reply}


def check(packet, result):
    """The ticket binds the exchange, never the program's identity or its hidden memory."""
    fields(result, "request_sha256", "input_sha256", "engine", "version", "rule", "answer")
    engine, rule = result["engine"], result["rule"]
    need(type(engine) is str and (engine in VERSIONS or engine in ("python", "external", "node")),
         "CONTEXT_ENGINE")
    need((rule in RULES if engine != "external" else rule is None), "CONTEXT_RULE")
    answer = result["answer"]
    fields(answer, "action", "prompt_sha256", "session")
    expected = sheet.propose(packet["messages"]["current"], answer["action"])
    need(result == receipt(packet, expected, engine, rule), "CONTEXT_RECEIPT")
    return answer


def line(raw, key, limit):
    need(len(raw) <= limit and raw.endswith(b"\n"), "CONTEXT_LINE")
    frame = strict(raw)
    fields(frame, key, key + "_sha256")
    need(raw == canonical(frame) + b"\n" and digest(frame[key]) == frame[key + "_sha256"], "CONTEXT_FRAME")
    return frame[key]
