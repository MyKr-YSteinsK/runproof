"""A single, opt-in pickup. The checked batch, private holder log and portable result stay separate."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_desk_archive as archive
from demo import refund_desk_handoff as handoff, refund_desk_pickup_view as view, refund_desk_recovery as recovery
from demo import refund_desk_holder as private
from demo import refund_desk_review as group, refund_relay_files as files, refund_transfer as transfer
from demo import refund_desk_shift_files as shift
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_arrival, desk_pickup as pickup, desk_rescue, desk_review, desk_shift
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = pickup.SCHEMA


def arguments(cmd, source):
    source.add_argument("--new", action="store_true", help="create a three-request synthetic shift and compare gaps")
    source.add_argument("--example-case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                        help="practice with three or six original synthetic requests")
    source.add_argument("--next", action=io.Once, nargs=2, metavar=("SHIFT", "SHA256"),
                        help="prioritize one original for a verified shift, no archive access by default")
    holder = cmd.add_mutually_exclusive_group()
    holder.add_argument("--sample-archive", action="store_true",
                        help="build a separate synthetic deposit, attempt at most one eligible pickup")
    holder.add_argument("--archive", action=io.Once, nargs=2, metavar=("ARCHIVE", "SHA256"),
                        help="with --next only, use one authorized local synthetic deposit")
    holder.add_argument("--received", action=io.Once, nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="compare a complete handoff already received, no pickup, selection or SDK")
    cmd.add_argument("--select", type=int, action=io.Once, metavar="SLOT",
                     help="with --next, explicitly pick an eligible current file number")


def preview(folder, pin):
    return recovery.WALK + "desk-shift --next " + recovery.identity((folder, pin))


def _example(pair, scratch, progress, checkpoints):
    case, _, guard = handoff.open_case(pair, progress)
    resume = recovery.WALK + "desk-shift --example-case " + recovery.identity(pair)
    checkpoints.remember("case", {"resume": resume}, guard)
    turns = {row["cell"]: row["turn"] for row in case.rows}
    suffix = "-sequence" if len(case.rows) == 6 else "-follow"
    a, b, c = (turns[key + suffix] for key in "ABC")
    first = desk.begin(case, a, "none")
    start = desk.begin(case, b, "ticket")
    docs = [first, start, desk.begin(case, c, "both"), desk.deliver(case, start, a), first]
    entries = []
    for i, doc in enumerate(docs, 1):
        packet = handoff.compose(pair, doc, guard)
        path = scratch / group.name(i)
        io.write_new(path, canonical(packet))
        entries.append((path, digest(packet)))
    items, _ = group.verify(entries, progress)
    inputs = desk_rescue.Inputs(items, desk_review.compare(items))
    report = desk_shift.build(inputs)

    def check():
        guard()
        group.unchanged(entries, progress)

    return shift.Batch(entries, inputs, report, shift.pages(inputs, None, report), check)


@contextmanager
def _selected(batch, choice, progress):
    slot = choice["selected"]["slot"]
    entry = batch.entries[slot - 1]
    progress.update(stage="transfer", slot=slot)
    packet = handoff.read(entry)
    need(packet["record_sha256"] == choice["selected"]["record_sha256"], "PICKUP_RECORD")
    with TemporaryDirectory(prefix=".one-", dir=transfer.output_folder(None).parent) as tmp:
        case, guard = handoff.rebuild(packet, Path(tmp), Path(tmp) / "checked", progress)
        desk.verify(case, packet["record"])
        guard()
        batch.check()
        yield case, packet
        guard()
        batch.check()


def _write(directory, name, value):
    raw = canonical(value)
    path = files.directory(directory) / name
    io.write_new(path, raw)
    need(files.read(path, len(raw)) == raw, "PICKUP_SAVE")


def _check_log(folder, access):
    for key in ("intent", "collection", "result"):
        expected = access[key + "_sha256"]
        raw = files.read(files.directory(folder) / (key + ".json"), desk_shift.LIMIT)
        need(transfer.sha(raw) == expected, "HOLDER_LOG_CHANGED")


def _take(batch, choice, holder, log, channel, progress):
    """Reserve the log before access. Never switch questions, holders or boxes on a failure."""
    with _selected(batch, choice, progress) as (case, packet):
        log.mkdir()
        progress.update(stage="pickup", holder=str(log))
        if holder is None:
            holder = archive.deposit(case, files.directory(log) / "sample")
        doc = packet["record"]
        intent = {"before_sha256": digest(batch.report), "choice": choice, "archive_sha256": holder.pin,
                  "setup_reads": holder.setup_reads, "writes_authorized": False}
        _write(log, "intent.json", intent)
        batch.check()
        collection, raw = holder.take(case, doc)
        _write(log, "collection.json", collection)
        batch.check()
        need(collection["archive_sha256"] == holder.pin and collection["record_before"] == digest(doc)
             and collection["owner"] == doc["waiting"]["to"] and collection["step"] == len(doc["steps"])
             and collection["reference"] == doc["waiting"]["reference"]
             and (raw is not None) == (collection["reason"] == "MATCH")
             and 0 <= collection["reads"] <= collection["attempts"] <= 1, "PICKUP_UNCHECKED")
        updated = None
        if raw is not None:
            need(collection["reads"] == 1, "PICKUP_UNCHECKED")
            progress["stage"] = "pickup_review"
            live = desk.deliver(case, doc, doc["route"]["turn"], channel, supplied=raw)
            verified = desk.verify(case, live)
            updated = {**packet, "record": verified, "record_sha256": digest(verified)}
            need(len(canonical(updated)) <= transfer.LIMIT, "TRANSFER_SIZE")
        return updated, {"folder": str(log), "intent_sha256": digest(intent), "archive": holder.terminal(),
                         "collection": collection, "collection_sha256": digest(collection)}


def _payload(before, report, updated):
    pages = {"report.json": canonical(report), "index.html": view.page(before, report)}
    if updated:
        pages["after.json"] = canonical(updated)
    return pages


def _exact(folder, payload, check_before, progress):
    progress.update(stage="pickup_files")
    expected = set(payload) | {"before"}
    for child in files.directory(folder).iterdir():
        need(child.name in expected, "UNEXPECTED_FILE")
        expected.remove(child.name)
    if expected:
        progress["component"] = min(expected)
        raise ValueError("MISSING_FILE")
    for name, raw in payload.items():
        progress["component"] = name
        need(files.read(folder / name, len(raw)) == raw, "PICKUP_CHANGED")
    progress.pop("component")
    check_before()


def _publish(folder, batch, payload, progress, checkpoints):
    batch.check()
    group.destination(folder).mkdir()
    before = files.directory(folder) / "before"
    group.publish(before, batch.entries, batch.payload, progress, checkpoints, shift.command(before, digest(batch.report)))
    checkpoints.pending = shift.command(folder, transfer.sha(payload["report.json"]))
    for name, raw in payload.items():
        io.write_new(files.directory(folder) / name, raw)
    entries = [(before / group.name(i), pin) for i, (_, pin) in enumerate(batch.entries, 1)]
    _exact(folder, payload, lambda: group.exact(before, entries, batch.payload, progress), progress)
    batch.check()
    # A later guard can still fail. Keep the read-only check until all sources agree.


def _receipt(folder, batch, report, *, checked=False):
    pin = digest(report)
    result = {"status": "PICKUP_CHECKED" if checked else "PICKUP_SAVED", "report_sha256": pin, "report": report,
              "folder": str(folder), "page": str(folder / "index.html"), "check": shift.command(folder, pin),
              "before_check": shift.command(folder / "before", report["before_sha256"]),
              "before_counts": batch.report["counts"], "holder_this_command": None,
              "new_refund_attempts": 0, "sdk_this_command": None, "writes_authorized": False, "provider_requests": 0}
    if supplied := report.get("arrival") or report["after"]:
        entry = folder / "after.json", supplied["handoff_sha256"]
        result["after_check"] = recovery.handoff(entry)["verify"]
    return result


def _arrived(batch, entry, progress):
    """A different investigation can supply business evidence without answering a past question."""
    progress.update(stage="arrival", component="after.json")
    packet = handoff.read(entry)
    doc = packet["record"]
    matching = next((i for i, item in enumerate(batch.inputs.items)
                     if item.record["case_sha256"] == doc["case_sha256"]), None)
    need(matching is not None, "ARRIVAL_OTHER_CASE")
    original = handoff.read(batch.entries[matching])
    need(group.inventory(original) == group.inventory(packet), "PICKUP_ORIGINALS")
    with TemporaryDirectory(prefix=".arrival-", dir=transfer.output_folder(None).parent) as tmp:
        case, guard = handoff.rebuild(packet, Path(tmp), Path(tmp) / "checked", progress)
        verified = desk.verify(case, doc)
        need(verified["route"], "ARRIVAL_NOT_LOCATED")
        item = desk_review.Checked(entry[1], case.row(verified["route"]["turn"])["request"], verified)
        report = desk_arrival.reconcile(batch, item)
        guard()
    progress.pop("component")
    batch.check()
    handoff.unchanged(entry)
    return report, packet


def _rebuild(batch, folder, saved, progress):
    if "arrival" in saved:
        entry = folder / "after.json", saved["arrival"]["handoff_sha256"]
        return _arrived(batch, entry, progress)
    items = batch.inputs.items
    progress["component"] = "report.json"
    choice = pickup.choices(batch.report, items, saved["choice"]["explicit"])
    need(canonical(choice) == canonical(saved["choice"]), "PICKUP_CHOICE")
    updated = None
    if saved["after"] is not None:
        need(choice["selected"], "UNREQUESTED_DELIVERY")
        with _selected(batch, choice, progress) as (case, packet):
            progress["component"] = "after.json"
            updated = handoff.read((folder / "after.json", saved["after"]["handoff_sha256"]))
            need(group.inventory(packet) == group.inventory(updated), "PICKUP_ORIGINALS")
            desk.verify(case, updated["record"])
    return pickup.report(batch.report, items, choice, updated), updated


def receive(folder, saved, progress, holder_logs=None):
    """Recompute the admissible choice before interpreting any claimed delivery."""
    batch = shift.receive((folder / "before", saved["before_sha256"]), progress)
    report, updated = _rebuild(batch, folder, saved, progress)
    progress["component"] = "report.json"
    need(canonical(report) == canonical(saved), "PICKUP_REPORT")
    payload = _payload(batch.report, report, updated)

    def check():
        _exact(folder, payload, batch.check, progress)

    check()
    result = _receipt(folder, batch, report, checked=True)
    if holder_logs:
        result["holder_review"] = private.review(holder_logs, batch, report, check, progress)
    return result


def _execute(args, folder, batch, holder, log, audit, progress, checkpoints):
    items = batch.inputs.items
    batch.check()
    updated = access = None
    with native.session(args.sdk_python, audit) if audit else nullcontext() as channel:
        choice = pickup.choices(batch.report, items, args.select, channel)
        if (holder or args.sample_archive) and choice["selected"]:
            updated, access = _take(batch, choice, holder, log, channel, progress)
    report = pickup.report(batch.report, items, choice, updated)
    need(len(canonical(report)) <= desk_shift.LIMIT, "PICKUP_SIZE")
    receipt = _receipt(folder, batch, report)
    if not (holder or args.sample_archive or args.next):
        receipt["practice"] = preview(folder / "before", digest(batch.report)) + " --sample-archive"
    if audit:
        calls = updated["record"]["dispatches"][-1] if updated else []
        trace = {"report_sha256": digest(report), "priority": choice["priority"], "follow_up": calls}
        _write(audit, "priority.json", trace)
        receipt["sdk_this_command"] = {"audit": str(audit), "calls": 1 + len(calls), "trace_sha256": digest(trace)}
    if access:
        bound = {k: access[k] for k in ("intent_sha256", "collection_sha256")}
        link = {**bound, "report_sha256": digest(report)}
        _write(log, "result.json", link)
        access["result_sha256"] = digest(link)
        access["check"] = private.command(receipt["check"], log, access["result_sha256"])
        receipt["holder_this_command"] = access
        _check_log(log, access)
    _publish(folder, batch, _payload(batch.report, report, updated), progress, checkpoints)
    if access:
        progress["holder_check"] = access["check"]
        _check_log(log, access)
    checkpoints.pending = None
    return receipt


def run(args, progress, checkpoints):
    from demo import refund_desk as desk_host

    need(args.next or not (args.archive or args.received or args.select is not None), "USE_NEXT_SHIFT")
    need(not args.received or (not args.sdk_python and args.select is None), "RECEIVED_READ_ONLY")
    sources = [files.directory(p[0]) for p in (args.next, args.example_case) if p]
    holder = archive.Archive.existing(*args.archive) if args.archive else None
    if holder:
        holder.require_separate(sources, None)
        sources.append(holder.root)
    local = files.ROOT / ".local"
    local.mkdir(exist_ok=True)
    folder = files.destination(args.out or local / ("desk-pickup-" + uuid4().hex), sources)
    recovery.argument(folder)
    log = audit = None
    if holder or args.sample_archive:
        log = files.destination(folder.with_name(folder.name + ".holder"), sources)
    if args.sdk_python:
        audit = files.destination(folder.with_name(folder.name + ".react"), sources)
        try:
            project = setup.layout(setup.ROOT)
        except OSError as exc:
            raise ValueError("SDK_LAYOUT_UNAVAILABLE") from exc
        need(args.sdk_python == project["python"], "USE_PINNED_PROJECT_SDK")
        checkpoints.stage("正在检查本机 openJiuwen。", "Checking local openJiuwen.")
        refund_case.source.check_sdk(args.sdk_python)
    if args.next:
        batch = shift.receive(args.next, progress)
        if args.received:
            report, packet = _arrived(batch, args.received, progress)
            need(len(canonical(report)) <= desk_shift.LIMIT, "PICKUP_SIZE")
            _publish(folder, batch, _payload(batch.report, report, packet), progress, checkpoints)
            handoff.unchanged(args.received)
            checkpoints.pending = None
            return _receipt(folder, batch, report)
        return _execute(args, folder, batch, holder, log, audit, progress, checkpoints)
    pair, attempts = (desk_host.prepare(args, progress, checkpoints, None) if args.new
                      else ((sources[0], args.example_case[1]), 0))
    with TemporaryDirectory(prefix=".pickup-", dir=folder.parent) as tmp:
        batch = _example(pair, Path(tmp), progress, checkpoints)
        result = _execute(args, folder, batch, None, log, audit, progress, checkpoints)
    result.update(case=str(pair[0]), case_sha256=pair[1], new_refund_attempts=attempts)
    return result
