"""A private, replayable stop in an external exchange, separate from any finished report."""
from contextlib import contextmanager
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_consult, refund_desk_coach_sdk as sdk, refund_desk_handoff as handoff
from demo import refund_desk_lab_files as bundle, refund_desk_recovery as recovery, refund_desk_rescue_view as view
from demo import refund_desk_retest as single, refund_desk_review as group, refund_relay_files as files
from demo import refund_transfer as transfer, verify_refunds
from integrations.openjiuwen.inquiry import desk_bench as bench, desk_rescue as rescue
from integrations.openjiuwen.inquiry import desk_retest as trial, desk_review
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need


def arguments(modes):
    cmd = modes.add_parser("desk-rescue", allow_abbrev=False,
                           help="check an interrupted conversation or answer the missing question separately")
    refund_case.display_options(cmd)
    mode = cmd.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action=io.Once, nargs=2, metavar=("DIR", "SHA256"),
                      help="recompute the complete private handoff with no participant or SDK")
    mode.add_argument("--take-over", action=io.Once, nargs=2, metavar=("DIR", "SHA256"),
                      help="use a separate read-only reviewer at the unanswered question")
    cmd.add_argument("--out", type=Path, action=io.Once, help="new private directory for the reviewer")
    cmd.add_argument("--sdk-python", type=Path, action=io.Once, help="run the reviewer with local openJiuwen")


def command(folder, pin, mode="--check"):
    return recovery.WALK + "desk-rescue " + mode + " " + recovery.identity((folder, pin))


def receipt(folder, report):
    pin = digest(report)
    at = report["pending"]
    reviewer = report["reviewer"]
    result = {"folder": str(folder), "page": str(folder / "index.html"), "report_sha256": pin,
              "stage": at["stage"], "slot": at["slots"][0], "slots": at["slots"], "turn": at["question"]["turn"],
              "answered": len(report["accepted"]), "check": command(folder, pin),
              "original_review": report["original_review"], "earlier_stops": len(report["earlier_stops"])}
    if reviewer is None:
        result["take_over"] = command(folder, pin, "--take-over")
    return result


def materials(inputs):
    return {name + ".json": canonical(source) for name, source in
            (("review", inputs.source), ("a", inputs.a), ("b", inputs.b)) if source is not None}


def pages(inputs, report):
    return {"report.json": canonical(report), "index.html": view.page(inputs, report), **materials(inputs)}


def save(folder, entries, inputs, report, check, checkpoints):
    check()
    group.publish(folder, entries, pages(inputs, report), {}, checkpoints, command(folder, digest(report)))
    check()
    return receipt(folder, report)


@contextmanager
def originals(args, record, check, entries, items, review, first, second):
    """Only an explicitly requested rescue may turn a compact record into a full private handoff."""
    if record is None:
        yield entries, rescue.Inputs(items, review, first, second)
    elif not args.case:
        yield [(args.file, args.pin)], rescue.Inputs([desk_review.Checked(args.pin, None, record)])
    else:
        packet = handoff.compose((files.directory(args.case[0]), args.case[1]), record, check)
        pin = digest(packet)
        with TemporaryDirectory(prefix=".rescue-", dir=transfer.output_folder(None).parent) as tmp:
            path = Path(tmp) / group.name(1)
            io.write_new(path, canonical(packet))
            yield [(path, pin)], rescue.Inputs([desk_review.Checked(pin, None, record)])


def capture(args, folder, unchanged, checkpoints, *, record=None, entries=None, items=None, review=None,
            first=None, second=None, nonce=None, lab=None):
    """Record frames in memory. A clean EOF on the next question is the only publication trigger."""
    pairs = []

    def disconnect(question):
        unchanged()
        with originals(args, record, unchanged, entries, items, review, first, second) as (original, inputs):
            report = rescue.interrupted(inputs, nonce, lab, pairs, question)
            saved = save(folder, original, inputs, report, unchanged, checkpoints)
        checkpoints.interruption = saved

    def respond(question):
        answer = refund_consult.stream_answer(*args.streams, question, on_disconnect=disconnect)
        pairs.append((question, answer))
        return answer

    return respond


def restore(folder, saved, progress, *, open_case=None):
    """Read fixed filenames only. Derive every session and question from the checked originals."""
    pins = saved["inputs"]
    fields(pins, "entries", "review", "a", "b")
    if pins["review"] is None:
        pin, = pins["entries"]
        entries = [(folder / group.name(1), pin)]
        items, _ = group.verify(entries, progress, restore=open_case)
        return entries, rescue.Inputs(items)
    progress["component"] = "review.json"
    schema, entries, policies = group.load(folder, pins["review"])
    progress.pop("component")
    items, _ = group.verify(entries, progress, restore=open_case)
    progress["component"] = "review.json"
    source = group.desk_report(items, schema, policies)
    need(digest(source) == pins["review"], "REVIEW_MISMATCH")
    progress.pop("component")

    def candidate(side, before):
        progress["component"] = side + ".json"
        raw = single.received((folder / (side + ".json"), pins[side]), bench.LIMIT)
        result = bench.assemble(source, items, rule=raw["rule"], progress=progress, before=before, saved=raw)
        progress.pop("component")
        return result

    a = candidate("a", None) if pins["a"] is not None else None
    b = None
    if pins["b"] is not None:
        need(a is not None, "LAB_PAIR")
        b = candidate("b", a)
        if saved["lab"]["examples"]:
            need(a["rule"] == trial.FAULTY and
                 canonical(bundle.controls(source, items, a, progress)) == canonical(b), "LAB_EXAMPLE")
    return entries, rescue.Inputs(items, source, a, b)


def receive(pair, progress):
    folder = files.directory(pair[0])
    progress["component"] = "report.json"
    saved = single.received((folder / "report.json", pair[1]), rescue.LIMIT)
    need(saved["schema"] == rescue.SCHEMA, "RESCUE_SCHEMA")
    progress.pop("component")
    entries, inputs = restore(folder, saved, progress)
    progress["component"] = "report.json"
    report = rescue.verify(inputs, saved)
    progress.pop("component")
    payload = pages(inputs, report)

    def check():
        group.exact(folder, entries, payload, progress)

    check()
    return folder, entries, inputs, report, check


def run(args, progress, checkpoints):
    need(not args.check or (not args.out and not args.sdk_python), "CHECK_READ_ONLY")
    source, entries, inputs, report, check = receive(args.check or args.take_over, progress)
    dispatch = None
    if args.check:
        info = receipt(source, report)
    else:
        target = files.destination(args.out or files.ROOT / ".local" / ("desk-rescue-" + uuid4().hex), [source])
        recovery.argument(target)
        progress["stage"] = "reviewer"
        report = rescue.take_over(inputs, report)
        if args.sdk_python:
            reviewer = report["reviewer"]
            need(reviewer["mode"] == "conversation", "RESCUE_SINGLE_ONLY")
            branch = reviewer["route"]
            need(branch["reason"] != "NO_RECORDED_READ", "NO_RECORDED_READ")
            at = report["pending"]
            position = {"slots": at["slots"], "record_sha256": at["record_sha256"], "rule": "by-evidence"}
            expected = {**branch, "from_sha256": at["prompt_sha256"]}
            dispatch = sdk.dispatch(args.sdk_python, target, inputs.items, check, report, progress,
                                    checkpoints, [(position, expected)], [])
        info = save(target, entries, inputs, report, check, checkpoints)
    return {"status": "RESCUE_CHECKED" if args.check else "RESCUE_REVIEWED", **info, "report": report,
            "sdk_this_command": dispatch, "writes_authorized": False, "new_refund_attempts": 0,
            "provider_requests": 0}


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            result = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = {"status": "RESCUE_STOPPED", "reason": "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else reason,
                  "writes_authorized": False, "provider_requests": 0, "new_refund_attempts": 0,
                  **checkpoints.stopped(progress)}
    if args.json:
        print(canonical(result).decode())
    else:
        view.show(result, args.en)
    return 3 if result["status"] == "RESCUE_STOPPED" else 2
