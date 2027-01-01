"""Keep one sealed join and a flat sequence of later handoffs. Never open a holder or start an SDK."""
from uuid import uuid4

from demo import refund_desk_follow_view as view, refund_desk_handoff as handoff, refund_desk_join as joined
from demo import refund_desk_pickup as pickup, refund_desk_recovery as recovery, refund_desk_retest as single
from demo import refund_desk_review as group, refund_desk_shift_files as shift, refund_relay_files as files
from integrations.openjiuwen.inquiry import desk_follow as rules, desk_shift
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = rules.SCHEMA
PARENTS = (joined.SCHEMA, SCHEMA)


def _pages(report, extra):
    return {"report.json": canonical(report), "index.html": view.page(report), **extra}


def _originals(bundle):
    """Only verified entries determine the mapping. A duplicate may leave a gap in the old numbers."""
    slots = {}
    for index, (_, pin) in enumerate(bundle.batch.entries, 1):
        slots.setdefault(pin, index)
    for row in bundle.report["receipts"]:
        if row["slot"]:
            slots[row["handoff_sha256"]] = row["slot"]
    return slots, max([len(bundle.batch.entries), *slots.values()])


def _entry(base, folder, original_count, joined_count, slot, pin):
    if slot <= original_count:
        base = base / "before"
    return (base if slot <= joined_count else folder) / group.name(slot), pin


def _result(folder, bundle, report, slots, joined_count, checked):
    pin = digest(report)
    base = folder / "before"
    result = {"status": "FOLLOW_CHECKED" if checked else "FOLLOW_SAVED", "report_sha256": pin, "report": report,
              "folder": str(folder), "page": str(folder / "index.html"), "check": shift.command(folder, pin),
              "before_check": shift.command(base, report["original_sha256"]), "holder_this_command": None,
              "sdk_this_command": None, "new_refund_attempts": 0, "provider_requests": 0,
              "writes_authorized": False, "pickup_authorized": False}

    def check(slot):
        h = next(k for k, v in slots.items() if v == slot)
        entry = _entry(base, folder, len(bundle.batch.entries), joined_count, slot, h)
        return recovery.handoff(entry)["verify"]

    result["after_check"] = check(report["timeline"][-1]["slot"])
    if report["suggested_slot"]:
        result["suggestion_check"] = check(report["suggested_slot"])
    return result


def receive(folder, saved, progress, *, arrival=None, out=None, checkpoints=None):
    """Rebuild all earlier views before consuming the explicitly supplied new file."""
    continuing = saved["schema"] == SCHEMA
    need(continuing or arrival, "FOLLOW_HANDOFF")
    history = saved["timeline"] if continuing else []
    need(type(history) is list and int(continuing) <= len(history) <= rules.LIMIT, "FOLLOW_COUNT")
    if arrival:
        need(len(history) < rules.LIMIT, "FOLLOW_COUNT")
        target = files.destination(out or files.ROOT / ".local" / ("desk-follow-" + uuid4().hex), [folder])
        recovery.argument(target)
    base = folder / "before" if continuing else folder
    progress["report_folders"] = {base: "before/" if continuing else "",
                                  base / "before": "before/before/" if continuing else "before/"}
    group.checking(base, progress)
    first = single.received((base / "report.json", saved["original_sha256"]), desk_shift.LIMIT) if continuing else saved
    with joined.opened(base, first, progress) as (bundle, check_base, verify):
        slots, joined_count = _originals(bundle)
        count = joined_count
        extra, items = {}, []

        def add(value, supplied=None):
            nonlocal count
            progress.update(receipt_number=len(items) + 1, stage="arrival")
            pin = joined.pin_value(value)
            if pin not in slots:
                count += 1
                slots[pin] = count
            slot = slots[pin]
            entry = supplied or _entry(base, folder, len(bundle.batch.entries), joined_count, slot, pin)
            group.checking(None if supplied else entry[0].parent, progress)
            progress["component"] = "received" if supplied else group.name(slot)
            packet, item = verify(entry)
            items.append(item)
            if slot > joined_count:
                extra[group.name(slot)] = canonical(packet)
            progress.pop("receipt_number")
            group.checking(folder, progress)
            progress["component"] = "report.json"

        check = check_base
        if continuing:
            for row in history:
                add(row["handoff_sha256"])
            prior = rules.build(bundle.batch, bundle.parts, bundle.report, items)
            need(canonical(prior) == canonical(saved), "FOLLOW_REPORT")
            pages = _pages(prior, extra)

            def check():
                pickup.exact(folder, pages, check_base, progress)

            check()
        if arrival:
            add(arrival[1], arrival)
            report = rules.build(bundle.batch, bundle.parts, bundle.report, items)
            need(report["timeline"][-1]["previous_sha256"] == digest(saved), "FOLLOW_PARENT")
    check()
    if not arrival:
        return _result(folder, bundle, prior, slots, joined_count, True)

    def save_join(before):
        return pickup.publish(before, bundle.batch, bundle.payload, progress, checkpoints)

    progress["report_folders"].update({target / "before": "before/", target / "before/before": "before/before/"})
    progress.update(prefix="", component="received")
    handoff.unchanged(arrival)
    pickup.publish_pages(target, _pages(report, extra), save_join, progress, checkpoints)
    progress.update(prefix="", component="received")
    handoff.unchanged(arrival)
    progress.pop("component")
    check()
    result = _result(target, bundle, report, slots, joined_count, False)
    checkpoints.pending = None
    return result
