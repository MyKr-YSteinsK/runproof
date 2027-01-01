"""Receive a whole private shift, or independently rebuild one without a participant or SDK."""
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk_choices as choices, refund_desk_coach_sdk as sdk
from demo import refund_desk_follow as follow, refund_desk_pickup as pickup
from demo import refund_desk_holder as private, refund_desk_holder_view as private_view, refund_desk_join as joined
from demo import refund_desk_recovery as recovery, refund_desk_rescue as rescue, refund_desk_retest as single
from demo import refund_desk_review as group, refund_desk_shift_view as view, refund_relay_files as files, verify_refunds
from demo.refund_desk_shift_files import command, pages, restore
from integrations.openjiuwen.inquiry import desk_rescue, desk_review, desk_shift as shift
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-shift", allow_abbrev=False,
                           help="triage checked refunds by request and pick up open conversations after a disconnect")
    refund_case.display_options(cmd)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="a complete desk handoff and independent digest, repeat in order (up to 12)")
    source.add_argument("--join", action="append", nargs=2, metavar=("PICKUP", "SHA256"),
                        help="reconcile 2 to 12 pinned pickup reports from one shift, no archive access")
    for name, help_text in (("review", "a checked desk-review directory"),
                            ("rescue", "a desk-rescue directory before or after review"),
                            ("check", "rebuild a desk-shift directory, never start an SDK or participant")):
        source.add_argument("--" + name, action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"), help=help_text)
    pickup.arguments(cmd, source)
    private.arguments(cmd, source)
    cmd.add_argument("--sdk-python", type=Path, action=io.Once,
                     help="use local openJiuwen for a rescue or one-file decision")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private directory under .local")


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
    private.validate(args)
    if args.what_if:
        need((args.next or args.new or args.example_case) and args.select is None
             and not (args.archive or args.sample_archive or args.holder_log), "BRANCH_READ_ONLY")
    if args.holder_files is not None:
        return private.inventory(args.holder_files, progress)
    if args.join:
        return joined.run(args, progress, checkpoints)
    practice = args.new or args.example_case
    if args.next or practice:
        return pickup.run(args, progress, checkpoints)
    need(not (args.archive or args.sample_archive or args.received or args.select is not None), "USE_NEXT_SHIFT")
    need(not args.check or (not args.out and not args.sdk_python), "CHECK_READ_ONLY")
    dispatched = None
    if args.check:
        folder = files.directory(args.check[0])
        progress["component"] = "report.json"
        saved = single.received((folder / "report.json", args.check[1]), shift.LIMIT)
        if saved["schema"] == pickup.SCHEMA:
            return pickup.receive(folder, saved, progress, args.holder_log)
        need(not args.holder_log, "HOLDER_NEEDS_PICKUP")
        if saved["schema"] == choices.SCHEMA:
            return choices.receive(folder, saved, progress)
        if saved["schema"] == joined.SCHEMA:
            return joined.receive(folder, saved, progress)
        if saved["schema"] == follow.SCHEMA:
            return follow.receive(folder, saved, progress)
        report = restore(folder, saved, progress).report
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
            "preview": pickup.preview(folder, pin), "what_if": pickup.preview(folder, pin) + " --what-if",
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
        if reason == "UNEXPECTED_FILE":
            # Report only a host-defined directory. Never echo an untrusted entry
            # or blame the last report that happened to pass verification.
            part = progress.get("prefix") or "."
        elif part:
            part = progress.get("prefix", "") + part
        result = {"status": "SHIFT_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "component": part, "writes_authorized": False, "provider_requests": 0,
                  "new_refund_attempts": progress.get("attempts", 0), **checkpoints.stopped(progress)}
        if "holder" in progress:
            result.pop("recovery", None)
            result.update(holder=progress["holder"], next="CHECK_HOLDER_BEFORE_RETRY")
            result["holder_files"] = private.inspect_command(progress["holder"])
            if "holder_check" in progress:
                result["holder_check"] = progress["holder_check"]
        if "holder_number" in progress:
            result["holder_number"] = progress["holder_number"]
        if "join_number" in progress:
            result["join_number"] = progress["join_number"]
        if "receipt_number" in progress:
            result["receipt_number"] = progress["receipt_number"]
        if "preview_source" in progress:
            result["preview_source"] = progress["preview_source"]
        if args.holder_log or args.holder_files is not None:
            result.update(next="RECONCILE_HOLDER_LOG", pickup_authorized=False)
    if args.json:
        print(canonical(result).decode())
    elif result["status"] in ("JOIN_CHECKED", "JOIN_SAVED"):
        joined.view.show(result, args.en)
    elif result["status"] in ("FOLLOW_CHECKED", "FOLLOW_SAVED"):
        follow.view.show(result, args.en)
    elif result["status"] in ("CHOICES_CHECKED", "CHOICES_SAVED"):
        choices.view.show(result, args.en)
    elif result["status"] in ("PICKUP_CHECKED", "PICKUP_SAVED"):
        pickup.view.show(result, args.en)
    elif result["status"] == "HOLDER_UNVERIFIED":
        private_view.inventory(result, args.en)
    else:
        view.show(result, args.en)
        if result["status"] == "SHIFT_STOPPED":
            joined.view.stopped(result, args.en)
            follow.view.stopped(result, args.en)
            private_view.stopped(result, args.en)
    if result["status"] == "SHIFT_STOPPED":
        return 3
    if result["status"] == "HOLDER_UNVERIFIED":
        return 2
    return 2 if result["report"]["review"] else 0
