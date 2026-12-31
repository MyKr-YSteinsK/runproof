"""Retest what a customer-service program would say, without another refund or message."""
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk as host, refund_desk_handoff as handoff
from demo import refund_desk_lab as lab, refund_desk_lab_files as lab_files
from demo import refund_desk_recovery as recovery, refund_desk_reply_view as view
from demo import refund_desk_rescue, refund_desk_retest as single, refund_desk_review as group, refund_relay_files as files
from demo import refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_coach, desk_reply as reply, desk_reply_path as paths
from integrations.openjiuwen.inquiry import desk_rescue, desk_review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-reply", allow_abbrev=False, help="check customer statements and cited desk steps")
    refund_case.display_options(cmd)
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--entry", action="append", nargs=2, metavar=("HANDOFF", "SHA256"),
                      help="complete desk handoff with a trusted digest, repeat up to 12 times")
    for flag, label, help_text in (
        ("example-case", "CASE", "reuse three or six original synthetic requests"),
        ("review", "REVIEW", "use a verified desk-review"),
        ("lab", "LAB", "verify a desk-lab and use its original handoffs only"),
        ("coach", "COACH", "follow one program in a verified full replay or comparison"),
        ("rescue", "FOLDER", "use the checked replies before a disconnect or their read-only continuation"),
        ("attach", "BASE", "save one or two complete answer sheets with a copy of the unanswered exercise"),
        ("check", "FOLDER", "rebuild a received exercise without consulting a participant"),
    ):
        mode.add_argument("--" + flag, action=io.Once, nargs=2, metavar=(label, "SHA256"), help=help_text)
    mode.add_argument("--new", action="store_true", help="create three synthetic refunds once")
    cmd.add_argument("--program", action=io.Once, type=int, metavar="N",
                     help="with --coach, select a program in the order shown, starting at 1")
    cmd.add_argument("--reviewer", action="store_true",
                     help="with --coach or --rescue, ask only about new steps taken by the reviewer")
    cmd.add_argument("--at", action=io.Once, nargs=2, type=int, metavar=("SLOT", "STEP"),
                     help="issue just one isolated question when building from existing material")
    submit = cmd.add_mutually_exclusive_group()
    submit.add_argument("--answers", action="append", nargs=2, metavar=("ANSWERS", "SHA256"),
                        help="with --attach, provide once or twice in comparison order")
    submit.add_argument("--stdio", action="store_true", help="with --attach, exchange one public question at a time")
    cmd.add_argument("--out", action=io.Once, type=Path, help="new private folder under .local")
    cmd.set_defaults(sdk_python=None)


def preview(record, request, handoff_sha256, *, program=None, reviewer=False):
    """The desk has verified one snapshot and still owns its state."""
    selection = None
    if program is not None:
        from demo import refund_desk_coach
        data, coach = refund_desk_coach.practice(record, request, handoff_sha256)
        selection = paths.Selection(coach, program, reviewer)
        items = data.items
    else:
        items = [desk_review.Checked(handoff_sha256, request, record)]
    report, paper = reply.build(items, uuid4().hex, progress={}, selection=selection)
    detail = view.detail(items, report, paper, [], selection)
    return {"reply": canonical(detail).decode(), "sha256": digest(detail)}


def example(pair, scratch, progress, checkpoints):
    case, _, guard = handoff.open_case(pair, progress)
    checkpoints.case(pair, guard)
    turns = {row["cell"]: row["turn"] for row in case.rows}
    suffix = "-sequence" if len(case.rows) == 6 else "-follow"
    a, b, c = (turns[key + suffix] for key in "ABC")
    posted = desk.begin(case, a, "both")
    start = desk.begin(case, b, "ticket")
    wrong = desk.deliver(case, start, a)
    rows = [posted, desk.begin(case, c, "both"), wrong, desk.deliver(case, wrong, b),
            desk.begin(case, b, "both"), desk.deliver(case, start, "declined"), posted]
    entries = []
    for i, doc in enumerate(rows, 1):
        packet = handoff.compose(pair, doc, guard)
        path = scratch / group.name(i)
        io.write_new(path, canonical(packet))
        entries.append((path, digest(packet)))
    guard()
    return entries, guard


def originals(args, scratch, progress, checkpoints):
    if args.lab:
        _, data, _, _, guard = lab_files.read(args.lab, progress, lab.render)
        return data.entries, data.items, guard
    if args.review:
        _, entries, items, _, _, guard = group.verify_saved(args.review, progress)
        return entries, items, guard
    if args.entry:
        entries = args.entry

        def guard():
            group.unchanged(entries, progress)
    else:
        pair = (host.prepare(args, progress, checkpoints, None)[0] if args.new
                else (files.directory(args.example_case[0]), args.example_case[1]))
        progress.update(case=str(pair[0]), case_sha256=pair[1])
        entries, guard = example(pair, scratch, progress, checkpoints)
    items, _ = group.verify(entries, progress)
    return entries, items, guard


def answer_name(side):
    return f"answers-{side}.json"


@dataclass(frozen=True)
class Source:
    entries: list
    items: list
    guard: Callable
    selection: paths.Selection | reply.Interrupted | None = None
    materials: lab_files.Materials | None = None


def render(source, report, paper, responses):
    payload = {"index.html": view.page(source.items, report, paper, responses, source.selection),
               "report.json": canonical(report)}
    if isinstance(source.selection, reply.Interrupted):
        payload["rescue.json"] = canonical(source.selection.saved)
        payload.update(refund_desk_rescue.materials(source.selection.inputs))
    elif source.selection:
        payload["coach.json"] = canonical(source.selection.coach)
    if paper:
        payload["questions.json"] = canonical(paper)
    for i, sheet in enumerate(responses, 1):
        payload[answer_name(i)] = canonical(sheet)
    return payload


def read_answers(pairs, progress):
    responses = []
    for side, pair in enumerate(pairs, 1):
        progress.update(stage="reply", side=side)
        responses.append(single.received(pair, reply.SHEET_LIMIT))
    progress.pop("side", None)
    return responses


def receive(pair, progress):
    """Recompute from the handoffs. A supplied report never chooses filenames or verdicts."""
    folder = files.directory(pair[0])
    progress.update(stage="bundle", reading_bundle=True)
    saved = single.received((folder / "report.json", pair[1]), reply.LIMIT)
    need(saved["schema"] in (reply.SCHEMA, paths.SCHEMA, reply.Interrupted.schema), "REPLY_SCHEMA")
    pins, answered = saved["handoffs"], saved["received"]
    need(type(pins) is list and 1 <= len(pins) <= desk_review.LIMIT, "REVIEW_COUNT")
    need(type(answered) is list and len(answered) <= 2, "REPLY_SHEETS")
    if saved["schema"] == reply.Interrupted.schema:
        route = saved["route"]
        progress["component"] = "rescue.json"
        raw = single.received((folder / "rescue.json", route["rescue_sha256"]), desk_rescue.LIMIT)
        progress.pop("component")
        entries, inputs = refund_desk_rescue.restore(folder, raw, progress)
        progress["component"] = "rescue.json"
        verified = desk_rescue.verify(inputs, raw)
        progress.pop("component")
        progress["stage"] = "bundle"
        selection = reply.Interrupted(inputs, verified, route["reviewer"])
        source = Source(entries, inputs.items, lambda: group.unchanged(entries, progress), selection)
    elif saved["schema"] == paths.SCHEMA:
        from demo import refund_desk_coach
        route = saved["route"]
        progress["component"] = "coach.json"
        coach = single.received((folder / "coach.json", route["coach_sha256"]), desk_coach.LIMIT)
        progress.pop("component")
        data, coach = refund_desk_coach.rebuild(folder, coach, progress)
        selection = paths.Selection(coach, route["program"], route["reviewer"])
        source = Source(data.entries, data.items, data.check, selection, data)
    else:
        entries = [(folder / group.name(i), pin) for i, pin in enumerate(pins, 1)]
        items, _ = group.verify(entries, progress)
        source = Source(entries, items, lambda: group.unchanged(entries, progress))
    responses = read_answers([(folder / answer_name(i), row["sha256"]) for i, row in enumerate(answered, 1)], progress)
    progress["stage"] = "bundle"
    report, paper = reply.build(source.items, saved["round"], at=saved["at"], responses=responses,
                                progress=progress, selection=source.selection)
    progress["stage"] = "bundle"
    need(canonical(report) == canonical(saved), "REPLY_CHANGED")
    payload = render(source, report, paper, responses)

    def guard():
        if source.materials:
            lab_files.exact(folder, payload, progress)
            source.materials.check()
        else:
            group.exact(folder, source.entries, payload, progress)

    guard()
    progress.pop("reading_bundle")
    return folder, replace(source, guard=guard), report, paper


def command(folder, pin):
    return recovery.WALK + "desk-reply --check " + recovery.identity((folder, pin))


def exchange(streams, source, parent, handout, progress):
    """Withhold later questions until the current answer matches. Never start a participant."""
    positions = [((parent["at"] or row["slots"])[0], p["event"]["step"])
                 for row in parent["rows"] for p in row["points"] if "number" in p]
    answers = []
    for question, (slot, step) in zip(handout["questions"], positions, strict=True):
        source.guard()
        progress.update(stage="reply", side=1, slot=slot, step=step, answer=len(answers) + 1)
        answer = single.stream_answer(*streams, question)
        reply.statements(question, answer)
        answers.append(answer)
        for key in ("answer", "slot", "step", "side"):
            progress.pop(key)
    single.finish_stream(streams)
    source.guard()
    return [{"schema": reply.ANSWERS, "questions_sha256": digest(handout), "answers": answers}]


def save(args, folder, scratch, progress, checkpoints):
    if args.attach:
        old, source, parent, handout = receive(args.attach, progress)
        files.destination(folder, [old])
        need(not parent["received"], "REPLY_ALREADY_ANSWERED")
        need(handout, "REPLY_NO_QUESTIONS")
        responses = (exchange(args.streams, source, parent, handout, progress)
                     if args.stdio else read_answers(args.answers, progress))
        report, paper = reply.build(source.items, parent["round"], at=parent["at"], responses=responses,
                                    progress=progress, selection=source.selection)
        need(report["basis_sha256"] == args.attach[1] and paper == handout, "REPLY_PARENT")
    else:
        if args.rescue:
            progress.update(stage="bundle", reading_bundle=True)
            old, entries, inputs, checked, guard = refund_desk_rescue.receive(args.rescue, progress)
            progress.pop("reading_bundle")
            files.destination(folder, [old])
            selection = reply.Interrupted(inputs, checked, args.reviewer)
            source = Source(entries, inputs.items, guard, selection)
        elif args.coach:
            from demo import refund_desk_coach
            old, coach, data = refund_desk_coach.receive(args.coach, progress)
            files.destination(folder, [old])
            selection = paths.Selection(coach, args.program, args.reviewer)
            source = Source(data.entries, data.items, data.check, selection, data)
        else:
            source = Source(*originals(args, scratch, progress, checkpoints))
        responses = []
        report, paper = reply.build(source.items, uuid4().hex, at=args.at, progress=progress, selection=source.selection)

    def unchanged():
        source.guard()
        if args.answers:
            # Each re-read checks the exact bytes against the original independently supplied pin.
            read_answers(args.answers, progress)

    payload = render(source, report, paper, responses)
    check = command(folder, digest(report))
    if source.materials:
        data = replace(source.materials, guards=(unchanged,))
        lab_files.package(folder, data, payload, progress, checkpoints, check)
    else:
        unchanged()
        group.publish(folder, source.entries, payload, progress, checkpoints, check)
        unchanged()
    return report, paper


def run(args, progress, checkpoints):
    need(not (args.check and args.out), "CHECK_READ_ONLY")
    need(bool(args.attach) == bool(args.answers or args.stdio) and len(args.answers or []) <= 2, "REPLY_SHEETS")
    need(bool(args.coach) == (args.program is not None)
         and (args.coach or args.rescue or not args.reviewer), "REPLY_PROGRAM")
    need(not args.at or not (args.attach or args.check or args.new), "REPLY_POSITION")
    if args.check:
        folder, _, report, paper = receive(args.check, progress)
    else:
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        folder = files.destination(args.out or local / ("desk-reply-" + uuid4().hex), [])
        recovery.argument(folder)
        with TemporaryDirectory(prefix=".reply-", dir=transfer.output_folder(None).parent) as scratch:
            report, paper = save(args, folder, Path(scratch), progress, checkpoints)
    pin = digest(report)
    result = {"status": "REPLY_CHECKED" if args.check else "REPLY_SAVED", "folder": str(folder),
              "report_sha256": pin, "report": report, "graded": bool(report["received"]), "check": command(folder, pin),
              "page": str(folder / "index.html"), "new_refund_attempts": progress.get("attempts", 0),
              "provider_requests": 0, "sdk_workflows_this_command": 0, "writes_authorized": False,
              "streamed_this_command": report["counts"]["questions"] if args.stdio else 0}
    if "case" in progress:
        result.update(case=progress["case"], case_sha256=progress["case_sha256"])
    if report.get("interruption_review"):
        result["notes"] = view.rescue_notes.notes(report)
    if paper:
        result["questions"] = str(folder / "questions.json")
        if not report["received"]:
            answer = folder.parent / ("reply-" + pin[:16] + ".json")
            result["answer"] = (recovery.PYTHON + "integrations.openjiuwen.answer_trial "
                                + recovery.identity((result["questions"], report["questions_sha256"]))
                                + " --statements --out " + recovery.argument(answer))
            result["attach"] = (recovery.WALK + "desk-reply --attach " + recovery.identity((folder, pin))
                                + " --answers ANSWERS_FILE ANSWERS_SHA256")
    return result


def failed_file(progress):
    """Report a canonical filename only when the host knows which file it was reading."""
    if progress.get("component"):
        return progress["component"]
    if progress.get("reading_bundle"):
        if type(progress.get("side")) is int:
            return answer_name(progress["side"])
        if progress.get("side"):
            return None
        if progress.get("slot"):
            return group.name(progress["slot"])
        if progress["stage"] == "bundle":
            return "report.json"
    return None


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            outcome = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        outcome = {"status": "REPLY_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                   **{key: progress.get(key) for key in ("side", "slot", "step", "answer")},
                   "file": failed_file(progress), "writes_authorized": False, **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(outcome).decode())
    elif outcome["status"] == "REPLY_STOPPED":
        view.stopped(outcome, args.en)
    else:
        view.show(outcome, args.en)
    if outcome["status"] == "REPLY_STOPPED":
        return 3
    return 2 if outcome["report"]["review"] else 0
