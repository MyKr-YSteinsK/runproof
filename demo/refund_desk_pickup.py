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
from integrations.openjiuwen.inquiry import desk_arrival, desk_branches, desk_pickup as pickup, desk_rescue, desk_review, desk_shift
from integrations.openjiuwen.inquiry import refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = pickup.SCHEMA


def arguments(cmd, source):
    source.add_argument("--new", action="store_true", help="create a three-request synthetic shift and compare gaps")
    source.add_argument("--example-case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                        help="practice with three or six original synthetic requests")
    source.add_argument("--next", action=io.Once, nargs=2, metavar=("SHIFT", "SHA256"),
                        help="prioritize a verified shift, or pass a joined or later report with --received")
    cmd.add_argument("--what-if", action="store_true",
                     help="compare the next action per answer with --new, --example-case or --next SHIFT SHA256")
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


def confirm_incoming(entry, progress):
    """The operator's input can change independently of the saved after.json."""
    progress.update(stage="arrival", prefix="", component="received")
    handoff.unchanged(entry)
    progress.pop("component")


def _example(pair, scratch, progress, checkpoints, *, tied=False):
    case, _, guard = handoff.open_case(pair, progress)
    resume = recovery.WALK + "desk-shift --example-case " + recovery.identity(pair)
    if tied:
        resume += " --what-if"
    checkpoints.remember("case", {"resume": resume}, guard)
    a, b, c = desk_branches.turns(case)
    first = desk.begin(case, a, "ticket" if tied else "none")
    start = desk.begin(case, b, "ticket")
    third = desk.begin(case, c, "ticket" if tied else "both")
    docs = [first, start, third, desk.deliver(case, start, a), first]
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

    return shift.Batch(entries, inputs, report, shift.pages(inputs, None, report), check), case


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


def write_record(directory, name, value):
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
        write_record(log, "intent.json", intent)
        batch.check()
        collection, raw = holder.take(case, doc)
        write_record(log, "collection.json", collection)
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


def payload(before, report, updated):
    pages = {"report.json": canonical(report), "index.html": view.page(before, report)}
    if updated:
        pages["after.json"] = canonical(updated)
    return pages


def exact(folder, payload, check_before, progress):
    group.checking(folder, progress)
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


def publish_pages(folder, payload, save_parent, progress, checkpoints):
    """Keep a read-only recovery command for the outermost completed directory."""
    group.destination(folder).mkdir()
    check_before = save_parent(files.directory(folder) / "before")
    checkpoints.pending = shift.command(folder, transfer.sha(payload["report.json"]))
    for name, raw in payload.items():
        io.write_new(files.directory(folder) / name, raw)

    def check():
        exact(folder, payload, check_before, progress)

    check()
    return check


def publish(folder, batch, payload, progress, checkpoints):
    def save_parent(before):
        group.publish(before, batch.entries, batch.payload, progress, checkpoints, shift.command(before, digest(batch.report)))
        entries = [(before / group.name(i), pin) for i, (_, pin) in enumerate(batch.entries, 1)]
        return lambda: group.exact(before, entries, batch.payload, progress)

    batch.check()
    check = publish_pages(folder, payload, save_parent, progress, checkpoints)
    batch.check()
    # A later guard can still fail. Keep the read-only check until all sources agree.
    return check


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


@contextmanager
def verified_returns(batch, progress, *, open_case=None):
    """Restore each distinct original inventory once per command. Verify every returned record."""
    with group.originals(progress) if open_case is None else nullcontext(open_case) as restore:
        def verify(entry, slot=None):
            packet = handoff.read(entry)
            doc = packet["record"]
            if slot is None:
                slot = next((i for i, item in enumerate(batch.inputs.items, 1)
                             if item.record["case_sha256"] == doc["case_sha256"]), None)
                need(slot, "ARRIVAL_OTHER_CASE")
            original = handoff.read(batch.entries[slot - 1])
            # Never use an asserted case ID or inventory digest as the cache key.
            need(group.inventory(packet) == group.inventory(original), "PICKUP_ORIGINALS")
            case = restore(original)
            verified = desk.verify(case, doc)
            need(verified["route"], "ARRIVAL_NOT_LOCATED")
            item = desk_review.Checked(entry[1], case.row(verified["route"]["turn"])["request"], verified)
            handoff.unchanged(entry)
            return packet, item

        yield verify
    batch.check()


def rebuild(batch, folder, saved, progress, verify, *, after_name="after.json"):
    """Reconstruct one pinned report from its shared parent and a host-named optional return."""
    need(saved["schema"] == SCHEMA, "PICKUP_SCHEMA")
    need(saved["before_sha256"] == digest(batch.report), "PICKUP_PARENT")
    updated = item = None
    if "arrival" in saved:
        progress.update(stage="arrival", component=after_name)
        updated, item = verify((folder / after_name, saved["arrival"]["handoff_sha256"]))
        report = desk_arrival.reconcile(batch, item)
    else:
        items = batch.inputs.items
        progress["component"] = "report.json"
        choice = pickup.choices(batch.report, items, saved["choice"]["explicit"])
        need(canonical(choice) == canonical(saved["choice"]), "PICKUP_CHOICE")
        if saved["after"] is not None:
            need(choice["selected"], "UNREQUESTED_DELIVERY")
            progress["component"] = after_name
            updated, item = verify((folder / after_name, saved["after"]["handoff_sha256"]), choice["selected"]["slot"])
        report = pickup.report(batch.report, items, choice, updated)
    progress["component"] = "report.json"
    need(canonical(report) == canonical(saved), "PICKUP_REPORT")
    return report, updated, item


def receive(folder, saved, progress, holder_logs=None):
    """Recompute the admissible choice before interpreting any claimed delivery."""
    batch = shift.receive((folder / "before", saved["before_sha256"]), progress)
    with verified_returns(batch, progress) as verify:
        report, updated, _ = rebuild(batch, folder, saved, progress, verify)
    pages = payload(batch.report, report, updated)

    def check():
        exact(folder, pages, batch.check, progress)

    try:
        check()
    except ValueError as exc:
        if (str(exc) == "PICKUP_CHANGED" and progress.get("component") == "index.html"
                and not holder_logs and not updated and report["choice"]["selected"] is None):
            # Only a read-only preview can be recreated from this parent. Never
            # repeat a selection, ask for access or trust the rejected page.
            batch.check()
            parent = folder / "before"
            progress["component"] = "index.html"
            progress["preview_source"] = {"check": shift.command(parent, report["before_sha256"]),
                                          "rebuild": preview(parent, report["before_sha256"])}
        raise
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
        write_record(audit, "priority.json", trace)
        receipt["sdk_this_command"] = {"audit": str(audit), "calls": 1 + len(calls), "trace_sha256": digest(trace)}
    if access:
        bound = {k: access[k] for k in ("intent_sha256", "collection_sha256")}
        link = {**bound, "report_sha256": digest(report)}
        write_record(log, "result.json", link)
        access["result_sha256"] = digest(link)
        access["check"] = private.command(receipt["check"], log, access["result_sha256"])
        receipt["holder_this_command"] = access
        _check_log(log, access)
    publish(folder, batch, payload(batch.report, report, updated), progress, checkpoints)
    if access:
        progress["holder_check"] = access["check"]
        _check_log(log, access)
    checkpoints.pending = None
    return receipt


def prepare_sdk(python, folder, sources, checkpoints):
    if not python:
        return None
    audit = files.destination(folder.with_name(folder.name + ".react"), sources)
    try:
        project = setup.layout(setup.ROOT)
    except OSError as exc:
        raise ValueError("SDK_LAYOUT_UNAVAILABLE") from exc
    need(python == project["python"], "USE_PINNED_PROJECT_SDK")
    checkpoints.stage("正在检查本机 openJiuwen。", "Checking local openJiuwen.")
    refund_case.source.check_sdk(python)
    return audit


def run(args, progress, checkpoints):
    from demo import refund_desk as desk_host, refund_desk_choices as choices, refund_desk_follow as follow

    need(args.next or not (args.archive or args.received or args.select is not None), "USE_NEXT_SHIFT")
    need(not args.received or (not args.sdk_python and args.select is None), "RECEIVED_READ_ONLY")
    if args.next:
        source, saved = shift.load(args.next, progress)
        if saved["schema"] in follow.PARENTS:
            need(not args.what_if, "BRANCH_NEEDS_SHIFT")
            need(args.received, "FOLLOW_HANDOFF")
            return follow.receive(source, saved, progress, arrival=args.received, out=args.out, checkpoints=checkpoints)
        need(saved["schema"] == desk_shift.SCHEMA, "SHIFT_SCHEMA")
    sources = [files.directory(p[0]) for p in (args.next, args.example_case) if p]
    holder = archive.Archive.existing(*args.archive) if args.archive else None
    if holder:
        holder.require_separate(sources, None)
        sources.append(holder.root)
    local = files.ROOT / ".local"
    local.mkdir(exist_ok=True)
    prefix = "desk-choices-" if args.what_if else "desk-pickup-"
    folder = files.destination(args.out or local / (prefix + uuid4().hex), sources)
    recovery.argument(folder)
    log = None
    if holder or args.sample_archive:
        log = files.destination(folder.with_name(folder.name + ".holder"), sources)
    audit = prepare_sdk(args.sdk_python, folder, sources, checkpoints)
    if args.next:
        if args.what_if:
            return choices.from_shift(args, folder, source, saved, audit, progress, checkpoints)
        batch = shift.restore(source, saved, progress)
        if args.received:
            progress.update(stage="arrival", component="received")
            with verified_returns(batch, progress) as verify:
                packet, item = verify(args.received)
                report = desk_arrival.reconcile(batch, item)
            need(len(canonical(report)) <= desk_shift.LIMIT, "PICKUP_SIZE")
            confirm_incoming(args.received, progress)
            publish(folder, batch, payload(batch.report, report, packet), progress, checkpoints)
            confirm_incoming(args.received, progress)
            checkpoints.pending = None
            return _receipt(folder, batch, report)
        return _execute(args, folder, batch, holder, log, audit, progress, checkpoints)
    pair, attempts = (desk_host.prepare(args, progress, checkpoints, None) if args.new
                      else ((sources[0], args.example_case[1]), 0))
    with TemporaryDirectory(prefix=".pickup-", dir=folder.parent) as tmp:
        batch, case = _example(pair, Path(tmp), progress, checkpoints, tied=args.what_if)
        if args.what_if:
            result = choices.exercise(args, folder, batch, case, audit, progress, checkpoints)
        else:
            result = _execute(args, folder, batch, None, log, audit, progress, checkpoints)
    result.update(case=str(pair[0]), case_sha256=pair[1], new_refund_attempts=attempts)
    return result
