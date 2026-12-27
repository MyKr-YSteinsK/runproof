"""Carry verified refund originals across shifts using the stock evidence desk."""
from dataclasses import dataclass

from community.openjiuwen import evidence as desk
from . import refund_collection as collection
from .sources import digest, need

SCHEMA = "runproof-refund-relay/v1"


@dataclass(frozen=True)
class Origin:
    """Only the host knows the directory, the operator's note and the independent registration."""
    directory: object
    note: str
    originals: list
    proof: dict
    stages: list
    files: list

    def register(self):
        last = self.stages[-1]
        need(last["expected"] and not last["registration_issues"], "CHECK_REGISTRATION")
        wanted = last["expected"]
        return desk.encode({"references": [[slot, collection.OWNERS[slot], [wanted[slot]], [wanted[slot]]]
                                            for slot in collection.FILES]})

    def binding(self):
        return {**self.proof, "manifest_sha256": self.directory.manifest,
                "directory_sha256": self.directory.pin,
                "collections": [{"sha256": digest(stage), "through": len(stage["items"]),
                                 "registered": bool(stage["expected"])} for stage in self.stages]}


@dataclass(frozen=True)
class Relay:
    origin: Origin
    book: desk.Register
    files: list
    history: list
    batches: list
    result: dict

    @property
    def current(self):
        return self.history[-1]

    @property
    def exhausted(self):
        return not self.current["complete"] and (len(self.batches) >= desk.MAX_ROUNDS
                                                 or len(self.files) >= collection.MAX_FILES)

    def record(self):
        return {"schema": SCHEMA, "source": self.origin.binding(), "register_sha256": self.book.sha256,
                "batches": self.batches, "collection_sha256": digest(self.result),
                "selected": self.result["check"]["selected"], "excluded": self.result["excluded"],
                "matched": self.result["matched"], "complete": self.result["complete"],
                "review": self.result["review"], "missing": self.result["missing"], "limit_reached": self.exhausted,
                "issuer_verified": False, "writes_authorized": False, "provider_requests": 0,
                "refund_attempts": 0, "synthetic": True}

    def extend(self, files, *, parcel=None, dispatch=None, investigate=None):
        """The caller supplies one independently ordered batch. No boundary comes from a saved report."""
        need(self.current["missing"], "ALREADY_COMPLETE")
        need(len(self.batches) < desk.MAX_ROUNDS and len(self.files) + len(files) <= collection.MAX_FILES, "LIMIT")
        prior = [desk.digest(f) for f in self.files]
        added = [desk.digest(f) for f in files]
        need(set(added) - set(prior), "NO_NEW_FILE")
        reply = None
        if parcel is not None:
            issued_in, expected = desk.resolve_reply(parcel, self.history)
            need(list(expected.values()) == added, "WRONG_ORIGINAL")
            reply = {"requested_in": issued_in, "reply_sha256": desk.digest(parcel)}
        checked = desk.advance(self.book, prior + added, self.current, dispatch=dispatch)
        batch = describe(checked, added, previous=digest(self.record()), reply=reply)
        return finish(self.origin, self.book, self.files + files, self.history + [checked],
                      self.batches + [batch], investigate)


def describe(checked, arrivals, *, previous=None, reply=None, adopted=None):
    return {"received_sha256": arrivals, "previous_relay_sha256": previous,
            "adopted_collection_sha256": adopted, "reply": reply,
            "desk_sha256": desk.digest(desk.encode(checked)), "issued": desk.issued(checked)}


def finish(origin, book, files, history, batches, investigate):
    pins = [desk.digest(f) for f in files]
    # Reconstruct the ordinary two-original investigation, independently of the plugin's answers.
    # Any mismatch must stop before the worker gets a business inquiry.
    checked = history[-1]
    need(checked["complete"] == (book.wanted <= set(pins)), "INVENTORY_MISMATCH")
    result = collection.collect(origin.directory, origin.note, origin.originals, pins,
                                investigate=investigate if checked["complete"] else None)
    need(result["expected"] == origin.stages[-1]["expected"]
         and result["check"] == origin.stages[-1]["check"]
         and result["complete"] == checked["complete"]
         and {result["expected"][k] for k in result["missing"]} == {m["sha256"] for m in checked["missing"]}
         and (result["review"] or not checked["review"]), "INVENTORY_MISMATCH")
    return Relay(origin, book, files, history, batches, result)


def adopt(origin, *, dispatch=None, investigate=None):
    """The host has rebuilt the source collections. Preserve their receipts, even a registration-only reply."""
    need(1 <= len(origin.stages) <= 2 and len(origin.files) <= collection.MAX_FILES, "SOURCE_COLLECTIONS")
    raw = origin.register()
    book = desk.Register.load(raw, desk.digest(raw), list(collection.FILES))
    pins = [desk.digest(f) for f in origin.files]
    checked = previous = None
    history, batches = [], []
    start = 0
    for stage in origin.stages:
        through = len(stage["items"])
        need(stage["previous_sha256"] == (digest(previous) if previous else None)
             and [r["sha256"] for r in stage["items"]] == pins[:through], "COLLECTION_ORDER")
        previous = stage
        if not stage["expected"]:
            need(stage["next"] == "registration", "CHECK_REGISTRATION")
            continue
        need(stage["expected"] == origin.stages[-1]["expected"], "REGISTRATION_CHANGED")
        checked = desk.advance(book, pins[:through], checked, dispatch=dispatch)
        need(checked["complete"] == stage["complete"], "INVENTORY_MISMATCH")
        history.append(checked)
        batches.append(describe(checked, pins[start:through], adopted=digest(stage)))
        start = through
    need(start == len(pins), "COLLECTION_ORDER")
    return finish(origin, book, origin.files, history, batches, investigate)
