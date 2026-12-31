"""Replay a hypothetical interruption without creating a real desk-rescue receipt."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_desk_coach as host, refund_desk_coach_sdk as sdk
from demo import refund_desk_drill_view as view, refund_desk_lab_files as bundle, refund_desk_recovery as recovery
from demo import refund_desk_retest as single, refund_desk_review as group
from demo import refund_relay_files as files, refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_drill as drill
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SNAPSHOT = "runproof-desk-drill-snapshot/v1"
SNAPSHOT_LIMIT = 1 << 20


def arguments(modes):
    cmd = modes.add_parser("desk-drill", allow_abbrev=False,
                           help="simulate a pause before one answer and compare taking over with restarting")
    refund_case.display_options(cmd)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="one original desk handoff for --snapshot")
    source.add_argument("--coach", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="use a checked desk-coach with --program and --at")
    source.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="verify a whole drill directory without any participant or SDK")
    cmd.add_argument("--snapshot", action=io.Once, nargs=2, metavar=("FILE", "SHA256"),
                     help="restore the exact position saved in the browser")
    cmd.add_argument("--program", action=io.Once, type=int, help="one-based program in the original replay")
    cmd.add_argument("--at", action=io.Once, type=int, nargs=2, metavar=("HANDOFF_NUMBER", "STEP"))
    cmd.add_argument("--sdk-python", type=Path, action=io.Once, help="run paths with complete records in local openJiuwen")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private directory under .local")
    cmd.set_defaults(lab=None, review=None)


def snapshot(data, source, report):
    return {"schema": SNAPSHOT, "handoff_sha256": data.items[0].handoff_sha256,
            "a": data.a, "coach": source, "report": report}


def options(data, source):
    """Only the live desk gets these controls. Its original independent coach page stays byte stable."""
    choices = []
    for program, test in enumerate(source["programs"], 1):
        row, = test["rows"]
        turns = []
        for step in range(1, len(row["test"]["steps"]) + 1):
            report = drill.build(source, data.items, program, [1, step])
            turns.append({**view.detail(data, report), "snapshot_sha256": digest(snapshot(data, source, report))})
        choices.append(turns)
    return {"schema": SNAPSHOT, "a": data.a, "handoff_sha256": data.items[0].handoff_sha256, "choices": choices}


def restore(args, scratch, progress, checkpoints):
    progress["component"] = "--snapshot"
    saved = single.received(args.snapshot, SNAPSHOT_LIMIT)
    progress.pop("component")
    need(saved["schema"] == SNAPSHOT and saved["handoff_sha256"] == args.entry[0][1], "DRILL_HANDOFF")
    data, source = host.restore_preview(args, scratch, progress, checkpoints, saved, SNAPSHOT_LIMIT, "DRILL_PREVIEW")
    report = drill.rebuild(source, data.items, saved["report"])
    need(canonical(snapshot(data, source, report)) == canonical(saved), "DRILL_PREVIEW")
    return data, source, report


def render(data, source, report):
    return {"report.json": canonical(report), "coach.json": canonical(source),
            "index.html": view.page(data, report)}


def receive(pair, progress):
    folder, data, source, saved = host.read_round(pair, progress, drill.SCHEMA, drill.LIMIT, "DRILL_SCHEMA")
    report = drill.rebuild(source, data.items, saved)
    bundle.exact(folder, render(data, source, report), progress)
    data.check()
    return folder, report


def dispatch(python, folder, data, report, progress, checkpoints):
    ref = report["target"]
    routes, gaps = [], []
    for name in ("resume", "restart"):
        route = report[name]
        position = {"rule": "by-evidence", "branch": name, "slots": ref["slots"],
                    "record_sha256": ref["record_sha256"]}
        if route["status"] == "GAP":
            gaps.append({**position, "reason": route["reason"]})
        else:
            routes.append((position, route))
    return sdk.dispatch(python, folder, data.items, data.check, report, progress, checkpoints, routes, gaps)


def command(folder, pin):
    return recovery.WALK + "desk-drill --check " + recovery.identity((folder, pin))


def run(args, progress, checkpoints):
    need(not args.check or (not args.out and not args.sdk_python), "CHECK_READ_ONLY")
    need(bool(args.coach) == (args.program is not None) == bool(args.at), "DRILL_POSITION")
    need(bool(args.entry) == bool(args.snapshot) and len(args.entry or []) <= 1, "DRILL_HANDOFF")
    dispatched = None
    if args.check:
        folder, report = receive(args.check, progress)
    else:
        if args.sdk_python:
            need(args.sdk_python == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        inputs = [args.coach[0]] if args.coach else []
        folder = files.destination(args.out or local / ("desk-drill-" + uuid4().hex), inputs)
        recovery.argument(folder)
        if args.sdk_python:
            files.destination(folder.with_name(folder.name + ".react"), inputs)
        with TemporaryDirectory(prefix=".drill-", dir=transfer.output_folder(None).parent) as scratch:
            if args.coach:
                _, source, data = host.receive(args.coach, progress)
                report = drill.build(source, data.items, args.program, args.at)
            else:
                data, source, report = restore(args, Path(scratch), progress, checkpoints)
            data.check()
            if args.sdk_python:
                dispatched = dispatch(args.sdk_python, folder, data, report, progress, checkpoints)
            bundle.package(folder, data, render(data, source, report), progress, checkpoints,
                           command(folder, digest(report)))
    pin = digest(report)
    return {"status": "DRILL_CHECKED" if args.check else "DRILL_SAVED", "folder": str(folder),
            "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
            "check": command(folder, pin), "sdk_this_command": dispatched, "provider_requests": 0,
            "new_refund_attempts": 0, "writes_authorized": False}


def failed_input(progress):
    """Name the host's fixed slot or component without displaying untrusted paths."""
    side = progress.get("side")
    name = progress.get("component")
    if side == "review" and progress["stage"] in ("transfer", "files") and progress.get("slot"):
        name = group.name(progress["slot"])
    return f"{side}/{name}" if name and side in bundle.ROLES else name


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            result = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = {"status": "DRILL_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "component": failed_input(progress), "writes_authorized": False, "provider_requests": 0,
                  "new_refund_attempts": 0, **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(result).decode())
    else:
        view.show(result, args.en)
    if result["status"] == "DRILL_STOPPED":
        return 3
    return 2 if result["report"]["review"] else 0
