"""Replay one real decision with its history, on its own and under the saved alternate session."""
from dataclasses import replace
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk_coach as host, refund_desk_context_view as view
from demo import refund_desk_lab_files as bundle, refund_desk_recovery as recovery, refund_desk_retest as single
from demo import refund_relay_files as files, refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_bench as bench, desk_coach as coach, desk_context as context
from integrations.openjiuwen.inquiry import desk_review, desk_retest, refund_context as public
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SNAPSHOT = "runproof-desk-context-snapshot/v1"
SNAPSHOT_LIMIT = 2 << 20


def arguments(modes):
    cmd = modes.add_parser("desk-context", allow_abbrev=False,
                           help="repeat a decision with and without its exact conversation")
    refund_case.display_options(cmd)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--new", action="store_true", help="start with three synthetic requests once")
    source.add_argument("--example-case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                        help="use a checked synthetic case without generating another refund")
    source.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="start from checked handoffs, up to 12")
    source.add_argument("--coach", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="use an entire desk-coach with --program and --at")
    source.add_argument("--reuse", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="give a new candidate the exact target of a desk-context report")
    source.add_argument("--compare", action=io.Once, nargs=4, metavar=("BEFORE", "SHA256", "AFTER", "SHA256"),
                        help="compare separate results for the same target")
    source.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                        help="reconstruct a complete folder without a participant")
    cmd.add_argument("--at", action=io.Once, type=int, nargs=2, metavar=("HANDOFF_NUMBER", "STEP"))
    cmd.add_argument("--snapshot", action=io.Once, nargs=2, metavar=("FILE", "SHA256"),
                     help="restore the exact desk comparison with its original --entry handoff")
    cmd.add_argument("--program", action=io.Once, type=int, help="one-based program in the original")
    test = cmd.add_mutually_exclusive_group()
    test.add_argument("--rule", action="append", choices=public.RULES, help="run one fixed control, repeat at most twice")
    test.add_argument("--stdio", action="store_true", help="exchange only anonymous messages with one participant")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private output folder under .local")
    cmd.set_defaults(sdk_python=None, review=None, lab=None)


def example_target(source, items):
    rows = [row for row in source["programs"][0]["rows"] if row["test"]]
    need(rows, "CONTEXT_NOT_REACHED")
    row = next((r for r in rows if r["changed"]), rows[0])
    step = row["changed"][0] if row["changed"] else len(row["test"]["steps"])
    return context.select(source, items, 1, [row["slots"][0], step])


def controls(target):
    rule = target.ref["program_rule"]
    need(rule in public.RULES, "CONTEXT_CHOOSE_PARTICIPANT")
    return [rule, "receipts-first"] if rule in (public.MEMORY, public.LATE) else [rule]


def snapshot(data, source, report):
    return {"schema": SNAPSHOT, "handoff_sha256": data.items[0].handoff_sha256,
            "a": data.a, "coach": source, "report": report}


def preview(record, request, handoff_sha256):
    data, source = host.practice(record, request, handoff_sha256)
    target = example_target(source, data.items)
    reports = []
    for step in range(1, len(source["programs"][0]["rows"][0]["test"]["steps"]) + 1):
        choice = context.select(source, data.items, 1, [1, step])
        reports.append(context.assemble(choice, [context.measure(choice, rule, {}) for rule in controls(choice)]))
    detail = view.detail(data, source, reports, target.step - 1)
    detail["snapshot"] = {"a": data.a, "handoff_sha256": handoff_sha256, "schema": SNAPSHOT,
                          "pins": [digest(snapshot(data, source, r)) for r in reports]}
    need(len(canonical(detail)) <= SNAPSHOT_LIMIT, "CONTEXT_LIMIT")
    return {"context": canonical(detail).decode(), "sha256": digest(detail)}


def restore(args, scratch, progress, checkpoints):
    """Only the checked full handoff supplies evidence. Never generate a fresh round in its place."""
    saved = single.received(args.snapshot, SNAPSHOT_LIMIT)
    need(saved["schema"] == SNAPSHOT and saved["handoff_sha256"] == args.entry[0][1], "CONTEXT_HANDOFF")
    entries, items, guard = host.reply.originals(args, scratch, progress, checkpoints)
    review = desk_review.compare(items)
    a = bench.assemble(review, items, rule=desk_retest.FAULTY, progress=progress, saved=saved["a"])
    b = bundle.controls(review, items, a, progress)

    def unchanged():
        single.received(args.snapshot, SNAPSHOT_LIMIT)

    data = bundle.Materials(review, items, entries, a, b, (guard, unchanged))
    source = saved["coach"]
    need(source["schema"] == coach.SCHEMA and source["rules"] == list(coach.EXAMPLES)
         and source["origin"]["examples"] is True and source["origin"]["answers"] is None
         and "comparison" not in source, "CONTEXT_PREVIEW")
    source = host.replay_checked(data, source, progress)
    target, report = context.rebuild(source, items, saved["report"], progress)
    need(target.ref["program"] == 1 and [m["rule"] for m in report["measurements"]] == controls(target)
         and canonical(snapshot(data, source, report)) == canonical(saved), "CONTEXT_PREVIEW")
    return data, source, report


def render(data, source, report):
    return {"report.json": canonical(report), "coach.json": canonical(source),
            "index.html": view.page(data, source, report)}


def receive(pair, progress):
    folder = files.directory(pair[0])
    bundle.inventory(folder, ("report.json", "coach.json", "index.html"), progress)
    progress.update(component="report.json")
    saved = single.received((folder / "report.json", pair[1]), context.LIMIT)
    need(saved["schema"] == context.SCHEMA, "CONTEXT_SCHEMA")
    progress.update(component="coach.json")
    source = single.received((folder / "coach.json", saved["target"]["coach_sha256"]), coach.LIMIT)
    progress.pop("component")
    data, source = host.rebuild(folder, source, progress)
    target, report = context.rebuild(source, data.items, saved, progress)
    payload = render(data, source, report)

    def guard():
        bundle.exact(folder, payload, progress)
        data.check()

    guard()
    return folder, replace(data, guards=(guard,)), source, target, report


def exchange(streams, packet, guard):
    reader, writer = streams
    guard()
    content = canonical({"prompt": packet, "prompt_sha256": digest(packet)}) + b"\n"
    need(writer.write(content) == len(content), "CONTEXT_WRITE")
    writer.flush()
    result = public.line(reader.readline(4097), "reply", 4096)
    guard()
    return result


def finish(streams):
    """Signal end of questions. CPython leaves the inherited stdout descriptor open on close()."""
    reader, writer = streams
    fd = writer.fileno() if getattr(getattr(writer, "raw", None), "closefd", True) is False else None
    writer.close()
    if fd is not None:
        os.close(fd)
    need(reader.read(1) == b"", "CONTEXT_EXTRA_REPLY")


def create(args, folder, scratch, progress, checkpoints):
    if args.reuse:
        origin, data, source, target, _ = receive(args.reuse, progress)
        files.destination(folder, [origin])
    elif args.coach:
        origin, source, data = host.receive(args.coach, progress)
        files.destination(folder, [origin])
        target = context.select(source, data.items, args.program, args.at)
    else:
        data, original, paper, _ = host.inputs(args, folder, scratch, progress, checkpoints)
        source = coach.build(data.source, data.items, original, paper, None, uuid4().hex, list(coach.EXAMPLES), progress)
        target = example_target(source, data.items)
    progress.update(stage="context", slot=target.ref["at"][0])

    def respond(packet):
        def guard():
            data.check()
            progress.update(stage="context", slot=target.ref["at"][0], turn=packet["messages"]["current"]["turn"])
        return exchange(args.streams, packet, guard)

    rules = [coach.EXTERNAL] if args.stdio else args.rule or controls(target)
    measured = [context.measure(target, rule, progress, respond=respond if args.stdio else None) for rule in rules]
    if args.stdio:
        # End the request stream first, then require the participant to finish its one reply per turn.
        finish(args.streams)
        data.check()
    return data, source, context.assemble(target, measured)


def compare(pairs, folder, progress):
    need(pairs[1] != pairs[3], "CONTEXT_PAIR")
    a, data, source, target, before = receive(pairs[:2], progress)
    b, other, _, second, after = receive(pairs[2:], progress)
    files.destination(folder, [a, b])
    need(canonical(target.ref) == canonical(second.ref), "CONTEXT_DIFFERENT_SOURCE")
    need(not before["comparison"] and not after["comparison"], "CONTEXT_SINGLE_ONLY")
    report = context.assemble(target, before["measurements"] + after["measurements"])
    need(report["comparison"]["inputs"] == [pairs[1], pairs[3]], "CONTEXT_PAIR")
    return replace(data, guards=(data.check, other.check)), source, report


def command(folder, pin):
    return recovery.WALK + "desk-context --check " + recovery.identity((folder, pin))


def run(args, progress, checkpoints):
    need(not (args.check and args.out) and not ((args.check or args.compare) and (args.stdio or args.rule)),
         "CHECK_READ_ONLY")
    need(bool(args.coach) == (args.program is not None) == bool(args.at), "CONTEXT_POSITION")
    need(not args.stdio or args.coach or args.reuse, "CONTEXT_USE_SAVED")
    need(len(args.rule or []) <= 2, "CONTEXT_LIMIT")
    need(not args.snapshot or (len(args.entry or []) == 1 and not args.rule and not args.stdio), "CONTEXT_SNAPSHOT")
    if args.check:
        folder, _, _, _, report = receive(args.check, progress)
    else:
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        folder = files.destination(args.out or local / ("desk-context-" + uuid4().hex), [])
        recovery.argument(folder)
        with TemporaryDirectory(prefix=".context-", dir=transfer.output_folder(None).parent) as scratch:
            if args.compare:
                data, source, report = compare(args.compare, folder, progress)
            elif args.snapshot:
                data, source, report = restore(args, Path(scratch), progress, checkpoints)
            else:
                data, source, report = create(args, folder, Path(scratch), progress, checkpoints)
            bundle.package(folder, data, render(data, source, report), progress, checkpoints,
                           command(folder, digest(report)))
    pin = digest(report)
    status = "CONTEXT_CHECKED" if args.check else "CONTEXT_RESTORED" if args.snapshot else "CONTEXT_SAVED"
    result = {"status": status, "folder": str(folder),
              "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
              "check": command(folder, pin), "new_refund_attempts": progress.get("attempts", 0),
              "streamed_this_command": report["measurements"][0]["summary"]["calls"] if args.stdio else 0,
              "provider_requests": 0, "writes_authorized": False}
    if "case" in progress:
        result.update(case=progress["case"], case_sha256=progress["case_sha256"])
    return result


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            result = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = {"status": "CONTEXT_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "slot": progress.get("slot"), "turn": progress.get("turn"), "attempt": progress.get("attempt"),
                  "component": progress.get("component"), "writes_authorized": False, **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(result).decode())
    elif result["status"] == "CONTEXT_STOPPED":
        view.stopped(result, args.en)
    else:
        view.show(result, args.en)
    if result["status"] == "CONTEXT_STOPPED":
        return 3
    return 2 if result["report"]["review"] else 0
