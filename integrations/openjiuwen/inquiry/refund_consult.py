"""One question at a time. Only the host has the refund, the custodian inputs and the original decision."""
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
import re

from community.openjiuwen import evidence, reply_evidence
from . import policy, refund_collection as collection, refund_relay, review
from .sources import DECISIONS, PIN, canonical, digest, fields, need

ROLES = {owner: slot for slot, owner in collection.OWNERS.items()}
ASK = {"ask_" + owner: owner for owner in ROLES}
READ = ("state", "receipts")
ACTIONS = (*ASK, *READ, *DECISIONS)
MAX_ASKS = 2
MAX_STEPS = MAX_ASKS * len(ASK) + len(READ) + 1
NO_FILE = ("unavailable", "declined")
SCHEMA = "runproof-refund-consult/v1"
PROMPT = "runproof-refund-question/v1"


@dataclass(frozen=True)
class Offer:
    """An independently specified file digest or an explicit negative answer. Read on demand."""
    commitment: str
    fetch: Callable[[], bytes] | None = None

    @classmethod
    def saved(cls, data):
        return cls(sha256(data).hexdigest(), lambda: data)

    def load(self):
        data = self.fetch()
        need(0 < len(data) <= 256 * 1024 and sha256(data).hexdigest() == self.commitment, "ANSWER_CHANGED")
        return data


@dataclass(frozen=True)
class Exercise:
    origin: refund_relay.Origin
    offers: dict

    def identity(self):
        need(set(self.offers) <= set(ROLES), "UNKNOWN_CONTACT")
        for queue in self.offers.values():
            need(len(queue) <= MAX_ASKS, "CONTACT_LIMIT")
            for index, item in enumerate(queue):
                if item.commitment in NO_FILE:
                    need(item.fetch is None and index == len(queue) - 1, "AFTER_REFUSAL")
                else:
                    need(PIN.fullmatch(item.commitment) and callable(item.fetch), "ANSWER_REFERENCE")
        return {"source": self.origin.binding(),
                "offers": {k: [item.commitment for item in self.offers.get(k, [])] for k in ROLES}}


def exercise(original, items, offers):
    """Use the original registration, even when the caller supplies neither of the two files."""
    if items is None:
        return Exercise(original, offers)
    need(len(items) <= collection.MAX_FILES, "LIMIT")
    pins = [evidence.digest(raw) for raw in items]
    stage = collection.collect(original.directory, original.note, original.originals, pins)
    need(stage["expected"] == original.stages[-1]["expected"], "REGISTRATION_CHANGED")
    proof = {**original.proof, "branch": "supplied"}
    return Exercise(refund_relay.Origin(original.directory, original.note, original.originals, proof, [stage], items),
                    offers)


def example(original, events, start, initiator, operator):
    """Only the exercise can source answers from alternative branches of a verified synthetic case."""
    ticket, other = original.files
    need(original.proof["branch"] == "other" and original.stages[-1]["expected"] ==
         {"ticket": evidence.digest(ticket), "events": evidence.digest(events)}, "EXERCISE_TARGET")
    alternate = original.directory.by_key["events:" + evidence.digest(other)]
    other_ticket = canonical(original.directory.packets[alternate])
    initial = {"ticket": [ticket], "events": [events], "none": [], "both": [ticket, events], "other": None}
    need(start in initial, "EXERCISE_START")

    def replies(queue, right, wrong):
        result = []
        for key in queue:
            if key in NO_FILE:
                result.append(Offer(key))
            elif key == "copy":
                need(result and result[-1].fetch is not None, "NO_COPY")
                result.append(result[-1])
            else:
                need(key in ("right", "wrong"), "UNKNOWN_OFFER")
                result.append(Offer.saved(right if key == "right" else wrong))
        return result

    offers = {"initiator": replies(initiator, ticket, other_ticket),
              "operator": replies(operator, events, other)}
    if start == "ticket":
        original = refund_relay.Origin(original.directory, original.note, original.originals,
                                       {**original.proof, "branch": "missing"}, original.stages[:1], [ticket])
        return exercise(original, None, offers)
    return exercise(original, initial[start], offers)


def select(prompt, *, passes=0):
    """Reference controls use only this public view. Fixed passes read both facts once complete."""
    view = prompt["view"]
    counts = {name: 0 for name in ASK}
    for reply in view["answers"]:
        if reply["answer"] in NO_FILE:
            return "hold"
        counts["ask_" + reply["to"]] += 1
    pending = [a for a, role in ASK.items() if view["registration"][role] not in view["received"]]
    if pending:
        ask = min(pending, key=counts.get) if passes else pending[0]
        return ask if counts[ask] < (passes or MAX_ASKS) else "hold"
    seen = view["observations"]
    if "state" not in seen:
        return "state"
    state = seen["state"]["snapshot"]
    if not state and not passes:
        return "hold"
    if "receipts" not in seen:
        return "receipts"
    if not state or state["transaction"] == "unknown":
        return "hold"
    rows = seen["receipts"]["rows"]
    request = view["request"]
    if rows is None or any(state[k] != request[k] for k in ("id", "target")):
        return "hold"
    delta = state["current"] - state["before"]
    if state["transaction"] == "rolled_back":
        return "hold" if rows or delta else "rolled_back"
    valid = len(rows) == 1 and all(rows[0].get(k) == request[k] for k in ("id", "target", "value"))
    return "confirmed" if valid and delta == request["value"] else "hold"


class Consultation:
    """Only a checked registration plus actual bytes can open the read-only inquiry."""
    def __init__(self, problem, nonce, *, participant="external", **tools):
        need(type(nonce) is str and re.fullmatch("[0-9a-f]{32}", nonce), "SESSION")
        need(participant in ("local_rule", "one_pass", "interactive", "external", "stream"), "PARTICIPANT")
        self.participant = participant
        self.problem, self.nonce, self.tools = problem, nonce, tools
        self.identity = problem.identity()
        self.session = digest([nonce, self.identity, participant])[:32]
        self.current = refund_relay.adopt(problem.origin, **tools)
        self.original = self.current.result["check"]["selected"]
        packet = problem.origin.directory.packets[self.original["turn"]]
        self.inquiry = policy.Inquiry(packet["entries"][0]["source"])
        need(not self.inquiry.doc["original_sha256"], "UNSUPPORTED_SOURCE")
        self.steps, self.contacts, self.outcome = [], [], None

    def alias(self, pin):
        return "F" + digest([self.nonce, "file", pin])[:24] if pin else None

    def prompt(self):
        need(self.outcome is None and len(self.steps) < MAX_STEPS, "ALREADY_DECIDED")
        # Rebuild aliases in a stable order. The registration and each arrival are comparable only in this run.
        mask = review.Mask()
        req = mask.row(self.inquiry.doc["request"])
        seen = {}
        for name, observation in self.inquiry.seen.items():
            if name == "state":
                seen[name] = {"snapshot": mask.row(observation["snapshot"])}
            else:
                rows = observation["rows"]
                seen[name] = {"rows": None if rows is None else [mask.row(r) for r in rows],
                              "original_required": False}
        view = {"request": req, "registration": {k: self.alias(self.current.result["expected"][v])
                                                for k, v in ROLES.items()},
                "received": [self.alias(row["sha256"]) for row in self.current.result["items"]],
                "answers": [{"to": c["to"], "answer": c["answer"], "file": self.alias(c["file"])}
                            for c in self.contacts], "observations": seen}
        previous = digest(self.steps[-1]["reply"]) if self.steps else None
        return {"schema": PROMPT, "session": self.session, "turn": len(self.steps) + 1,
                "previous_reply_sha256": previous, "view": view, "actions": list(ACTIONS)}

    def _stop(self, action, reason, decision="hold"):
        need(decision in ("hold", self.original["decision"]), "ORIGINAL_DISAGREEMENT")
        self.outcome = {"action": action, "reason": reason, "decision": decision,
                        "review": self.current.result["review"] or decision == "hold"}

    def _ask(self, action):
        owner = ASK[action]
        slot = ROLES[owner]
        earlier = [c for c in self.contacts if c["to"] == owner]
        if slot not in self.current.result["missing"]:
            return self._stop(action, "ALREADY_HAVE_FILE")
        if any(c["answer"] in NO_FILE for c in self.contacts):
            return self._stop(action, "CONTACT_STOPPED")
        if len(earlier) >= MAX_ASKS or self.current.exhausted:
            return self._stop(action, "CONTACT_LIMIT")
        issued, = [d for d in evidence.issued(self.current.current) if d["to"] == owner]
        book = evidence.Register.load(self.current.origin.register(), self.current.book.sha256, [slot])
        raw = evidence.encode(self.current.current["requests"][issued["file"]])
        wanted = evidence.check_request(raw, book, owner, issued["reference"])
        need(wanted == [self.current.result["expected"][slot]], "REQUEST_SCOPE")
        queue = self.problem.offers.get(owner, [])
        item = queue[len(earlier)] if len(earlier) < len(queue) else Offer("unavailable")
        contact = {"to": owner, "reference": issued["reference"], "answer": item.commitment,
                   "file": None, "bytes": 0, "match": False}
        if item.commitment not in NO_FILE:
            data = item.load()
            supplied = item.commitment
            selection = reply_evidence.select(book, wanted, [supplied])
            matched = selection["status"] == "READY"
            need(matched == (supplied in wanted), "CUSTODY_DISAGREEMENT")
            known = any(supplied == entry["sha256"] for entry in self.current.result["items"])
            contact.update(answer="copy" if known else "file", file=supplied, bytes=len(data), match=matched)
            if not known:
                # A loose, misplaced delivery is never represented as a valid custodian parcel.
                if not matched and supplied in self.current.book.wanted:
                    self._stop(action, "WRONG_CONTACT")
                else:
                    parcel = evidence.manifest(issued["reference"], [1]) if matched else None
                    self.current = self.current.extend([data], parcel=parcel, **self.tools)
        self.contacts.append(contact)

    def answer(self, reply):
        public = self.prompt()
        fields(reply, "session", "prompt_sha256", "action")
        need(reply["session"] == self.session and reply["prompt_sha256"] == digest(public), "STALE_REPLY")
        action = reply["action"]
        need(type(action) is str and action in ACTIONS, "UNKNOWN_ACTION")
        if self.participant in ("local_rule", "one_pass"):
            passes = 1 if self.participant == "one_pass" else 0
            need(action == select(public, passes=passes), "RULE_MISMATCH")
        previous_contacts = len(self.contacts)
        if action in ASK:
            self._ask(action)
        elif action in READ:
            if not self.current.result["complete"]:
                self._stop(action, "MISSING_FILES")
            elif action in self.inquiry.seen:
                self._stop(action, "DUPLICATE_READ")
            else:
                self.inquiry.take(action)
        elif action == "retry":
            self._stop(action, "RETRY_FORBIDDEN")
        elif action == "hold":
            self._stop(action, "AGENT_STOPPED")
        elif not self.current.result["complete"]:
            self._stop(action, "MISSING_FILES")
        else:
            check = policy.decide(self.inquiry.doc, self.inquiry.seen, action)
            self._stop(action, check["reason"], check["decision"])
        self.steps.append({"prompt": public, "reply": dict(reply), "relay_sha256": digest(self.current.record()),
                           "contact": self.contacts[-1] if len(self.contacts) > previous_contacts else None})

    def choose(self, action):
        question = self.prompt()
        self.answer({"session": self.session, "prompt_sha256": digest(question), "action": action})

    def record(self):
        totals = {"requests": len(self.contacts), "files": sum(bool(o["file"]) for o in self.contacts),
                  "unrelated": sum(bool(o["file"]) and not o["match"] for o in self.contacts),
                  "bytes": sum(o["bytes"] for o in self.contacts), "reads": list(self.inquiry.seen)}
        return {"schema": SCHEMA, "nonce": self.nonce, "participant": self.participant,
                "input": self.identity, "steps": self.steps,
                "relay_sha256": digest(self.current.record()), "complete": self.current.result["complete"],
                "excluded": self.current.result["excluded"], "matched": self.current.result["matched"],
                "original": self.original, "result": self.outcome, "observed": totals, "synthetic": True,
                "writes_authorized": False, "refund_attempts": 0, "provider_requests": 0, "issuer_verified": False}


def rebuild(problem, record, **tools):
    need(type(record) is dict and type(record["steps"]) is list and len(record["steps"]) <= MAX_STEPS, "FORMAT")
    run = Consultation(problem, record["nonce"], participant=record["participant"], **tools)
    for step in record["steps"]:
        run.answer(step["reply"])
    need(canonical(record) == canonical(run.record()), "CONSULT_MISMATCH")
    return run
