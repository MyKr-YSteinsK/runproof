"""Offline one-reply decisions. Build the plan before looking at any continuation."""
from contextlib import nullcontext

from demo import refund_desk_choices_view as view, refund_desk_handoff as handoff, refund_desk_pickup as pickup
from demo import refund_desk_recovery as recovery, refund_desk_review as group, refund_desk_shift_files as shift
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import desk_branches as rules
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = rules.SCHEMA


def _plan(batch, audit=None, python=None):
    batch.check()
    with native.session(python, audit) if audit else nullcontext() as channel:
        result = rules.forecast(batch, channel)
    batch.check()
    return result


def _pages(report, packet):
    pages = {"report.json": canonical(report), "index.html": view.page(report)}
    if packet is not None:
        pages["after.json"] = canonical(packet)
    return pages


def _result(folder, report, checked):
    pin = digest(report)
    before = folder / "before"
    result = {"status": "CHOICES_CHECKED" if checked else "CHOICES_SAVED",
              "folder": str(folder), "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
              "check": shift.command(folder, pin), "before_check": shift.command(before, report["before_sha256"]),
              "sdk_this_command": None, "holder_this_command": None, "provider_requests": 0,
              "new_refund_attempts": 0, "writes_authorized": False, "pickup_authorized": False}
    if received := report["received"]:
        entry = folder / "after.json", received["arrival"]["handoff_sha256"]
        result["after_check"] = recovery.handoff(entry)["verify"]
    else:
        result["compare"] = pickup.preview(before, report["before_sha256"]) + " --what-if --received HANDOFF SHA256"
    return result


def _save(folder, batch, report, packet, audit, progress, checkpoints, entry=None):
    result = _result(folder, report, False)
    if audit:
        plan = report["forecast"]
        trace = {"forecast_sha256": digest(plan), "dispatches": [plan["priority"], *plan["calls"]]}
        pickup.write_record(audit, "choices.json", trace)
        result["sdk_this_command"] = {"audit": str(audit), "calls": len(trace["dispatches"]),
                                      "trace_sha256": digest(trace)}
    if entry:
        pickup.confirm_incoming(entry, progress)
    pickup.publish(folder, batch, _pages(report, packet), progress, checkpoints)
    if entry:
        pickup.confirm_incoming(entry, progress)
    checkpoints.pending = None
    return result


def exercise(args, folder, batch, case, audit, progress, checkpoints):
    # Only a freshly built, fixed exercise permits the four synthetic continuations.
    plan = _plan(batch, audit, args.sdk_python)
    report = rules.report(batch, plan, example=case)
    return _save(folder, batch, report, None, audit, progress, checkpoints)


def _arrival(batch, plan, entry, restore, progress, *, saved=False):
    progress.update(stage="arrival", component="after.json" if saved else "received")
    with pickup.verified_returns(batch, progress, open_case=restore) as verify:
        packet, item = verify(entry)
        report = rules.report(batch, plan, incoming=item)
    return report, packet


def from_shift(args, folder, source, saved, audit, progress, checkpoints):
    packet = None
    with group.originals(progress) as restore:
        batch = shift.restore(source, saved, progress, open_case=restore)
        plan = _plan(batch, audit, args.sdk_python)
        if args.received:
            report, packet = _arrival(batch, plan, args.received, restore, progress)
        else:
            report = rules.report(batch, plan)
    return _save(folder, batch, report, packet, audit, progress, checkpoints, args.received)


def receive(folder, saved, progress):
    base = folder / "before"
    progress["report_folders"] = {base: "before/"}
    packet = None
    with group.originals(progress) as restore:
        batch = shift.receive((base, saved["before_sha256"]), progress, open_case=restore)
        plan = _plan(batch)
        group.checking(folder, progress)
        progress["component"] = "report.json"
        need(canonical(plan) == canonical(saved["forecast"]) and digest(plan) == saved["forecast_sha256"],
             "BRANCH_FORECAST")
        if saved["practice"] is not None:
            need(saved["received"] is None, "BRANCH_SOURCE")
            case = restore(handoff.read(batch.entries[0]))
            report = rules.report(batch, plan, example=case)
        elif saved["received"] is not None:
            pin = saved["received"]["arrival"]["handoff_sha256"]
            report, packet = _arrival(batch, plan, (folder / "after.json", pin), restore, progress, saved=True)
        else:
            report = rules.report(batch, plan)
    group.checking(folder, progress)
    progress["component"] = "report.json"
    need(canonical(report) == canonical(saved), "BRANCH_REPORT")
    pickup.exact(folder, _pages(report, packet), batch.check, progress)
    return _result(folder, report, True)
