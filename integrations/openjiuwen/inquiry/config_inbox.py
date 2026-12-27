"""Match new captures to existing saves before running any business inquiry."""
from dataclasses import dataclass
from hashlib import sha256

from community.openjiuwen import evidence as desk
from integrations.config_center import save_evidence
from . import config_history, policy, ticket
from .sources import PIN, digest, fields, need, strict


REQUEST = "runproof-config-lookup/v1"
REPORT = "runproof-config-inbox/v1"
MAX_CASES, MAX_FILES = 8, 24
HOLDER = "config"


def lookup(data):
    """Both parties can compute this without trading the request body or setting values."""
    return digest([REQUEST, data["target"], data["operation"]])


@dataclass(frozen=True)
class Held:
    pin: str
    intent: bytes
    snapshot: bytes
    packet: dict

    @classmethod
    def from_case(cls, files, verified):
        need(verified["receipt"] == "missing", "RECEIPT_ALREADY_PRESENT")
        return cls(verified["case_sha256"], files["intent.json"], files["snapshot.json"],
                   strict(files["capture-ticket.json"]))

    @property
    def request_id(self):
        return self.packet["entries"][-1]["source"]["request"]["id"]


@dataclass(frozen=True)
class Capture:
    raw: bytes
    pin: str
    key: str

    @classmethod
    def parse(cls, raw):
        need(type(raw) is bytes and 0 < len(raw) <= save_evidence.MAX_ARTIFACT_BYTES, "CAPTURE_SIZE")
        shot = save_evidence._snapshot(save_evidence._parse_file(raw))
        return cls(raw, sha256(raw).hexdigest(), lookup(shot))


def validate_request(doc):
    fields(doc, "schema", "basis", "rows", "writes_authorized")
    need(doc["schema"] == REQUEST and doc["writes_authorized"] is False, "REQUEST")
    rows = doc["rows"]
    need(type(rows) is list and 1 <= len(rows) <= MAX_CASES, "CASE_COUNT")
    for row in rows:
        fields(row, "key", "original")
    for key in ("key", "original"):
        pins = [r[key] for r in rows]
        need(all(type(p) is str and PIN.fullmatch(p) for p in [doc["basis"], *pins]), "REQUEST_PIN")
        need(len(set(pins)) == len(rows), "REPEATED_CASE")
    return rows


def request(cases):
    rows = []
    need(len({c.request_id for c in cases}) == len(cases), "REPEATED_CASE")
    for case in cases:
        entries = ticket.verify(case.packet)["entries"]
        need(len(entries) == 1 and entries[0]["origin"]["reason"] == "ORIGINAL_RECEIPT_MISSING", "HELD_CAPTURE")
        config_history.Originals(case.intent, case.snapshot).recheck(entries)
        rows.append({"key": lookup(strict(case.intent)), "original": sha256(case.snapshot).hexdigest()})
    doc = {"schema": REQUEST, "basis": digest([c.pin for c in cases]), "rows": rows, "writes_authorized": False}
    validate_request(doc)
    return doc


def _label(request_pin, number):
    return digest([request_pin, number])


def scope(doc, allowed):
    rows = validate_request(doc)
    need(allowed and all(type(i) is int and 1 <= i <= len(rows) for i in allowed)
         and len(allowed) == len(set(allowed)), "ROW_SCOPE")
    return rows


def offer(doc, allowed, candidates):
    """The custodian is told the scope separately. Selection metadata stays on its side."""
    rows = scope(doc, allowed)
    need(len(candidates) <= MAX_FILES, "FILE_COUNT")
    by_key = {r["key"]: i for i, r in enumerate(rows, 1)}
    groups = {i: set() for i in allowed}
    private, selected = [], {}
    for i, shot in enumerate(candidates, 1):
        slot = by_key.get(shot.key)
        if slot is None or slot not in groups:
            reason = "OUTSIDE"
        elif shot.pin == rows[slot - 1]["original"]:
            reason = "ORIGINAL"
        elif shot.pin in selected:
            reason = "COPY"
        else:
            reason = "SELECTED"
            groups[slot].add(shot.pin)
            selected[shot.pin] = shot.raw
        private.append({"position": i, "result": reason})
    pin, references = digest(doc), []
    for i, row in enumerate(rows, 1):
        old = [row["original"]]
        references.append([_label(pin, i), HOLDER if i in groups else "unknown",
                           old, old + sorted(groups.get(i, ()))])
    raw = desk.encode({"references": references})
    desk.load_rows(raw)
    return raw, selected, private


def register(doc, raw, expected):
    """Rebind every row. A new trusted digest alone cannot move the old snapshot or shrink the queue."""
    need(sha256(raw).hexdigest() == expected, "WRONG_REGISTER")
    refs = desk.load_rows(raw)
    rows = validate_request(doc)
    need(len(refs) == len(rows), "CHANGED_SCOPE")
    labels, seen = [], set()
    pin = digest(doc)
    for n, (row, (label, owner, old, new)) in enumerate(zip(rows, refs), 1):
        need(label == _label(pin, n) and old == [row["original"]] and new[:1] == old, "CHANGED_SCOPE")
        need(owner == HOLDER or (owner == "unknown" and old == new), "ROW_SCOPE")
        need(not seen.intersection(new) and new[1:] == sorted(new[1:]), "DUPLICATE_OR_UNSORTED")
        seen.update(new)
        labels.append(label)
    return desk.Register.load(raw, expected, labels)


def _review(case, raw):
    files = config_history.Originals(case.intent, raw, (case.snapshot,))
    source, ref = files.project()
    need(ref["reason"] not in ("TARGET_MISMATCH", "ORIGINAL_REQUEST_MISMATCH"), "MISASSIGNED_CAPTURE")
    try:
        observations = files.recheck([*case.packet["entries"], {"origin": ref, "source": source}])
    except config_history.Conflict as conflict:
        return {"reason": str(conflict), "version": conflict.version}, None
    observed = observations[-1]
    return observed, (source, ref, files)


def _decide(case, expected, available, unlisted, owner):
    missing = [p for p in expected if p not in available]
    probes = {p: _review(case, available[p].raw) for p in expected if p in available}
    observations = [dict(info, sha256=p) for p, (info, _) in probes.items()]
    details = {"missing": missing, "outside": unlisted, "observations": observations}
    # No capture time can be inferred from the register or the order of delivery.
    if owner == "unknown":
        reason = "NO_GRANT"
    elif unlisted:
        reason = "UNREGISTERED_CAPTURE"
    elif any(data is None for _, data in probes.values()):
        reason = next(info["reason"] for info, data in probes.values() if data is None)
    elif missing:
        reason = "MISSING_CAPTURE"
    elif not expected:
        reason = "NO_NEW_CAPTURE"
    elif len(expected) > 1:
        reason = "MULTIPLE_CAPTURES"
    elif observations[0]["status"] == "NEEDS_REVIEW":
        reason = observations[0]["reason"]
    else:
        return details, probes[expected[0]][1]
    return dict(details, reason=reason), None


@dataclass(frozen=True)
class Batch:
    cases: tuple[Held, ...]
    request: dict
    book: desk.Register
    deliveries: tuple[tuple[Capture, ...], ...]


def prepare(cases, raw, pin, now, later=()):
    """Check both deliveries before starting a worker or creating a destination."""
    need(len(now) + len(later) <= MAX_FILES, "FILE_COUNT")
    doc = request(cases)
    book = register(doc, raw, pin)
    keys = [r["key"] for r in doc["rows"]]
    for item in (*now, *later):
        for pos in book.locations.get(item.pin, []):
            need(item.key == keys[pos - 1], "MISASSIGNED_CAPTURE")
    deliveries = (tuple(now), tuple(later)) if later else (tuple(now),)
    return Batch(tuple(cases), doc, book, deliveries)


def review(batch, *, dispatch=None, inquire=None, engine=policy.ADAPTIVE):
    """Agent gets the plugin projection and only unambiguous eligible readbacks. Replay every step."""
    need(engine in (policy.ADAPTIVE, policy.FIXTURE), "ENGINE")
    need((inquire is not None) == (engine == policy.FIXTURE), "ENGINE")
    cases, doc, book = batch.cases, batch.request, batch.book
    originals = [r["original"] for r in doc["rows"]]
    keys = [r["key"] for r in doc["rows"]]
    rounds, tickets, delivered = [], {}, []
    for additions in batch.deliveries:
        start = len(originals) + len(delivered)
        delivered.extend(additions)
        pins = originals + [s.pin for s in delivered]
        evidence = desk.evaluate(book, pins, start, dispatch)
        available = {s.pin: s for s in delivered}
        missing = [item["sha256"] for item in evidence["missing"]]
        rows, queried = [], []
        for i, (case, slot) in enumerate(zip(cases, book.references), 1):
            extras = [k for k, s in enumerate(delivered, 1) if s.key == keys[i - 1] and s.pin not in book.wanted]
            details, work = _decide(case, slot[3][1:], available, extras, slot[1])
            row = {"slot": i, "request": case.request_id, "initial_ticket": digest(case.packet),
                   "original": originals[i - 1],
                   "initial": case.packet["entries"][-1]["handoff"]["status"], "ticket": None,
                   "expected": slot[3][1:], "status": "NEEDS_REVIEW", **details}
            if work is not None:
                source, origin, files = work
                if i not in tickets:
                    proposal = inquire(i, source) if inquire else None
                    need(engine != policy.FIXTURE or type(proposal) is dict and proposal.get("engine") == engine,
                         "SDK_INQUIRY_MISSING")
                    packet = ticket.issue(source, report=proposal, previous=case.packet, origin=origin, originals=files)
                    tickets[i] = packet
                    queried.append(i)
                packet = tickets[i]
                info = ticket.summary(packet, originals=files)
                need(info["scope"] == "ALL_CONFIG_ORIGINALS_RECHECKED", "INQUIRY_SCOPE")
                row.update(ticket=digest(packet), reason=origin["reason"], steps=[
                    step["action"] for step in packet["entries"][-1]["report"]["steps"]])
                if not info["assessment"]["review"]:
                    row["status"] = info["observations"][-1]["status"]
            rows.append(row)
        need(set(missing) == {p for row in rows for p in row["missing"]}, "INVENTORY_MISMATCH")
        confirmed = sum(row["status"] == "CONFIRMED_COMMITTED" for row in rows)
        items = evidence["items"][len(originals):]
        rounds.append({"through": len(delivered), "missing": missing, "rows": rows, "queried": queried,
                       "confirmed": confirmed, "pending": sum(row["status"] == "NEEDS_REVIEW" for row in rows),
                       "outside": sum(item["kind"] != "MATCH" for item in items),
                       "copies": sum(item["copy_of"] is not None for item in items),
                       "evidence": evidence})
    return {"schema": REPORT, "case_pins": [c.pin for c in cases], "register_sha256": book.sha256,
            "request_sha256": digest(doc), "engine": engine, "rounds": rounds, "provider_requests": 0,
            "issuer_verified": False, "writes_authorized": False}, tickets
