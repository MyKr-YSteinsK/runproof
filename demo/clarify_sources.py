"""Keep the issuing simulator, private files and verified business readback outside the chooser."""
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from community.openjiuwen import evidence, review_refunds as io
from demo import config_save_case as config, refund_case, refund_case_source as source, refund_relay
from demo import refund_relay_files as files
from integrations.openjiuwen.inquiry import config_inbox as inbox, policy, refund_relay as relay
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict


DESK = "runproof-clarify-desk/v1"
# Each position is a separate synthetic save. Do not invent a new version during verification.
MODES = ("keep", "restore", "note", "value", "restore", "keep")


def _settings(folder, pin):
    return inbox.Held.from_case(*config._read_case(folder, pin))


def _save(folder, mode):
    answer = {}
    case, pin = config.create(folder, mode, "missing", None, custodian=answer)
    held = _settings(case, pin)
    receipt = inbox.Capture.parse(files.read(Path(answer["path"]), config.LIMIT))
    need(receipt.pin == answer["sha256"], "CHANGED_CAPTURE")
    raw, selected, _ = inbox.offer(inbox.request([held]), [1], [receipt])
    need(selected == {receipt.pin: receipt.raw}, "WRONG_CAPTURE")
    return {"case": pin, "register": strict(raw)}


def issue(folder, domain, case=None):
    """The only entry point that may create examples. An existing refund case is always read-only."""
    need(domain in ("config", "refund") and (not case or domain == "refund"), "DOMAIN")
    folder.mkdir()
    doc = {"schema": DESK, "domain": domain}
    if domain == "config":
        doc["saves"] = [_save(folder / str(i), mode) for i, mode in enumerate(MODES, 1)]
    else:
        if case:
            _, _, _, original = refund_case.verified_original(files.directory(case[0]), case[1], {})
        else:
            fresh = folder.parent / "original"
            pin = source.start(fresh, None)
            original = source.verified(fresh, pin)
        original.copy(folder / "comparison")
        original.recheck()
        doc["comparison"] = original.summary()
    io.write_new(folder / "desk.json", canonical(doc))
    return digest(doc)


@dataclass(frozen=True)
class Task:
    domain: str
    number: int
    count: int
    request: str
    scope: tuple
    fetch: Callable[[int], bytes]
    accept: Callable[[bytes], dict]
    recheck: Callable[[], None]


def single_read(fetch, count):
    """One attempt per exercise, shared by both selection strategies, even on an I/O error."""
    lock, used = Lock(), False

    def read_once(position):
        nonlocal used
        need(type(position) is int and 1 <= position <= count, "POSITION")
        with lock:
            need(not used, "READ_LIMIT")
            used = True
        return fetch(position)

    return read_once


def _request(book, pending):
    notice, = evidence.issued(pending)
    raw = evidence.encode(pending["requests"][notice["file"]])
    context = book, raw, notice["to"], notice["reference"]
    need(len(evidence.check_request(raw, book, notice["to"], notice["reference"])) == 1, "SINGLE_REQUEST")
    return context


def _configuration(folder, items, number, tools):
    slot = items[number-1]
    case = folder / str(number) / "case"
    held = _settings(case, slot["case"])
    raw = evidence.encode(slot["register"])
    pin = evidence.digest(raw)
    batch = inbox.prepare([held], raw, pin, [])
    held_pin = batch.request["rows"][0]["original"]
    dispatch = tools.get("dispatch")
    first = evidence.advance(batch.book, [held_pin], dispatch=dispatch)
    scope = _request(batch.book, first)
    opened = {}

    def stamp(path):
        # A quick drift check without a second candidate read. The independent audit checks bytes.
        files.directory(path.parent)
        info = path.lstat()
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink

    def fetch(position):
        path = folder / str(position) / "custodian/snapshot.json"
        opened[path] = stamp(path)
        raw = files.read(path, config.LIMIT)
        need(stamp(path) == opened[path], "CANDIDATE_CHANGED")
        return raw

    def accept(content):
        capture = inbox.Capture.parse(content)
        incoming = inbox.prepare([held], raw, pin, [], [capture])
        inquire = tools.get("investigate")
        channel = dict(inquire=lambda _, doc: inquire(doc), engine=policy.FIXTURE) if inquire else {}
        result, _ = inbox.review(incoming, dispatch=dispatch, **channel)
        last = result["rounds"][-1]
        row, = last["rows"]
        need(not last["missing"] and not last["outside"] and row["request"] == held.request_id, "INVENTORY")
        return {"decision": row["status"], "reason": row["reason"], "actions": row.get("steps", []),
                "review": bool(last["pending"]), "after": strict(held.snapshot)["current"]["version"],
                "settings": config.verify(case, held.pin)["after"]}

    def check():
        need(_settings(case, slot["case"]) == held, "CONFIG_CHANGED")
        need(all(stamp(path) == before for path, before in opened.items()), "CANDIDATE_CHANGED")

    return Task("config", number, len(items), held.request_id, scope, single_read(fetch, len(items)), accept, check)


def _refund(folder, description, number, tools):
    comparison = source.verified(folder / "comparison", description["pin"], delivered=description["files"])
    need(canonical(comparison.summary()) == canonical(description), "COMPARISON_CHANGED")
    cells, _ = source.layout(comparison.engine)
    need(type(number) is int and 1 <= number <= len(cells), "TURN")
    cell = cells[number-1]
    investigation = refund_case.investigate(comparison, cell)
    origin = files.case_origin(investigation, {"kind": "comparison", "cell": cell, "branch": "missing",
                                                "source_sha256": comparison.pin})
    initial = relay.adopt(origin, **tools)
    book = evidence.Register.load(origin.register(), initial.book.sha256, ["events"])
    scope = _request(book, initial.current)
    request = initial.result["check"]["selected"]["request"]

    def fetch(position):
        return files.read(comparison.folder / "run/cells" / cells[position-1] / "events.jsonl", source.LIMIT)

    def accept(content):
        parcel = evidence.manifest(scope[3], [1])
        checked = initial.extend([content], parcel=parcel, **tools)
        result = checked.result
        selected = result["check"]["selected"]
        need(result["complete"] and selected["request"] == request, "REFUND_CHANGED")
        return {"decision": selected["decision"], "reason": investigation.subject.decision["finding_at_decision"],
                "actions": result["inquiry"], "review": result["review"], "after_close": selected["after_close"],
                "cell": cell}

    return Task("refund", number, len(cells), request, scope, single_read(fetch, len(cells)), accept, comparison.recheck)


def read(folder, pin):
    raw = files.pinned((folder, pin), "desk.json")
    doc = strict(raw)
    need(canonical(doc) == raw and doc["schema"] == DESK, "DESK_FORMAT")
    if doc["domain"] == "refund":
        need(folder.is_relative_to(source.six.REHEARSAL_ROOT), "REFUND_DESK_SCOPE")
        need(set(doc) == {"schema", "domain", "comparison"}, "DESK_FORMAT")
        source.contents(folder, {"desk.json", "comparison"})
    else:
        need(set(doc) == {"schema", "domain", "saves"} and doc["domain"] == "config" and
             type(doc["saves"]) is list and len(doc["saves"]) == len(MODES), "DESK_FORMAT")
        source.contents(folder, {"desk.json", *(str(i) for i in range(1, len(MODES)+1))})
        for item in doc["saves"]:
            need(type(item) is dict and set(item) == {"case", "register"} and type(item["case"]) is str
                 and PIN.fullmatch(item["case"]) and type(item["register"]) is dict,
                 "CASE_ANCHOR")
        need(len({item["case"] for item in doc["saves"]}) == len(MODES), "REPEATED_CASE")
    return doc


def deposits(folder, pin):
    """Project the original deposit records. Never open the candidates to rebuild a missing index."""
    doc = read(folder, pin)
    if doc["domain"] == "refund":
        item = doc["comparison"]
        cells, _ = source.layout(item["engine"])
        return [item["files"][f"run/cells/{cell}/events.jsonl"] for cell in cells]
    recorded = []
    for save in doc["saves"]:
        rows = evidence.load_rows(evidence.encode(save["register"]))
        need(len(rows) == 1, "DEPOSIT_REGISTER")
        _, owner, previous, current = rows[0]
        # At deposit, one actual snapshot was added to the request's original record.
        added = set(current) - set(previous)
        need(owner == "config" and len(previous) == 1 and len(current) == 2 and len(added) == 1,
             "DEPOSIT_REGISTER")
        recorded.append(added.pop())
    return recorded


def audit_saves(folder, pin):
    """A separate verifier with access to all sources. Never part of a candidate selection."""
    doc = read(folder, pin)
    seen = set()
    for index, (item, mode) in enumerate(zip(doc["saves"], MODES, strict=True), 1):
        slot = folder / str(index)
        source.contents(slot, {"case", "custodian"})
        source.contents(slot / "custodian", {"snapshot.json"})
        data, checked = config._read_case(slot / "case", item["case"])
        held = inbox.Held.from_case(data, checked)
        need(checked["after"] == mode and held.request_id not in seen, "SAVE_ORDER")
        seen.add(held.request_id)
        shot = inbox.Capture.parse(files.read(slot / "custodian/snapshot.json", config.LIMIT))
        raw, selected, _ = inbox.offer(inbox.request([held]), [1], [shot])
        need(selected == {shot.pin: shot.raw} and evidence.encode(item["register"]) == raw, "CAPTURE_REGISTER")
    read(folder, pin)


def task(folder, pin, number, channel, calls):
    doc = read(folder, pin)
    tools = refund_relay.review_tools(channel, calls)
    if doc["domain"] == "config":
        need(type(number) is int and 1 <= number <= len(MODES), "TURN")
        return _configuration(folder, doc["saves"], number, tools)
    return _refund(folder, doc["comparison"], number, tools)
