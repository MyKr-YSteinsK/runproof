"""Recheck pinned returns against one shift, then send only gap counts to the optional local agent."""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from uuid import uuid4

from demo import refund_desk_join_view as view, refund_desk_pickup as pickup, refund_desk_recovery as recovery
from demo import refund_desk_retest as single, refund_desk_review as group, refund_desk_shift_files as shift
from demo import refund_relay_files as files
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_join as rules, desk_shift
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need

SCHEMA = rules.SCHEMA


def _part(number):
    return f"part-{number:02}.json"


def _load(folder, name, pin, progress):
    progress["component"] = name
    saved = single.received((folder / name, pin), desk_shift.LIMIT)
    need(saved["schema"] == pickup.SCHEMA, "JOIN_PICKUP")
    # Validate the return while we still know which input supplied it. It
    # must never participate in slot assignment before this check.
    if "arrival" in saved or saved["after"] is not None:
        pin_value(_returned(saved))
    return saved


def pin_value(value):
    need(type(value) is str and PIN.fullmatch(value), "CHECK_DIGEST")
    return value


def _returned(saved):
    record = saved["arrival"] if "arrival" in saved else saved["after"]
    return record["handoff_sha256"] if record is not None else None


@contextmanager
def _rebuild(origin, reports, progress, *, compact=None):
    """Derive every filename from the pinned parts. No path or slot from a sender is trusted."""
    pins = [_returned(saved) for _, saved in reports]
    checked, contents = {}, {}
    with group.originals(progress) as open_case:
        batch = shift.receive(origin, progress, open_case=open_case)
        slots = rules.numbers(batch.inputs.items, (pin for pin in pins if pin))
        with pickup.verified_returns(batch, progress, open_case=open_case) as verify:
            for i, (folder, saved) in enumerate(reports, 1):
                progress.update(join_number=i, component=_part(i) if compact else "report.json")
                need(saved["before_sha256"] == digest(batch.report), "JOIN_PARENT")
                key = digest(saved)
                if key not in checked:
                    name = "after.json"
                    if compact and (pin := _returned(saved)):
                        slot = slots[pin]
                        folder = compact / "before" if slot <= len(batch.entries) else compact
                        name = group.name(slot)
                    group.checking(folder, progress)
                    report, packet, item = pickup.rebuild(batch, folder, saved, progress, verify, after_name=name)
                    checked[key] = rules.progress(batch.report, report, item)
                    contents[key] = pickup.payload(batch.report, report, packet)
                if not compact:
                    _original(folder, batch, contents[key], progress)
            progress.pop("component", None)
            progress.pop("join_number")
            yield batch, list(checked.values()), contents, verify


def _original(folder, batch, contents, progress):
    """Every physical copy, even a duplicate, must have precisely the verified bytes."""
    parent = folder / "before"
    entries = [(parent / group.name(i), pin) for i, (_, pin) in enumerate(batch.entries, 1)]
    pickup.exact(folder, contents, lambda: group.exact(parent, entries, batch.payload, progress), progress)


def _pages(batch, report, contents):
    pages = {"report.json": canonical(report), "index.html": view.page(batch.report, report)}
    for i, receipt in enumerate(report["receipts"], 1):
        part = contents[receipt["report_sha256"]]
        pages[_part(i)] = part["report.json"]
        if (receipt["slot"] or 0) > len(batch.entries):
            pages[group.name(receipt["slot"])] = part["after.json"]
    return pages


def _result(folder, batch, report, *, checked=False):
    pin = digest(report)
    result = {"status": "JOIN_CHECKED" if checked else "JOIN_SAVED", "report_sha256": pin, "report": report,
              "folder": str(folder), "page": str(folder / "index.html"), "check": shift.command(folder, pin),
              "before_check": shift.command(folder / "before", report["before_sha256"]),
              "before_counts": batch.report["counts"], "holder_this_command": None, "sdk_this_command": None,
              "new_refund_attempts": 0, "provider_requests": 0, "writes_authorized": False, "pickup_authorized": False}
    if slot := report["suggested_slot"]:
        if slot <= len(batch.entries):
            entry = folder / "before" / group.name(slot), batch.entries[slot - 1][1]
        else:
            ref = next(r for r in report["receipts"] if r["slot"] == slot)
            entry = folder / group.name(slot), ref["handoff_sha256"]
        result["suggestion_check"] = recovery.handoff(entry)["verify"]
    return result


@dataclass(frozen=True)
class Bundle:
    batch: shift.Batch
    parts: list
    report: dict
    payload: dict


@contextmanager
def opened(folder, saved, progress):
    """Check a moved bundle without the old folders, SDK, archives, or reporting process."""
    need(saved["schema"] == SCHEMA, "JOIN_REPORT")
    receipts = saved["receipts"]
    need(type(receipts) is list and 1 <= len(receipts) <= rules.LIMIT, "JOIN_COUNT")
    pins = []
    for i, receipt in enumerate(receipts, 1):
        progress["join_number"] = i
        pins.append(pin_value(receipt["report_sha256"]))
    progress.pop("join_number")
    need(pins == sorted(set(pins)), "JOIN_ORDER")
    reports = []
    for i, pin in enumerate(pins, 1):
        progress["join_number"] = i
        reports.append((folder, _load(folder, _part(i), pin, progress)))
    progress.pop("join_number")
    origin = folder / "before", saved["before_sha256"]
    with _rebuild(origin, reports, progress, compact=folder) as (batch, submissions, contents, verify):
        group.checking(folder, progress)
        progress["component"] = "report.json"
        report = rules.build(batch, submissions)
        need(canonical(report) == canonical(saved), "JOIN_REPORT")
        payload = _pages(batch, report, contents)

        def check():
            pickup.exact(folder, payload, batch.check, progress)

        check()
        yield Bundle(batch, submissions, report, payload), check, verify


def receive(folder, saved, progress):
    with opened(folder, saved, progress) as (bundle, _, _):
        return _result(folder, bundle.batch, bundle.report, checked=True)


def run(args, progress, checkpoints):
    need(2 <= len(args.join) <= rules.LIMIT, "JOIN_COUNT")
    need(not (args.archive or args.sample_archive or args.received or args.select is not None), "JOIN_READ_ONLY")
    reports = []
    for i, (path, pin) in enumerate(args.join, 1):
        progress.update(join_number=i, component="report.json")
        source = files.directory(path)
        saved = _load(source, "report.json", pin, progress)
        need(not reports or saved["before_sha256"] == reports[0][1]["before_sha256"], "JOIN_PARENT")
        reports.append((source, saved))
    progress.pop("join_number")
    sources = [path for path, _ in reports]
    folder = files.destination(args.out or files.ROOT / ".local" / ("desk-join-" + uuid4().hex), sources)
    recovery.argument(folder)
    progress["join_number"] = 1
    origin = sources[0] / "before", reports[0][1]["before_sha256"]
    with _rebuild(origin, reports, progress) as (batch, submissions, contents, _):
        def check():
            for i, (path, saved) in enumerate(reports, 1):
                progress["join_number"] = i
                _original(path, batch, contents[digest(saved)], progress)
            progress.pop("join_number")

        check()

    audit = pickup.prepare_sdk(args.sdk_python, folder, sources, checkpoints)
    if audit:
        check()
    with native.session(args.sdk_python, audit) if audit else nullcontext() as channel:
        report = rules.build(batch, submissions, channel)
    result = _result(folder, batch, report)
    result["submitted"] = len(reports)
    if audit:
        trace = {"report_sha256": digest(report), "priority": report["outlook"]["priority"]}
        pickup.write_record(audit, "priority.json", trace)
        result["sdk_this_command"] = {"audit": str(audit), "calls": 1, "trace_sha256": digest(trace)}
        check()
    pickup.publish(folder, batch, _pages(batch, report, contents), progress, checkpoints)
    check()
    checkpoints.pending = None
    return result
