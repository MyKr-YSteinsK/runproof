"""Host a redacted exchange for a verified refund. No program paths come from the participant."""
import os
from pathlib import Path
from uuid import uuid4

from community.openjiuwen import evidence, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_relay_files as files
from demo import refund_consult_view as view
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_consult as consult
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need, strict

COMMANDS = ("consult", "turn", "recheck")
EXAMPLES = {
    "late": ("ticket", (), ("wrong", "right")),
    "other": ("other", (), ("right",)),
    "missing-ticket": ("events", ("right",), ()),
    "empty": ("none", ("right",), ("right",)),
    "ready": ("both", (), ()),
    "unavailable": ("ticket", (), ("unavailable",)),
    "declined": ("ticket", (), ("declined",)),
    "copy": ("ticket", (), ("wrong", "copy")),
}
BOUNDARY = {"writes_authorized": False, "refund_attempts": 0, "provider_requests": 0, "issuer_verified": False}


def input_options(p, prefix=""):
    p.add_argument("--" + prefix + "scenario", action=io.Once, choices=(*EXAMPLES, "supplied"))
    p.add_argument("--" + prefix + "item", action="append", type=Path, help="supplied only, initial file in receipt order")
    p.add_argument("--" + prefix + "offer", action="append", nargs=3, metavar=("WHO", "FILE", "SHA256"),
                   help="supplied only, one per reply. For a negative answer use WHO declined - or WHO unavailable -")


def commands(modes):
    for name, label in zip(COMMANDS, ("choose each contact and read, or run the offline example",
                                      "hand a separate participant one public question",
                                      "rebuild the consultation and saved files from the original case"), strict=True):
        p = modes.add_parser(name, help=label, allow_abbrev=False)
        refund_case.display_options(p)
        p.add_argument("--case", required=True, action=io.Once, nargs=2, metavar=("CASE", "SHA256"))
        input_options(p)
        if name != "recheck":
            p.add_argument("--out", action=io.Once, type=Path, help="new directory under .local")
        if name == "turn":
            p.add_argument("--stdio", action="store_true",
                           help="exchange one JSON line per turn, write the host receipt to stderr")
            p.add_argument("--resume", action=io.Once, nargs=2, metavar=("TURN", "PRIVATE_SHA256"))
            p.add_argument("--reply", action=io.Once, nargs=2, metavar=("FILE", "SHA256"))
        if name == "consult":
            p.add_argument("--interactive", action="store_true", help="choose each action in this terminal")
            p.add_argument("--sdk-python", action=io.Once, type=Path, help="check with the locked, offline SDK")
        if name == "recheck":
            p.add_argument("--prior", action=io.Once, nargs=2, required=True, metavar=("FOLDER", "CONSULT_SHA256"))


def inputs(args, origin):
    scenario = args.scenario or "late"
    if scenario != "supplied":
        need(not (args.offer or args.item), "USE_SUPPLIED")
        original = files.read(Path(args.case[0]) / "matched/events.jsonl")
        return consult.example(origin, original, *EXAMPLES[scenario])
    need(len(args.item or []) <= consult.collection.MAX_FILES and len(args.offer or []) <= 4, "LIMIT")
    offers = {}
    for owner, path, pin in args.offer or []:
        need(owner in consult.ROLES, "UNKNOWN_CONTACT")
        if path in consult.NO_FILE:
            need(pin == "-", "NO_FILE_EXPECTED")
            offer = consult.Offer(path)
        else:
            # The caller pre-registers each digest. A declined or unrequested file is never opened.
            offer = consult.Offer(pin, lambda p=path: files.read(p))
        offers.setdefault(owner, []).append(offer)
    return consult.exercise(origin, [files.read(path) for path in args.item or []], offers)


def saved(pair, name):
    raw = files.pinned(pair, name)
    document = strict(raw)
    need(raw == canonical(document), "NONCANONICAL_FILE")
    return document


def preview(run):
    return {"prompt.json": canonical(run.prompt()), "private.json": canonical(run.record())}


def compare(folder, expected, *, relay=False):
    need({p.name for p in files.directory(folder).iterdir()} == set(expected) | ({"relay"} if relay else set()),
         "CONSULT_FILES")
    for name, data in expected.items():
        need(files.read(folder / name, len(data)) == data, "CONSULT_CHANGED")


def next_turn(problem, resume, reply):
    if not resume:
        return consult.Consultation(problem, uuid4().hex)
    run = consult.rebuild(problem, saved(resume, "private.json"))
    need(run.participant == "external", "PARTICIPANT")
    compare(files.directory(resume[0]), preview(run))
    raw = files.read(reply[0], 4096)
    need(evidence.digest(raw) == reply[1], "WRONG_REPLY")
    run.answer(strict(raw))
    return run


def stream_answer(reader, writer, prompt, *, on_disconnect=None):
    """One bounded JSON line in each direction. The host never starts a participant program."""
    line = canonical({"prompt": prompt, "prompt_sha256": digest(prompt)}) + b"\n"
    need(writer.write(line) == len(line), "CHECK_PROMPT_WRITE")
    writer.flush()
    raw = reader.readline(4097)
    # An incomplete or invalid frame must never be treated as a missing answer.
    if raw == b"" and on_disconnect is not None:
        on_disconnect(prompt)
        raise ValueError("ANSWER_STREAM_ENDED")
    need(len(raw) <= 4096 and raw.endswith(b"\n"), "CHECK_REPLY_LINE")
    frame = strict(raw)
    fields(frame, "reply", "reply_sha256")
    need(digest(frame["reply"]) == frame["reply_sha256"], "WRONG_REPLY")
    return frame["reply"]


def finish_stream(streams, reason="EXTRA_REPLY"):
    """Close questions once per exchange, then require EOF before publishing anything."""
    reader, writer = streams
    # CPython otherwise leaves the inherited stdout descriptor open. A peer
    # waiting for the last question would never close its own answer stream.
    raw = getattr(writer, "raw", writer)  # -u exposes the underlying FileIO directly.
    fd = raw.fileno() if getattr(raw, "closefd", True) is False else None
    writer.close()
    if fd is not None:
        os.close(fd)
    need(reader.read(1) == b"", reason)


EXTRA_ANSWER = ("最后一答后还有额外内容。没有保存完整报告，请核对答题程序和收发记录。勿重发退款。",
                "Extra bytes after the last answer. No complete report saved. Check the participant and streams. Do not retry.")


def exchange(args, problem, snapshot):
    if getattr(args, "stdio", False):
        run = consult.Consultation(problem, uuid4().hex, participant="stream")
        while not run.outcome:
            if run.steps:
                check_selected(args, run)
                need(snapshot == files.case_files(args.case), "SOURCE_CHANGED")
            run.answer(stream_answer(*args.streams, run.prompt()))
        finish_stream(args.streams)
        return run
    if args.command == "turn":
        return next_turn(problem, args.resume, args.reply)
    if args.command == "recheck":
        run = consult.rebuild(problem, saved(args.prior, "consult.json"))
        need(run.outcome is not None, "INCOMPLETE_CONSULT")
        return run
    run = consult.Consultation(problem, uuid4().hex, participant="interactive" if args.interactive else "local_rule")
    while not run.outcome:
        public = run.prompt()
        action = view.choose(public, args.en) if args.interactive else consult.select(public)
        run.choose(action)
    return run


def complete(run, folder, create, calls):
    record = run.record()
    expected = {"index.html": view.render(record), "consult.json": canonical(record)}
    if create:
        folder.mkdir()
        files.publish(run.current, folder / "relay")
        for name, data in expected.items():
            io.write_new(folder / name, data)
    compare(folder, expected, relay=True)
    files.verify(run.current, (folder / "relay", record["relay_sha256"]))
    return {**BOUNDARY, "status": "CONSULT_SAVED" if create else "CONSULT_VERIFIED", "folder": str(folder),
            "html": str(folder / "index.html"), "recomputed": not create, "consult_sha256": digest(record),
            "relay_sha256": record["relay_sha256"], "review": run.outcome["review"], "complete": record["complete"],
            "participant": run.participant, "answers": [view.response(s) for s in run.steps],
            "actions": [s["reply"]["action"] for s in run.steps], "observed": record["observed"],
            "original": record["original"]["decision"], "result": run.outcome, "sdk_calls": calls,
            "excluded": record["excluded"], "explanation": view.explanation(record)}


def check_selected(args, run):
    """Recheck just the external originals used in this round, including a copy or a misdirected reply."""
    if args.scenario != "supplied":
        return
    need([files.read(p) for p in args.item or []] == run.problem.origin.files, "SOURCE_CHANGED")
    for owner in consult.ROLES:
        queue = run.problem.offers.get(owner, [])
        contacts = [c for c in run.contacts if c["to"] == owner]
        for item, contact in zip(queue, contacts):
            if contact["file"]:
                item.load()


def execute(args, review_tools):
    verifying = args.command == "recheck"
    sdk = getattr(args, "sdk_python", None)
    resume = getattr(args, "resume", None)
    need(not (getattr(args, "stdio", False) and resume), "STREAM_STARTS_FRESH")
    need(bool(resume) == bool(getattr(args, "reply", None)), "RESUME_AND_REPLY_REQUIRED_TOGETHER")
    need(not (getattr(args, "interactive", False) and args.json), "INTERACTIVE_TEXT_ONLY")
    if sdk:
        need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    if verifying:
        folder = files.directory(args.prior[0])
        files.pinned(args.prior, "consult.json")
    else:
        out = files.destination(args.out, [args.case[0]] + ([resume[0]] if resume else []))
        supplied = [p for _, p, _ in args.offer or [] if p not in consult.NO_FILE]
        paths = [*supplied, *(args.item or []), *([args.reply[0]] if resume else [])]
        need(all(not Path(os.path.abspath(p)).is_relative_to(out) for p in paths), "OUTPUT_INSIDE_INPUT")
        folder = out / "consultation"
    snapshot = files.case_files(args.case)
    origin = files.from_case(args.case, "other")
    need(snapshot == files.case_files(args.case), "SOURCE_CHANGED")
    run = exchange(args, inputs(args, origin), snapshot)
    record = run.record()
    calls = []
    if not verifying:
        if sdk:
            from demo.refund_case_source import check_sdk
            check_sdk(sdk)
            out.mkdir()
            with native.session(sdk, out / "framework") as channel:
                consult.rebuild(inputs(args, origin), record, **review_tools(channel, calls))
        # Reopen all selected originals and replay each step before publishing. Never prompt a human twice.
        again = inputs(args, origin)
        if resume:
            rebuilt = next_turn(again, resume, args.reply)
            need(canonical(rebuilt.record()) == canonical(record), "CONSULT_CHANGED")
        else:
            consult.rebuild(again, record)
    need(snapshot == files.case_files(args.case), "SOURCE_CHANGED")
    if not verifying and not sdk:
        out.mkdir()
    if run.outcome is not None:
        result = complete(run, folder, not verifying, calls)
        check_selected(args, run)
        need(snapshot == files.case_files(args.case), "SOURCE_CHANGED")
        return result
    raw = preview(run)
    for name, data in raw.items():
        io.write_new(out / name, data)
    compare(out, raw)
    check_selected(args, run)
    return {**BOUNDARY, "status": "QUESTION_READY", "review": False, "folder": str(out),
            "turn": len(run.steps) + 1, "private_sha256": digest(record), "prompt_sha256": digest(run.prompt())}


def show(result, say):
    print(result["status"])
    folder = Path(result["folder"])
    if result["status"] == "QUESTION_READY":
        say("只交出 prompt.json 和它的指纹。", "Share only prompt.json and its digest.")
        print(folder / "prompt.json", result["prompt_sha256"], sep="\n")
        say("由宿主单独保管本轮目录和私有指纹。", "Keep this turn directory and private digest with the host.")
        print(folder, result["private_sha256"], sep="\n")
        return
    say(*view.PARTICIPANTS[result["participant"]])
    for i, (action, answer) in enumerate(zip(result["actions"], result["answers"], strict=True), 1):
        print(i, end="  ")
        say(*view.ACTIONS[action])
        if answer:
            say(*view.arrival(answer))
    zh, en = view.DECISIONS[result["result"]["decision"]]
    say("本轮判断 · " + zh, "This inquiry · " + en)
    say(*result["explanation"])
    zh, en = view.RESULTS[result["original"]]
    say("原决定 · " + zh, "Original decision · " + en)
    if result["excluded"]:
        say("另有不符来件，保留文件核对来源。", "Keep the mismatched files and check their source.")
    say("请勿重发退款。", "Do not retry the refund.")
    if result["review"]:
        say("仍需人工复核。", "Manual review is still required.")
    print(Path(result["html"]).as_uri())
    say("单独保留调查指纹", "Keep the consultation digest separately")
    print(result["consult_sha256"])
