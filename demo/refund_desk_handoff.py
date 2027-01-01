"""A live desk handoff carries the checked originals and one selected record."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import review_refunds as io
from demo import refund_case, refund_desk_recovery as recovery, refund_relay_files as files
from demo import refund_orders as orders, refund_scenarios, refund_transfer as transfer, refund_trial
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need

SCHEMA = "runproof-refund-desk-transfer/v1"


def open_case(pair, progress):
    folder, pin = pair
    progress["stage"] = "case"
    raw = files.pinned(pair, "case.json")
    if refund_trial.read_json(raw).get("schema") == orders.SCHEMA:
        return orders.open_book(pair, raw)
    before = files.case_files(pair)
    _, saved, primary, source = refund_case.verified_original(folder, pin, progress)

    def guard():
        need(files.case_files(pair) == before, "SOURCE_CHANGED")

    @lru_cache(maxsize=6)
    def at(cell):
        return refund_scenarios.source_pair(source, cell, primary if cell == saved["cell"] else None)

    guard()
    return desk.Originals(pin, saved["cells"], source.events, at), saved["turn"], guard


def compose(pair, record, unchanged):
    """Called only for an explicit full export of an already verified desk position."""
    unchanged()
    saved = refund_trial.read_json(files.pinned(pair, "case.json"))
    need(saved["synthetic"] is True and record["case_sha256"] == pair[1] and record["synthetic"] is True, "DESK_CASE")
    if saved["schema"] == orders.SCHEMA:
        unchanged()
        return dict(schema=orders.TRANSFER, case=saved, record=record, record_sha256=digest(record))
    snapshot = files.case_files(pair)
    packet = {"schema": SCHEMA, "case": saved, "originals": transfer.encode_originals(pair[0], saved),
              "record": record, "record_sha256": digest(record),
              "inventory_sha256": digest(transfer.case_inventory(pair[0], snapshot))}
    need(len(canonical(packet)) <= transfer.LIMIT, "TRANSFER_SIZE")
    unchanged()
    return packet


def send(pair, record, path, unchanged, checkpoints, *, replay=None):
    packet = compose(pair, record, unchanged)
    dest = files.destination(path or files.ROOT / ".local" / ("desk-transfer-" + uuid4().hex + ".json"), [pair[0]])
    commands = recovery.handoff((dest, digest(packet)))
    checkpoints.pending = commands["verify"]
    result = transfer.send(dest, [pair[0]], packet, unchanged)
    if replay is not None:
        restored, _ = receive((dest, digest(packet)), replay, publish=False)
        need(canonical(restored) == canonical(record), "WRONG_OPENING")
        unchanged()
    checkpoints.pending = None
    return {"status": "DESK_SENT", **result, "commands": commands, "record_sha256": packet["record_sha256"],
            "case_sha256": pair[1], "new_refund_attempts": 0, "provider_requests": 0, "writes_authorized": False}


def read(entry):
    path, pin = entry
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    raw = files.read(path, transfer.LIMIT)
    need(transfer.sha(raw) == pin, "WRONG_TRANSFER")
    packet = refund_trial.read_json(raw)
    need(packet.get("schema") not in desk.VERSIONS, "RECORD_NEEDS_CASE")
    if packet.get("schema") == orders.TRANSFER:
        fields(packet, "schema", "case", "record", "record_sha256")
        need(packet["case"]["schema"] == orders.SCHEMA and packet["record"]["schema"] == desk.VERSION,
             "ORDER_FORMAT")
    else:
        fields(packet, "schema", "case", "originals", "record", "record_sha256", "inventory_sha256")
        need(packet["schema"] == SCHEMA and packet["case"]["schema"] == refund_case.SCHEMA, "TRANSFER_FORMAT")
    case, record = packet["case"], packet["record"]
    need(record["schema"] in desk.VERSIONS and case["synthetic"] is True and record["synthetic"] is True,
         "TRANSFER_FORMAT")
    need(len(canonical(record)) <= desk.LIMIT and digest(record) == packet["record_sha256"] and
         record["case_sha256"] == digest(case), "RECORD_BINDING")
    return packet


def unchanged(entry):
    need(transfer.sha(files.read(entry[0], transfer.LIMIT)) == entry[1], "TRANSFER_CHANGED")


def rebuild(packet, scratch, ready, progress):
    """Restore one complete inventory. Call the guard after checking its records."""
    if packet["schema"] == orders.TRANSFER:
        return orders.restore(packet, ready)
    progress["stage"] = "originals"
    source, pair = transfer.restore(packet, scratch, ready)
    snapshot = files.case_files(pair)
    need(digest(transfer.case_inventory(pair[0], snapshot)) == packet["inventory_sha256"], "TRANSFER_FILES")
    case, _, guard = open_case(pair, progress)

    def recheck():
        source.recheck()
        guard()
        need(files.case_files(pair) == snapshot, "SOURCE_CHANGED")

    return case, recheck


def receive(entry, progress, *, publish, for_request=None):
    """Rebuild every file from fixed slots. A read-only check leaves no case behind."""
    progress["stage"] = "transfer"
    packet = read(entry)
    target = transfer.output_folder(None)
    with TemporaryDirectory(prefix=".desk-", dir=target.parent) as name:
        scratch = Path(name)
        ready = scratch / "checked"
        case, recheck = rebuild(packet, scratch, ready, progress)
        progress["stage"] = "replay"
        checked = desk.verify(case, packet["record"])
        if for_request is not None:
            desk.intake.check_request(case, checked, for_request)
        if publish:
            io.write_new(ready / "record.json", canonical(checked))
            need(files.read(ready / "record.json", desk.LIMIT) == canonical(checked), "RECORD_CHANGED")
        recheck()
        unchanged(entry)
        if not publish:
            return checked, None
        progress["stage"] = "save"
        refund_case.experiment.scope(target).mkdir()
        final = target / "checked"
        ready.rename(final)
        return checked, final
