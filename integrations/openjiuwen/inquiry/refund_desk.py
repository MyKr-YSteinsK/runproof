"""Accept one original after each request. The agent never receives the holder's directory."""
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from community.openjiuwen import evidence
from .. import answer_trial
from . import desk_agent, desk_clues as clues, desk_intake as intake, refund_consult as consult, refund_sheet as sheet
from .sources import canonical, digest, fields, need

VERSION = "runproof-refund-desk/v1"
VERSIONS = (VERSION, clues.VERSION, intake.VERSION, clues.single.VERSION, intake.CUSTOMER_VERSION, clues.ranges.VERSION)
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


def replay(case, route, *, channel=None, previous=None, supplied=None, entry=None, progress=None):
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
    version = VERSION
    if entry is not None:
        selected = entry["selected"]
        need(selected and selected["turn"] == route["turn"] and route["start"] == "none"
             and route["nonce"] == entry["nonce"], "REGISTRATION_BINDING")
        version = intake.version(entry)
        opening["intake_sha256"] = digest(entry)
    session = digest([version, case.pin, opening])[:32]
    steps, deliveries, dispatches = [], [], []

    def current():
        return {**ref.prompt(), "session": session,
                "previous_reply_sha256": digest(steps[-1]["reply"]) if steps else None}

    def apply(question, action):
        need(canonical(question) == canonical(current()), "STALE_QUESTION")
        steps.append({"question": question, "reply": sheet.propose(question, action)})
        if final and progress is not None:
            # Announce a proposal, never an outcome. Prior bursts are reconstructed silently.
            progress(len(steps), action)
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
    doc = {"schema": version, "case_sha256": case.pin, "route": route,
           "steps": steps, "dispatches": dispatches, "deliveries": deliveries, "waiting": waiting,
           "expected": ref.current.result["expected"], "observed": ref.record()["observed"],
           "missing": ref.current.result["missing"],
           "excluded": ref.current.result["excluded"], "relay_sha256": digest(ref.current.record()),
           "result": ref.outcome, "controls": controls, "original": original,
           "synthetic": True, "writes_authorized": False, "issuer_verified": False,
           "refund_attempts": 0, "provider_requests": 0}
    if entry is not None:
        doc["intake"] = entry
    need(len(canonical(doc)) <= LIMIT, "DESK_SIZE")
    return doc


def engine(channel):
    return "openjiuwen" if channel else "python"


def begin(case, turn, start, channel=None, *, progress=None):
    route = {"nonce": uuid4().hex, "turn": turn, "start": start, "answers": [], "engines": [engine(channel)]}
    return replay(case, route, channel=channel, progress=progress)


def register(case, entry, channel=None):
    """No placeholder request, file contact, read or Agent run before the subject is known."""
    entry = intake.verify(case, entry)
    if selected := entry["selected"]:
        route = {"nonce": entry["nonce"], "turn": selected["turn"], "start": "none",
                 "answers": [], "engines": [engine(channel)]}
        return replay(case, route, channel=channel, entry=entry)
    return {"schema": intake.version(entry), "case_sha256": case.pin, "intake": entry, "route": None,
            "steps": [], "dispatches": [], "deliveries": [], "waiting": None, "result": None,
            "controls": [], "original": None, "missing": [], "excluded": [],
            "observed": {"bytes": 0, "files": 0, "reads": [], "requests": 0, "unrelated": 0},
            "synthetic": True, "writes_authorized": False, "issuer_verified": False,
            "refund_attempts": 0, "provider_requests": 0}


def with_clues(doc, entries):
    """Keep v1 unchanged for direct deliveries, including the original session and agent prompts."""
    base = {k: v for k, v in doc.items() if k != "clues"}
    version = clues.VERSION if entries else VERSION
    if "intake" in base:
        version = intake.version(base["intake"])
    if entries and "one" in entries[0]:
        if entries[0]["one"]["use"] == "range":
            version = clues.ranges.VERSION
        elif version != intake.CUSTOMER_VERSION:
            version = clues.single.VERSION
    saved = {**base, "schema": version, **({"clues": entries} if entries else {})}
    need(len(canonical(saved)) <= LIMIT, "DESK_SIZE")
    return saved


def recorded_calls(doc):
    return sum(map(len, doc["dispatches"])) + sum(
        len(calls) for q in doc.get("clues", []) for calls in q["dispatches"])


def deliver(case, prior, item, channel=None, *, supplied=None, progress=None):
    need(prior["case_sha256"] == case.pin and prior["waiting"] and not clues.pending(prior), "DESK_CLOSED")
    route = prior["route"]
    answer = {"to": prior["waiting"]["to"], "item": item}
    updated = {**route, "answers": [*route["answers"], answer], "engines": [*route["engines"], engine(channel)]}
    current = replay(case, updated, channel=channel, previous=prior, supplied=supplied, entry=prior.get("intake"),
                     progress=progress)
    return with_clues(current, prior.get("clues", []))


def clarify(case, prior, channel=None, *, answer=None, reuse=False, one=None):
    """Start a conversation, append one bound applicant answer, or explicitly reuse verified values."""
    need(prior["case_sha256"] == case.pin and prior["waiting"], "DESK_CLOSED")
    entries = prior.get("clues", [])
    active = clues.pending(prior)
    answers, engines = [], []
    if active:
        need(one is None and not reuse and answer and active["selection"] is None, "CLUE_CLOSED")
        entries = entries[:-1]
        answers = [*active["public"]["answers"], answer]
        engines = active["engines"]
        one = active.get("one")
    else:
        need(answer is None, "NOT_ASKED")
    before = with_clues(prior, entries)
    entry, raw = clues.exchange(case, before, answers, [*engines, engine(channel)], reuse, channel, one=one)
    updated = before if raw is None else deliver(case, before, before["route"]["turn"], channel, supplied=raw)
    return with_clues(updated, [*entries, entry])


def check_clues(case, doc, entries):
    """Rebuild the exact record before each exchange. A match must explain the next delivery."""
    need(type(entries) is list and 1 <= len(entries) <= len(consult.ROLES), "CLUE_COUNT")
    route = doc["route"]
    count = len(route["answers"])
    checked = []
    for item in entries:
        at = item["after"]
        need(type(at) is int and 0 <= at <= count and (not checked or at > checked[-1]["after"]), "CLUE_ORDER")
        prefix = {**route, "answers": route["answers"][:at], "engines": route["engines"][:at+1]}
        before = with_clues(doc if at == count else replay(case, prefix, entry=doc.get("intake")), checked)
        answers = [] if item["reuse"] else item["public"]["answers"]
        choice = None if item["reuse"] else item.get("one")
        entry, raw = clues.exchange(case, before, answers, item["engines"], item["reuse"], one=choice)
        need(canonical(item) == canonical(entry), "CLUE_MISMATCH")
        if raw is None:
            need(at == count, "UNMATCHED_CLUE")
        else:
            need(at < count and route["answers"][at] == {"to": entry["to"], "item": route["turn"]}
                 and doc["deliveries"][at]["contact"]["match"], "CLUE_DELIVERY")
        checked.append(entry)
    return with_clues(doc, checked)


def verify(case, saved):
    need(type(saved) is dict and saved["schema"] in VERSIONS and saved["case_sha256"] == case.pin, "DESK_CASE")
    single = saved["schema"] in (clues.single.VERSION, clues.ranges.VERSION)
    has_intake = saved["schema"] in (intake.VERSION, intake.CUSTOMER_VERSION) or single and "intake" in saved
    entry = intake.verify(case, saved["intake"]) if has_intake else None
    if entry and not entry["selected"]:
        expected = register(case, entry)
    else:
        expected = replay(case, saved["route"], entry=entry)
        if single or saved["schema"] == clues.VERSION or entry and "clues" in saved:
            expected = check_clues(case, expected, saved["clues"])
    need(canonical(expected) == canonical(saved), "DESK_MISMATCH")
    return expected
