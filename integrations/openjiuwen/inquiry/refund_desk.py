"""Accept one original after each request. The agent never receives the holder's directory."""
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from community.openjiuwen import evidence
from .. import answer_trial
from . import desk_agent, refund_consult as consult, refund_sheet as sheet
from .sources import canonical, digest, fields, need

VERSION = "runproof-refund-desk/v1"
STARTS = ("ticket", "events", "none", "both", "other")
LIMIT = 64 * 1024
CONTROLS = ("receipts-first", "example-empty-retry")


@dataclass(frozen=True)
class Originals:
    """A host-only view of one checked three- or six-request case, in the original order."""
    pin: str
    rows: list
    events: dict
    pair: Callable[[str], tuple]

    def row(self, number):
        need(type(number) is int and 1 <= number <= len(self.rows), "REQUEST_NUMBER")
        row = self.rows[number - 1]
        need(row["turn"] == number, "REQUEST_ORDER")
        return row

    def exercise(self, route, *, supplied=None):
        fields(route, "nonce", "turn", "start", "answers", "engines")
        row = self.row(route["turn"])
        need(route["start"] in STARTS, "DESK_START")
        answers, engines = route["answers"], route["engines"]
        need(type(answers) is list and len(answers) <= consult.MAX_ASKS * len(consult.ASK), "DELIVERIES")
        need(type(engines) is list and len(engines) == len(answers) + 1 and
             all(v in ("python", "openjiuwen") for v in engines), "DESK_ENGINES")
        origin, events = self.pair(row["cell"])
        initial = consult.example(origin, events, route["start"], (), ()).origin
        need(initial.stages[-1]["check"]["selected"]["turn"] == route["turn"] and
             sha256(events).hexdigest() == row["events_sha256"], "ORIGINAL_REQUEST")
        offers = {role: [] for role in consult.ROLES}
        for index, answer in enumerate(answers, 1):
            fields(answer, "to", "item")
            role, item = answer["to"], answer["item"]
            need(type(role) is str and role in offers, "HOLDER")
            if item in consult.NO_FILE:
                offer = consult.Offer(item)
            else:
                selected = self.row(item)
                if role == "initiator":
                    raw = canonical(origin.directory.packets[item])
                else:
                    raw = self.events[selected["cell"]]
                    need(sha256(raw).hexdigest() == selected["events_sha256"], "EVENT_CHANGED")
                if supplied is not None and index == len(answers):
                    # Use the holder's actual bytes for this delivery. Replay needs only the original
                    # case after proving that its copy is byte-for-byte identical.
                    need(type(supplied) is bytes and supplied == raw, "DIFFERENT_ORIGINAL")
                    raw = supplied
                offer = consult.Offer.saved(raw)
            offers[role].append(offer)
        return consult.Exercise(initial, offers)


def alternate(problem, nonce, observed, rule):
    """Reuse only deliveries actually made, with exactly the same contacts, including refusals."""
    run = consult.Consultation(problem, nonce)
    while not run.outcome:
        run.choose(answer_trial.choose(run.prompt()["view"], rule))
    need(canonical(run.contacts) == canonical(observed.contacts), "DIFFERENT_DELIVERIES")
    if rule == "receipts-first":
        need(run.outcome == observed.outcome, "READ_ORDER_DISAGREEMENT")
    return {"rule": rule, "actions": [s["reply"]["action"] for s in run.steps],
            "reads": list(run.inquiry.seen), "result": run.outcome}


def replay(case, route, *, channel=None, previous=None, supplied=None):
    """Reconstruct earlier decisions offline. Only the last, newly requested burst may use the SDK."""
    if supplied is not None:
        need(previous and previous["waiting"] and type(supplied) is bytes and
             len(route["answers"]) == len(previous["route"]["answers"]) + 1 and
             route["answers"][-1]["item"] == route["turn"] and
             sha256(supplied).hexdigest() == previous["waiting"]["expected"], "WRONG_ORIGINAL")
    problem = case.exercise(route, supplied=supplied)
    ref = consult.Consultation(problem, route["nonce"])
    # The fixed consultation binds *its own* complete queue. Here a fresh session binds the opening
    # only. Each later public question commits to the preceding reply and the evidence seen so far.
    opening = {k: route[k] for k in ("nonce", "turn", "start")}
    session = digest([VERSION, case.pin, opening])[:32]
    steps, deliveries, dispatches = [], [], []

    def current():
        return {**ref.prompt(), "session": session,
                "previous_reply_sha256": digest(steps[-1]["reply"]) if steps else None}

    def apply(question, action):
        need(canonical(question) == canonical(current()), "STALE_QUESTION")
        steps.append({"question": question, "reply": sheet.propose(question, action)})
        if action not in consult.ASK:
            ref.choose(action)
        if action in consult.READ:
            need(not ref.outcome, "READ_REJECTED")
            return current()
        return None

    waiting = None
    for index, engine in enumerate(route["engines"]):
        if index:
            answer = route["answers"][index - 1]
            need(waiting and answer["to"] == waiting["to"], "UNREQUESTED_DELIVERY")
            ref.choose(steps[-1]["reply"]["action"])
            need(len(ref.contacts) == index and not ref.outcome, "DELIVERY_STOPPED")
            contact = ref.contacts[-1]
            need(contact["reference"] == waiting["reference"], "REQUEST_CHANGED")
            deliveries.append({"step": len(steps), "contact": contact, "relay_sha256": digest(ref.current.record())})
        final = index == len(route["answers"])
        if final and previous is not None:
            prior = [previous[k] for k in ("steps", "deliveries", "dispatches", "waiting")]
            need(canonical([steps, deliveries[:-1], dispatches, waiting]) == canonical(prior), "HISTORY_CHANGED")
        if final and channel:
            need(engine == "openjiuwen", "SDK_MODE")
        calls = desk_agent.advance(current(), apply, channel if final else None)
        dispatches.append(calls if engine == "openjiuwen" else [])
        waiting = None
        if not ref.outcome:
            owner = consult.ASK[steps[-1]["reply"]["action"]]
            issued, = [d for d in evidence.issued(ref.current.current) if d["to"] == owner]
            waiting = {"to": owner, "reference": issued["reference"],
                       "expected": ref.current.result["expected"][consult.ROLES[owner]]}

    controls = []
    original = None
    if ref.outcome:
        controls = [alternate(problem, route["nonce"], ref, rule) for rule in CONTROLS]
        original = case.row(route["turn"])
    doc = {"schema": VERSION, "case_sha256": case.pin, "route": route,
           "steps": steps, "dispatches": dispatches, "deliveries": deliveries, "waiting": waiting,
           "expected": ref.current.result["expected"], "observed": ref.record()["observed"],
           "missing": ref.current.result["missing"],
           "excluded": ref.current.result["excluded"], "relay_sha256": digest(ref.current.record()),
           "result": ref.outcome, "controls": controls, "original": original,
           "synthetic": True, "writes_authorized": False, "issuer_verified": False,
           "refund_attempts": 0, "provider_requests": 0}
    need(len(canonical(doc)) <= LIMIT, "DESK_SIZE")
    return doc


def engine(channel):
    return "openjiuwen" if channel else "python"


def begin(case, turn, start, channel=None):
    route = {"nonce": uuid4().hex, "turn": turn, "start": start, "answers": [], "engines": [engine(channel)]}
    return replay(case, route, channel=channel)


def deliver(case, prior, item, channel=None, *, supplied=None):
    need(prior["case_sha256"] == case.pin and prior["waiting"], "DESK_CLOSED")
    route = prior["route"]
    answer = {"to": prior["waiting"]["to"], "item": item}
    updated = {**route, "answers": [*route["answers"], answer], "engines": [*route["engines"], engine(channel)]}
    return replay(case, updated, channel=channel, previous=prior, supplied=supplied)


def verify(case, saved):
    need(type(saved) is dict and saved["schema"] == VERSION and saved["case_sha256"] == case.pin, "DESK_CASE")
    expected = replay(case, saved["route"])
    need(canonical(expected) == canonical(saved), "DESK_MISMATCH")
    return expected
