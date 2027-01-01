"""Run a candidate, isolate each decision, then resume only blocked paths with a read-only agent."""
from dataclasses import replace
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_desk_lab as lab, refund_desk_lab_files as bundle
from demo import refund_desk_coach_sdk as sdk, refund_desk_coach_view as view, refund_desk_recovery as recovery
from demo import refund_desk_reply as reply, refund_desk_retest as single, refund_desk_review as group
from demo import refund_relay_files as files, refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_coach as coach, desk_probe as probe, desk_review, refund_sheet as sheet
from integrations.openjiuwen.inquiry import desk_coach_compare as comparison, desk_diagnosis as diagnosis, desk_regression
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-coach", allow_abbrev=False,
                           help="compare single answers with full paths and review blocked decisions")
    refund_case.display_options(cmd)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--new", action="store_true", help="create three synthetic requests once")
    source.add_argument("--compare", action=io.Once, nargs=4, metavar=("BEFORE", "SHA256", "AFTER", "SHA256"),
                        help="compare two separately checked single-program runs from one desk-lab")
    source.add_argument("--diagnose", action="append", nargs=2, metavar=("FOLDER", "SHA256"),
                        help="find the fewest distinguishing questions in a comparison, the four examples, "
                             "or 2 to 6 independent single-program runs from one lab")
    source.add_argument("--retest", action=io.Once, nargs=2, metavar=("DIAGNOSIS", "SHA256"),
                        help="keep the original questions and check a revision against every record")
    cmd.add_argument("--program", action=io.Once, type=int, metavar="N",
                     help="baseline number in the diagnosis, starting at 1 (required for --retest)")
    source.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                        help="complete desk handoff and digest, repeat up to 12 times")
    for flag, label, help_text in (
        ("example-case", "CASE", "reuse three or six saved synthetic requests"),
        ("review", "REVIEW", "use a checked group of handoffs"),
        ("lab", "LAB", "rebuild a desk-lab and keep its original missed questions"),
        ("check", "FOLDER", "replay a complete folder without asking a participant or running the SDK"),
    ):
        source.add_argument("--" + flag, action=io.Once, nargs=2, metavar=(label, "SHA256"), help=help_text)
    mode = cmd.add_mutually_exclusive_group()
    mode.add_argument("--rule", action=io.Once, choices=coach.RULES, help="one local control instead of the four examples")
    mode.add_argument("--stdio", action="store_true", help="send only public questions, one at a time")
    mode.add_argument("--candidate", action=io.Once, nargs=2, metavar=("RUN", "SHA256"),
                      help="for --retest, import an independent single-program coach run without asking new questions")
    cmd.add_argument("--trace-context", action="store_true",
                     help="for --retest --rule, change one context-sensitive answer and resume the same policy")
    cmd.add_argument("--workflow-python", type=Path, action=io.Once, metavar="SDK_PYTHON",
                     help="run that experiment through pinned local openJiuwen workflows (includes --trace-context)")
    single.disconnect_option(cmd)
    cmd.add_argument("--sdk-python", type=Path, action=io.Once, dest="reviewer",
                     help="run replayable continuations through the pinned local openJiuwen ReActAgent")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private output folder under .local")
    cmd.set_defaults(sdk_python=None)


def practice(record, request, handoff_sha256):
    item = desk_review.Checked(handoff_sha256, request, record)
    source = desk_review.compare([item])
    data = bundle.examples(source, [item], [], lambda: None, {})
    original, paper = probe.build(source, [item], data.a, data.b, uuid4().hex, examples=True)
    report = coach.build(source, [item], original, paper, None, uuid4().hex, list(coach.EXAMPLES), {})
    return data, report


def preview(record, request, handoff_sha256):
    from demo import refund_desk_drill

    data, report = practice(record, request, handoff_sha256)
    detail = view.detail(data, report)
    detail["drill"] = refund_desk_drill.options(data, report)
    raw = canonical(detail)
    need(len(raw) <= 1 << 20, "COACH_PREVIEW_LIMIT")
    return {"coach": raw.decode(), "sha256": digest(detail)}


def restore_preview(args, scratch, progress, checkpoints, saved, limit, error):
    """Rebuild a browser round using a separately verified handoff and its saved controls."""
    from integrations.openjiuwen.inquiry import desk_bench, desk_retest

    entries, items, guard = reply.originals(args, scratch, progress, checkpoints)
    review = desk_review.compare(items)
    a = desk_bench.assemble(review, items, rule=desk_retest.FAULTY, progress=progress, saved=saved["a"])
    b = bundle.controls(review, items, a, progress)

    def unchanged():
        single.received(args.snapshot, limit)

    data = bundle.Materials(review, items, entries, a, b, (guard, unchanged))
    source = saved["coach"]
    need(source["schema"] == coach.SCHEMA and source["rules"] == list(coach.EXAMPLES)
         and source["origin"]["examples"] is True and source["origin"]["answers"] is None
         and "comparison" not in source, error)
    return data, replay_checked(data, source, progress)


def inputs(args, folder, scratch, progress, checkpoints):
    if args.lab:
        origin, data, original, paper, guard = bundle.read(args.lab, progress, lab.render)
        files.destination(folder, [origin])
        answers = None
        if received := original["received"]:
            answers = single.received((origin / "answers.json", received["reply_sha256"]), sheet.MAX_ANSWERS)
        return replace(data, guards=(guard,)), original, paper, answers
    if args.review:
        origin, entries, items, _, source, guard = group.verify_saved(args.review, progress)
        files.destination(folder, [origin])
    else:
        entries, items, guard = reply.originals(args, scratch, progress, checkpoints)
        source = desk_review.compare(items)
    data = bundle.examples(source, items, entries, guard, progress)
    original, paper = probe.build(source, items, data.a, data.b, uuid4().hex, examples=True)
    return data, original, paper, None


def render(data, report):
    return {"report.json": canonical(report), "index.html": view.page(data, report)}


def rebuild(folder, saved, progress):
    """Verify the three pinned sources, conversations, single questions and continuations."""
    need(saved["schema"] == coach.SCHEMA, "COACH_SCHEMA")
    origin = saved["origin"]
    data = bundle.restore(folder, origin["inputs"], origin["examples"], progress)
    return data, replay_checked(data, saved, progress)


def original_lab(data, origin):
    original, paper = probe.build(data.source, data.items, data.a, data.b, origin["round"],
                                  examples=origin["examples"], response=origin["answers"])
    need(origin["sha256"] == digest(original), "COACH_ORIGIN")
    return original, paper


def replay_checked(data, saved, progress):
    """Reconstruct one full replay from already checked review and bench inputs."""
    origin = saved["origin"]
    original, paper = original_lab(data, origin)

    def replay(record):
        return coach.build(data.source, data.items, original, paper, origin["answers"], record["round"],
                           record["rules"], progress, saved=record)

    if "comparison" in saved:
        report = comparison.combine(*(replay(r) for r in comparison.reconstruct(saved)))
        need(canonical(report) == canonical(saved), "COACH_PAIR_CHANGED")
    else:
        report = replay(saved)
    return report


def _read(pair, progress):
    folder = files.directory(pair[0])
    progress.update(stage="bundle", component="report.json")
    return folder, single.received((folder / "report.json", pair[1]), coach.LIMIT)


def receive(pair, progress):
    """The standalone coach also requires its exact rendered page."""
    return _verify(*_read(pair, progress), progress)


def _verify(folder, saved, progress):
    data, report = rebuild(folder, saved, progress)
    payload = render(data, report)

    def guard():
        bundle.exact(folder, payload, progress)
        data.check()

    guard()
    return folder, report, replace(data, guards=(guard,))


def read_round(pair, progress, schema, limit, error):
    """Read the common source of a portable single-position experiment, never its HTML as data."""
    folder = files.directory(pair[0])
    bundle.inventory(folder, ("report.json", "coach.json", "index.html"), progress)
    progress.update(component="report.json")
    saved = single.received((folder / "report.json", pair[1]), limit)
    need(saved["schema"] == schema, error)
    progress.update(component="coach.json")
    source = single.received((folder / "coach.json", saved["target"]["coach_sha256"]), coach.LIMIT)
    progress.pop("component")
    data, source = rebuild(folder, source, progress)
    return folder, data, source, saved


def command(folder, pin):
    return recovery.WALK + "desk-coach --check " + recovery.identity((folder, pin))


def collect(args, data, original, paper, answers, nonce, progress, checkpoints, pause=None):
    """The caller closes the stream after the last question, including optional isolated probes."""
    if args.stdio:
        origin = {"round": original["round"], "examples": original["examples"], "answers": answers,
                  "sha256": digest(original)}
        peer = single.receiver(args, pause, data.check, checkpoints, entries=data.entries, items=data.items,
                               review=data.source, first=data.a, second=data.b, nonce=nonce, lab=origin)

    def respond(prompt):
        # The host never launches a participant. Recheck the original around each exchange.
        position = {k: progress[k] for k in ("slot", "turn", "stage")}
        data.check()
        progress.update(position)
        result = peer(prompt)
        data.check()
        progress.update(position)
        return result

    rules = [coach.EXTERNAL] if args.stdio else [args.rule] if args.rule else list(coach.EXAMPLES)
    data.check()
    report = coach.build(data.source, data.items, original, paper, answers, nonce, rules, progress,
                         respond=respond if args.stdio else None)
    return report, respond if args.stdio else None


def save(args, folder, scratch, progress, checkpoints):
    pause = single.disconnect_path(args, folder, folder.with_name(folder.name + ".react"))
    data, original, paper, answers = inputs(args, folder, scratch, progress, checkpoints)
    report, _ = collect(args, data, original, paper, answers, uuid4().hex, progress, checkpoints, pause)
    if args.stdio:
        single.finish_stream(args.streams)
    data.check()
    dispatched = sdk.run(args.reviewer, folder, data, report, progress, checkpoints) if args.reviewer else None
    bundle.package(folder, data, render(data, report), progress, checkpoints, command(folder, digest(report)))
    return report, dispatched


def compare(pairs, folder, progress, checkpoints):
    _, first, before = receive(pairs[:2], progress)
    _, second, after = receive(pairs[2:], progress)
    report = comparison.combine(first, second)
    data = replace(before, guards=(before.check, after.check))
    bundle.package(folder, data, render(data, report), progress, checkpoints, command(folder, digest(report)))
    return report


def run(args, progress, checkpoints):
    from demo import refund_desk_diagnosis, refund_desk_regression

    need(not (args.check and args.out), "CHECK_READ_ONLY")
    if args.trace_context or args.workflow_python:
        need(args.retest and args.rule and not args.reviewer, "INTERVENTION_MODE")
    if args.retest:
        need(args.program is not None, "REGRESSION_PROGRAM")
        need((args.stdio or args.rule or args.candidate) and not (args.reviewer or args.on_disconnect),
             "REGRESSION_MODE")
    else:
        need(args.program is None and not args.candidate, "REGRESSION_MODE")
    need(not getattr(args, "on_disconnect", None) or args.stdio, "RESCUE_STDIO_REQUIRED")
    need(not ((args.check or args.compare or args.diagnose) and (args.stdio or args.rule or args.reviewer)),
         "CHECK_READ_ONLY")
    if args.reviewer:
        need(args.reviewer == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    if args.check:
        folder, saved = _read(args.check, progress)
        if saved["schema"] == diagnosis.SCHEMA:
            return refund_desk_diagnosis.receive(folder, saved, progress)
        if saved["schema"] == desk_regression.SCHEMA:
            return refund_desk_regression.receive(folder, saved, progress)
        folder, report, _ = _verify(folder, saved, progress)
        dispatched = None
    else:
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        folder = files.destination(args.out or local / ("desk-coach-" + uuid4().hex), [])
        recovery.argument(folder)
        if args.diagnose:
            return refund_desk_diagnosis.save(args.diagnose, folder, progress, checkpoints)
        if args.retest:
            return refund_desk_regression.save(args, folder, progress, checkpoints)
        if args.reviewer:
            files.destination(folder.with_name(folder.name + ".react"), [])
        if args.compare:
            report = compare(args.compare, folder, progress, checkpoints)
            dispatched = None
        else:
            with TemporaryDirectory(prefix=".coach-", dir=transfer.output_folder(None).parent) as scratch:
                report, dispatched = save(args, folder, Path(scratch), progress, checkpoints)
    pin = digest(report)
    result = {"status": "COACH_CHECKED" if args.check else "COACH_SAVED", "folder": str(folder),
              "page": str(folder / "index.html"), "report_sha256": pin, "report": report,
              "check": command(folder, pin), "sdk_this_command": dispatched, "provider_requests": 0,
              "new_refund_attempts": progress.get("attempts", 0), "writes_authorized": False}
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
        result = {"status": "COACH_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "slot": progress.get("slot"), "turn": progress.get("turn"), "side": progress.get("side"),
                  "source": progress.get("source"), "component": progress.get("component"),
                  "writes_authorized": False, **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(result).decode())
    elif result["status"] == "COACH_STOPPED":
        view.stopped(result, args.en)
    elif result["report"]["schema"] == diagnosis.SCHEMA:
        from demo import refund_desk_diagnosis_view

        refund_desk_diagnosis_view.show(result, args.en)
        print("To change one step and return control to the same policy, try --rule example-double-retry "
              "--trace-context in the retest above." if args.en else
              "想看改对一步后程序还会不会再犯错，把上面复测命令的 --rule receipts-first 换成 "
              "--rule example-double-retry --trace-context。")
    elif result["report"]["schema"] == desk_regression.SCHEMA:
        from demo import refund_desk_regression_view

        refund_desk_regression_view.show(result, args.en)
    else:
        view.show(result, args.en)
    if result["status"] == "COACH_STOPPED":
        return 3
    return 2 if result["report"]["review"] else 0
