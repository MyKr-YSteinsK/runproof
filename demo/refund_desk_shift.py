"""Receive a whole private shift, or independently rebuild one without a participant or SDK."""
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk_coach_sdk as sdk
from demo import refund_desk_recovery as recovery, refund_desk_rescue as rescue, refund_desk_retest as single
from demo import refund_desk_review as group, refund_desk_shift_view as view, refund_relay_files as files, verify_refunds
from integrations.openjiuwen.inquiry import desk_rescue, desk_review, desk_shift as shift
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-shift", allow_abbrev=False,
                           help="triage checked refunds by request and pick up open conversations after a disconnect")
    refund_case.display_options(cmd)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="a complete desk handoff and independent digest, repeat in order (up to 12)")
    for name, help_text in (("review", "a checked desk-review directory"),
                            ("rescue", "a desk-rescue directory before or after review"),
                            ("check", "rebuild a desk-shift directory, never start an SDK or participant")):
        source.add_argument("--" + name, action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"), help=help_text)
    cmd.add_argument("--sdk-python", type=Path, action=io.Once,
                     help="replay the new conversations in local openJiuwen (with --rescue only)")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private directory under .local")


def command(folder, pin):
    return recovery.WALK + "desk-shift --check " + recovery.identity((folder, pin))


def pages(inputs, interrupted, report):
    payload = rescue.materials(inputs)
    if interrupted:
        payload["rescue.json"] = canonical(interrupted)
    source = inputs.source or desk_review.compare(inputs.items)
    return {**payload, "report.json": canonical(report), "index.html": view.page(source, report)}


def receive(pair, progress):
    folder = files.directory(pair[0])
    progress["component"] = "report.json"
    saved = single.received((folder / "report.json", pair[1]), shift.LIMIT)
    need(saved["schema"] == shift.SCHEMA, "SHIFT_SCHEMA")
    progress.pop("component")
    interrupted = None
    if saved["rescue_sha256"] is not None:
        progress["component"] = "rescue.json"
        raw = single.received((folder / "rescue.json", saved["rescue_sha256"]), desk_rescue.LIMIT)
        need(raw["schema"] == desk_rescue.SCHEMA, "RESCUE_SCHEMA")
        progress.pop("component")
        entries, inputs = rescue.restore(folder, raw, progress)
        progress["component"] = "rescue.json"
        interrupted = desk_rescue.verify(inputs, raw)
        progress.pop("component")
    else:
        progress["component"] = "report.json"
        pins = saved["inputs"]
        need(pins["a"] is pins["b"] is None and pins["review"] is not None, "SHIFT_INPUT")
        progress.pop("component")
        entries, inputs = rescue.restore(folder, saved, progress)
    progress["component"] = "report.json"
    report = shift.rebuild(inputs, interrupted, saved)
    progress.pop("component")
    group.exact(folder, entries, pages(inputs, interrupted, report), progress)
    return folder, report


def collect(args, progress):
    if args.rescue:
        _, entries, inputs, interrupted, check = rescue.receive(args.rescue, progress)
        return entries, inputs, interrupted, check
    if args.review:
        _, entries, items, _, source, check = group.verify_saved(args.review, progress)
    else:
        entries = args.entry
        items, _ = group.verify(entries, progress)
        source = desk_review.compare(items)

        def check():
            group.unchanged(entries, progress)

    return entries, desk_rescue.Inputs(items, source), None, check


def run(args, progress, checkpoints):
    need(not args.check or (not args.out and not args.sdk_python), "CHECK_READ_ONLY")
    dispatched = None
    if args.check:
        folder, report = receive(args.check, progress)
    else:
        pair = args.review or args.rescue
        sources = [pair[0]] if pair else []
        if args.sdk_python:
            need(args.rescue, "SHIFT_SDK_RESCUE")
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        folder = files.destination(args.out or local / ("desk-shift-" + uuid4().hex), sources)
        recovery.argument(folder)
        if args.sdk_python:
            files.destination(folder.with_name(folder.name + ".react"), sources)
        entries, inputs, interrupted, check = collect(args, progress)
        report = shift.build(inputs, interrupted)
        check()
        if args.sdk_python:
            dispatched = sdk.dispatch(args.sdk_python, folder, inputs.items, check, report, progress, checkpoints,
                                      *shift.dispatch_plan(report))
        payload = pages(inputs, interrupted, report)
        check()
        group.publish(folder, entries, payload, progress, checkpoints, command(folder, digest(report)))
        check()
    pin = digest(report)
    return {"status": "SHIFT_CHECKED" if args.check else "SHIFT_SAVED", "folder": str(folder),
            "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
            "check": command(folder, pin), "sdk_this_command": dispatched, "provider_requests": 0,
            "new_refund_attempts": 0, "writes_authorized": False}


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            result = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        part = progress.get("component")
        if not part and progress.get("slot") and progress["stage"] in ("transfer", "replay", "files"):
            part = group.name(progress["slot"])
        result = {"status": "SHIFT_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "component": part, "writes_authorized": False, "provider_requests": 0, "new_refund_attempts": 0,
                  **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(result).decode())
    else:
        view.show(result, args.en)
    if result["status"] == "SHIFT_STOPPED":
        return 3
    return 2 if result["report"]["review"] else 0
