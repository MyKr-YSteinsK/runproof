"""Collect or verify a candidate's answers to a pinned set of desk records."""
from contextlib import nullcontext
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk_bench_view as view, refund_desk_recovery as recovery
from demo import refund_desk_retest as single, refund_desk_review as group, refund_relay_files as files, verify_refunds
from integrations.openjiuwen import answer_trial
from integrations.openjiuwen.inquiry import desk_bench as bench, desk_retest as trial
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-bench", allow_abbrev=False, help="check a candidate on a whole saved desk review")
    refund_case.display_options(cmd)
    cmd.add_argument("folder", help="checked desk-review folder")
    cmd.add_argument("pin", help="independently retained review SHA-256")
    cmd.add_argument("--against", action=io.Once, nargs=2, metavar=("A", "SHA256"),
                     help="check version A first and use its round for comparison")
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rule", action=io.Once, choices=answer_trial.RULES, help="use this local fixed policy")
    mode.add_argument("--stdio", action="store_true", help="exchange public questions over JSON lines, one at a time")
    single.disconnect_option(cmd)
    mode.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                      help="verify a saved answer set and both pages without a participant")
    cmd.add_argument("--sdk-python", type=Path, action=io.Once, help="with --rule, run a pinned workflow per question")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private answer folder under .local")


def render(source, test, before, css):
    return {"report.json": canonical(test), "index.html": view.page(source, test, before, False, css),
            "english.html": view.page(source, test, before, True, css)}


def receive(pair, source, items, before, css, progress):
    folder = files.directory(pair[0])
    saved = single.received((folder / "report.json", pair[1]), bench.LIMIT)
    report = bench.assemble(source, items, rule=saved["rule"], progress=progress, before=before, saved=saved)
    pages = render(source, report, before, css)

    def verify_pages():
        group.exact(folder, [], pages, {})

    verify_pages()
    return folder, report, verify_pages


def run(args, progress, checkpoints):
    need(not (args.check and args.out), "BENCH_OUTPUT")
    need(not getattr(args, "on_disconnect", None) or args.stdio, "RESCUE_STDIO_REQUIRED")
    need(not args.sdk_python or args.rule, "RETEST_SDK_INPUT")
    css = group.view.style() + group.view.style("refund_desk_bench.css")
    folder, entries, items, _, source, check_source = group.verify_saved((args.folder, args.pin), progress)
    start = recovery.WALK + "desk-bench " + recovery.identity((folder, args.pin))
    inputs = [folder]
    before = None
    if args.against:
        progress.update(stage="reference", side="A")
        baseline, before, check_before = receive(args.against, source, items, None, css, progress)
        inputs.append(baseline)
        start += " --against " + recovery.identity((baseline, args.against[1]))
    progress.update(stage="candidate", side="B" if before else "A")

    def unchanged():
        # group.exact uses progress for input positions. Preserve the candidate's own slot separately.
        active = progress.get("slot")
        stage = progress["stage"]
        check_source()
        if active is not None:
            progress["slot"] = active
        progress["stage"] = stage
        if before:
            check_before()

    calls = 0
    if args.check:
        target, outcome, recheck = receive(args.check, source, items, before, css, progress)
        unchanged()
        recheck()
    else:
        target = files.destination(args.out or files.ROOT / ".local" / ("desk-bench-" + uuid4().hex), inputs)
        recovery.argument(target)
        pause = single.disconnect_path(args, target)
        nonce = (before["round"] if before else uuid4().hex) if pause else None
        if args.stdio:
            respond = single.receiver(args, pause, unchanged, checkpoints, entries=entries, items=items,
                                      review=source, first=before, nonce=nonce)

        def collect(doc, scope, slot):
            if args.stdio:
                return single.exchange(doc, args.streams, unchanged, scope=scope, respond=respond)
            return trial.run(doc, rule=args.rule, scope=scope)

        active = any(item.record["route"] for item in items)
        use_sdk = args.sdk_python and active
        runner = (single.sdk_candidates(args, target, unchanged, progress, checkpoints)
                  if use_sdk else nullcontext(collect))
        with runner as candidate:
            outcome = bench.assemble(source, items, rule=args.rule, progress=progress, before=before,
                                     collect=candidate, round_id=nonce)
        if args.stdio:
            # A change of record does not end the participant's stream.
            single.finish_stream(args.streams)
        if use_sdk:
            calls = outcome["counts"]["questions"]
        pages = render(source, outcome, before, css)
        unchanged()
        progress["stage"] = "save"
        files.destination(target, inputs).mkdir()
        checkpoints.pending = start + " --check " + recovery.identity((target, digest(outcome)))
        for name, raw in pages.items():
            io.write_new(files.directory(target) / name, raw)
        group.exact(target, [], pages, {})
        unchanged()
        checkpoints.pending = None

    pin = digest(outcome)
    command = start + " --check " + recovery.identity((target, pin))
    result = {"status": "BENCH_CHECKED" if args.check else "BENCH_SAVED", "folder": str(target),
              "check": command, "report": outcome, "report_sha256": pin, "new_refund_attempts": 0,
              "sdk_workflows_this_command": calls, "provider_requests": 0, "writes_authorized": False}
    if calls:
        result["workflow_audit"] = progress["records"]
    if not before:
        result["next_example"] = start + " --against " + recovery.identity((target, pin)) + " --rule receipts-first"
    if args.json:
        print(canonical(result).decode())
    else:
        view.show(source, result, before, args.en)
    return 2 if outcome["review"] else 0


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with checkpoints.waiting(), ledger.verified_batch(fresh=args.fresh_tools):
            return run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        error = {"status": "BENCH_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                 "side": progress.get("side"), "slot": progress.get("slot"), "writes_authorized": False,
                 **checkpoints.stopped(progress)}
        if args.json:
            print(canonical(error).decode())
        else:
            view.stopped(error, args.en)
        return 3
