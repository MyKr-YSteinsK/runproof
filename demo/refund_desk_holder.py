"""An explicit, read-only check of three private files. Never inspect a box or use a logged path."""

from community.openjiuwen import review_refunds as io
from demo import refund_desk_archive as archive, refund_desk_handoff as handoff, refund_desk_recovery as recovery
from demo import refund_relay_files as files, refund_transfer as transfer
from integrations.openjiuwen.inquiry import desk_holder as rules
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict

PARTS = ("intent.json", "collection.json", "result.json")
MAX_BYTES = {"intent.json": 64 * 1024, "collection.json": 4096, "result.json": 1024}


def arguments(cmd, source):
    source.add_argument("--holder-files", action=io.Once, metavar="LOG",
                        help="only list which of the three private receipt files exist, without reading their contents")
    cmd.add_argument("--holder-log", action="append", nargs=2, metavar=("LOG", "RESULT_SHA256"),
                     help="with --check, compare a private receipt using a separately saved result digest (up to 12)")


def validate(args):
    if args.holder_log or args.holder_files is not None:
        need(not (args.sdk_python or args.out or args.archive or args.sample_archive or args.received
                  or args.select is not None), "HOLDER_READ_ONLY")
    if args.holder_log:
        need(args.check and len(args.holder_log) <= rules.LIMIT, "HOLDER_NEEDS_CHECK")
        need(all(path and rules.pinned(pin) for path, pin in args.holder_log), "HOLDER_PIN")


def inspect_command(folder):
    return recovery.WALK + "desk-shift --holder-files " + recovery.argument(folder)


def command(check, log, pin):
    return check + " --holder-log " + recovery.identity((log, pin))


def inventory(directory, progress):
    """Unanchored evidence: do not even open a file, let alone print a new digest."""
    progress.update(stage="holder_files")
    folder = files.directory(directory)
    present, missing = [], []
    for name in PARTS:
        progress["component"] = name
        try:
            archive.stamp(folder / name)
        except FileNotFoundError:
            missing.append(name)
        else:
            present.append(name)
    progress.pop("component")
    return {"status": "HOLDER_UNVERIFIED", "present": present, "missing": missing,
            "next": "ASK_FOR_INDEPENDENT_RECEIPT", "pickup_authorized": False,
            "physical_access_verified": False, "new_refund_attempts": 0, "provider_requests": 0,
            "writes_authorized": False, "holder_this_command": None, "sdk_this_command": None}


def _read(folder, name, pin, progress, snapshots):
    progress["component"] = name
    path = folder / name
    try:
        stamp = archive.stamp(path)
        data = files.read(path, MAX_BYTES[name])
    except FileNotFoundError as exc:
        raise ValueError("HOLDER_FILE_MISSING") from exc
    need(transfer.sha(data) == pin, "HOLDER_PIN")
    doc = strict(data)
    need(type(doc) is dict and canonical(doc) == data, "HOLDER_FORMAT")
    snapshots.append((progress["holder_number"], path, stamp, pin))
    return doc


def _one(pair, report, report_pin, packet, progress, snapshots):
    directory, pin = pair
    folder = files.directory(directory)
    link = _read(folder, "result.json", pin, progress, snapshots)
    need(set(link) == {"report_sha256", "intent_sha256", "collection_sha256"}
         and link["report_sha256"] == report_pin and rules.pinned(link["intent_sha256"])
         and rules.pinned(link["collection_sha256"]), "HOLDER_RESULT")
    intent = _read(folder, "intent.json", link["intent_sha256"], progress, snapshots)
    rules.check_intent(report, len(packet["case"]["cells"]), intent)
    log = _read(folder, "collection.json", link["collection_sha256"], progress, snapshots)
    return pin, rules.check_collection(report, packet["record"], intent, log)


def review(pairs, batch, report, check_public, progress):
    """Verify the report first, then each submitted copy, including duplicates, before grouping."""
    progress.update(stage="holder_log", component="report.json")
    choice = report["choice"]
    need("arrival" not in report and choice["selected"], "HOLDER_NO_CHOICE")
    selected = choice["selected"]
    packet = handoff.read(batch.entries[selected["slot"] - 1])
    need(packet["record_sha256"] == selected["record_sha256"], "PICKUP_RECORD")
    pin = digest(report)
    rows, snapshots = [], []
    for number, pair in enumerate(pairs, 1):
        progress.update(holder_number=number, component="result.json")
        rows.append(_one(pair, report, pin, packet, progress, snapshots))
    progress.pop("holder_number")
    progress.pop("component")
    check_public()
    for number, path, stamp, expected in snapshots:
        progress.update(stage="holder_log", holder_number=number, component=path.name)
        need(transfer.sha(files.read(path, MAX_BYTES[path.name])) == expected
             and archive.stamp(path) == stamp, "HOLDER_LOG_CHANGED")
    progress.pop("holder_number")
    progress.pop("component")
    return rules.compare(batch.report, report, rows)
