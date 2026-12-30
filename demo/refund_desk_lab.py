"""One portable investigation from first divergence to a separate, verifiable follow-up."""
from dataclasses import replace
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk_lab_files as bundle, refund_desk_lab_view as view
from demo import refund_desk_recovery as recovery, refund_desk_retest as single, refund_relay_files as files
from demo import refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_probe as probe, desk_review, refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-lab", allow_abbrev=False, help="trace two paths, isolate untested retry decisions")
    refund_case.display_options(cmd)
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new", action="store_true", help="start three synthetic requests once and compare local rules")
    mode.add_argument("--example-case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                      help="use an existing three- or six-request example")
    mode.add_argument("--entry", action=io.Once, nargs=2, metavar=("HANDOFF", "SHA256"),
                      help="retest one complete desk handoff")
    mode.add_argument("--review", action=io.Once, nargs=2, metavar=("REVIEW", "SHA256"),
                      help="retest all entries in a saved desk-review")
    mode.add_argument("--collect", nargs="+", action=io.Once, metavar="DIR",
                      help="one inbox or three folders in any order, with --pins")
    cmd.add_argument("--pins", nargs=3, action=io.Once, metavar=("REVIEW_SHA", "A_SHA", "B_SHA"),
                     help="trusted digests in role order, independent of folder order")
    mode.add_argument("--check", action=io.Once, nargs=2, metavar=("LAB", "SHA256"),
                      help="only replay and verify a complete lab")
    mode.add_argument("--attach", action=io.Once, nargs=2, metavar=("LAB", "SHA256"),
                      help="verify an unanswered lab and save a new copy including --answers")
    cmd.add_argument("--answers", action=io.Once, nargs=2, metavar=("FILE", "SHA256"),
                     help="one complete answer file and its separately held digest")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new folder under .local")
    cmd.set_defaults(sdk_python=None)


def preview(record, request, handoff_sha256):
    """An in-memory exercise on exactly one verified snapshot. Never open a second desk."""
    item = desk_review.Checked(handoff_sha256, request, record)
    source = desk_review.compare([item])
    data = bundle.examples(source, [item], [], lambda: None, {})
    report, paper = probe.build(source, [item], data.a, data.b, uuid4().hex, examples=True)
    detail = view.detail(data, report, paper, None)
    return {"lab": canonical(detail).decode(), "sha256": digest(detail)}


def render(data, report, paper, response):
    payload = {"index.html": view.page(data, report, paper, response)}
    if paper:
        payload["questions.json"] = canonical(paper)
    if response is not None:
        payload["answers.json"] = canonical(response)
    payload["report.json"] = canonical(report)
    return payload


def locate_reply(paper, reply, probes, progress):
    """After rejection, locate the first bad item with the same verifier. Never accept a prefix."""
    if not isinstance(reply, dict) or reply.get("questions_sha256") != digest(paper):
        return
    answers = reply.get("answers")
    if not isinstance(answers, list):
        return
    for i, q in enumerate(paper["questions"]):
        single_question = {"schema": sheet.PAPER, "questions": [q]}
        try:
            sheet.actions(single_question, sheet.replies(single_question, answers[i:i+1]))
        except verify_refunds.ERRORS:
            progress.update(answer=i + 1, slot=probes[i]["slots"][0])
            return
    if len(answers) > len(probes):
        progress["answer"] = len(probes) + 1


def attach(args, folder, progress):
    origin, data, previous, paper, guard = bundle.read(args.attach, progress, render)
    files.destination(folder, [origin])
    need(previous["received"] is None, "LAB_ALREADY_ANSWERED")
    need(paper is not None, "LAB_NO_QUESTIONS")
    progress.update(stage="reply", side="answers")
    reply = single.received(args.answers, sheet.MAX_ANSWERS)
    try:
        report, same = probe.build(data.source, data.items, data.a, data.b, previous["round"],
                                   examples=previous["examples"], response=reply)
    except verify_refunds.ERRORS:
        locate_reply(paper, reply, previous["probes"], progress)
        raise
    need(same == paper and report["basis_sha256"] == args.attach[1], "LAB_PARENT")

    def unchanged():
        guard()
        need(single.received(args.answers, sheet.MAX_ANSWERS) == reply, "ANSWERS_CHANGED")

    progress.pop("side")
    return replace(data, guards=(unchanged,)), report, paper, reply


def run(args, progress, checkpoints):
    need(bool(args.collect) == bool(args.pins), "LAB_PINS")
    need(bool(args.attach) == bool(args.answers), "LAB_ANSWERS")
    need(not (args.check and args.out), "CHECK_READ_ONLY")
    if args.check:
        folder, data, report, paper, _ = bundle.read(args.check, progress, render)
    else:
        local = files.ROOT / ".local"
        local.mkdir(exist_ok=True)
        folder = files.destination(args.out or local / ("desk-lab-" + uuid4().hex), [])
        recovery.argument(folder)
        with TemporaryDirectory(prefix=".lab-", dir=transfer.output_folder(None).parent) as temp:
            if args.attach:
                data, report, paper, reply = attach(args, folder, progress)
            else:
                data = bundle.staged(args, folder, Path(temp), progress, checkpoints)
                reply = None
                report, paper = probe.build(data.source, data.items, data.a, data.b, uuid4().hex,
                                            examples=not args.collect)
            payload = render(data, report, paper, reply)
            command = check_command(folder, digest(report))
            bundle.package(folder, data, payload, progress, checkpoints, command)
    pin = digest(report)
    result = {"status": "LAB_CHECKED" if args.check else "LAB_SAVED", "folder": str(folder),
              "report_sha256": pin, "report": report, "check": check_command(folder, pin),
              "page": str(folder / "index.html"), "counts": {"a": data.a["counts"], "b": data.b["counts"]},
              "provider_requests": 0, "new_refund_attempts": progress.get("attempts", 0),
              "sdk_workflows_this_command": 0, "writes_authorized": False}
    if paper:
        result["questions"] = str(folder / "questions.json")
    if paper and report["received"] is None:
        result["attach"] = (recovery.WALK + "desk-lab --attach " + recovery.identity((folder, pin))
                            + " --answers ANSWERS_FILE ANSWERS_SHA256")
    return result


def check_command(folder, pin):
    return recovery.WALK + "desk-lab --check " + recovery.identity((folder, pin))


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            outcome = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        outcome = {"status": "LAB_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                   "side": progress.get("side"), "position": progress.get("position"), "slot": progress.get("slot"),
                   "answer": progress.get("answer"),
                   "writes_authorized": False, **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(outcome).decode())
    elif outcome["status"] == "LAB_STOPPED":
        view.stopped(outcome, args.en)
    else:
        view.show(outcome, args.en)
    if outcome["status"] == "LAB_STOPPED":
        return 3
    return 2 if outcome["report"]["review"] else 0
