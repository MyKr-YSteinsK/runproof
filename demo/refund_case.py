"""Follow a synthetic timeout from its original decision through intake and finance review."""
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case_source as source, refund_case_view, refund_collection, refund_trace, verify_refunds
from demo.refund_report import VERDICTS
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_case as case, refund_trace as trace
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment

SCHEMA = "runproof-timeout-investigation/v1"


def display_options(command):
    command.add_argument("--fresh-tools", action="store_true",
                         help="launch the offline tools again even for identical verified input in this command")
    group = command.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true", help="return a machine-readable receipt")
    group.add_argument("--en", action="store_true", help="explain the next step in English")


def arguments():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="command", required=True)
    for cmd, help_text in (("start", "run three new synthetic cases, or six with --sdk-python"),
                           ("reuse", "investigate an existing comparison with no new transactions")):
        p = modes.add_parser(cmd, help=help_text, allow_abbrev=False)
        display_options(p)
        if cmd == "reuse":
            p.add_argument("--source", type=Path, required=True, action=io.Once, help="original rehearsal folder")
            p.add_argument("--expect-source-sha256", required=True, action=io.Once,
                           help="three: projection_sha256, six: report_sha256")
        p.add_argument("--cell", action=io.Once, help="A-follow, B-follow, C-follow or the six-case -sequence variants")
        p.add_argument("--out", action=io.Once, type=Path, help="new direct child of .local/rpf-128-129")
        p.add_argument("--sdk-python", type=Path, action=io.Once, help="trusted locked SDK python.exe, no installation")
    verify = modes.add_parser("verify", help="rebuild an entire received case without an SDK", allow_abbrev=False)
    display_options(verify)
    verify.add_argument("folder", type=Path, help="case folder under .local/rpf-128-129")
    verify.add_argument("--expect-case-sha256", required=True, action=io.Once)
    verify.add_argument("--event", type=Path, action=io.Once, help="also check an event file, regardless of its name")
    compare = modes.add_parser("compare", help="compare two advisers, query the risk list and hand over one folder",
                               allow_abbrev=False)
    display_options(compare)
    start = compare.add_mutually_exclusive_group(required=True)
    start.add_argument("--new", action="store_true", help="create a new synthetic case first (six with --via openjiuwen)")
    start.add_argument("--case", action="append", nargs=2, metavar=("CASE", "SHA256"),
                       help="reuse a checked case, once per source, without new transactions")
    start.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                       help="independently rebuild a whole review without the SDK or the query process")
    compare.add_argument("--versions", action=io.Once, nargs=2, metavar=("COMPARISON", "SHA256"),
                         help="use an existing comparison for --case instead of the two sample rules")
    compare.add_argument("--full", action="store_true", help="exercise all 16 delivery conditions per cell")
    compare.add_argument("--via", action=io.Once, choices=("offline", "openjiuwen", "mcp"),
                         help="local query process, default offline. Other choices need the locked project SDK")
    compare.add_argument("--out", action=io.Once, type=Path, help="new direct child of .local/rpf-128-129")
    return parser


def investigate(original, cell, channel=None):
    def dispatch(args):
        return native.run_session(channel, args, collection=True)

    return case.investigate(original.report, original.events, cell,
                            dispatch=dispatch if channel else None, query=channel.run if channel else None)


def record(original, investigation, finances):
    return {"schema": SCHEMA, "source": original.summary(), **investigation.summary(),
            "finance": None if finances is None else {
                "sha256": ledger.digest(ledger.encode(finances)), "records": finances["records"]},
            "synthetic": True, "issuer_verified": False, "writes_authorized": False, "provider_requests": 0}


def receipt(folder, result, command, calls=None):
    original = result["source"]
    decision = result["decision"]
    return {"status": "CASE_VERIFIED" if command == "verify" else "CASE_READY", "cell": result["cell"],
            "folder": str(folder), "html": str(folder / "index.html"), "case_sha256": digest(result),
            "source": str(folder / "source"), "source_sha256": original["pin"], "engine": original["engine"],
            "source_sessions": original["sessions"], "source_refusals": original["refused_config_proposals"],
            "source_retries": sum(row["refund_retries"] for row in result["cells"]),
            "refund_attempts_this_command": original["sessions"] if command == "start" else 0,
            "finding_at_decision": decision["finding_at_decision"], "controller": decision["controller_verdict"],
            "after_close_receipt": result["after_close"] is not None, "finance_compared": bool(result["finance"]),
            "sdk_review_steps_this_command": calls or [], "provider_requests": 0, "writes_authorized": False}


def create(folder, original, cell, sdk):
    calls = []
    with native.session(sdk, folder / "framework") if sdk else nullcontext() as channel:
        review = investigate(original, cell, channel)
        if channel:
            for step in review.stages.values():
                calls.extend(row["tool"] for row in step["trace"])
                calls.extend(step["inquiry"])
        finances = None
        if review.has_receipt:
            samples = trace.examples(review.subject, review.control)
            packets = refund_trace.exercise_packets(samples, channel)
            finances = trace.reconcile(review.subject, packets, review.control)
            if channel:
                calls.extend(tool for packet in packets.values() for actions in packet.report["checks"].values()
                             for tool in actions)
    original.recheck()
    result = record(original, review, finances)
    target = folder / "case"
    target.mkdir()
    original.copy(target / "source")
    for key, stage in review.stages.items():
        dest = target / key
        dest.mkdir()
        items = refund_collection.package(stage, review.deliveries[key], embed_originals=True)
        for name, data in items.items():
            io.write_new(dest / name, data)
    if finances:
        refund_trace.save(target / "finance", finances, packets, original.recheck)
    original.recheck()
    io.write_new(target / "index.html", refund_case_view.render(result, original.events, review.deliveries["missing"][0]))
    # The independently retained digest is only issued after the entire package exists.
    io.write_new(target / "case.json", canonical(result))
    return result, calls


def verified_case(folder, expected, progress):
    """Return the checked investigation only after validating the entire original package."""
    return verified_original(folder, expected, progress)[:3]


def verified_original(folder, expected, progress):
    """Retain the checked comparison when another operation needs all its cells."""
    folder = experiment.scope(folder)
    raw = source.raw(folder / "case.json")
    need(sha256(raw).hexdigest() == expected, "WRONG_CASE")
    saved = strict(raw)
    need(saved["schema"] == SCHEMA and isinstance(saved["cell"], str), "CASE_FORMAT")
    progress["stage"] = "source"
    original = source.verified(folder / "source", saved["source"]["pin"], delivered=saved["source"]["files"])
    progress["stage"] = "collection"
    review = investigate(original, saved["cell"])
    allowed = {"case.json", "index.html", "source", *review.stages}
    source.contents(folder, allowed | ({"finance"} if review.has_receipt else set()))
    for name, stage in review.stages.items():
        progress["stage"] = name
        refund_collection.verify(folder / name, digest(stage), stage, review.deliveries[name], embed_originals=True)
    finances = None
    if review.has_receipt:
        progress["stage"] = "finance"
        _, finances = refund_trace.verify_trace(folder / "finance", saved["finance"]["sha256"],
                                                review.subject, review.control, None)
    progress["stage"] = "case"
    result = record(original, review, finances)
    need(canonical(result) == raw == source.raw(folder / "case.json"), "CASE_MISMATCH")
    page = refund_case_view.render(result, original.events, review.deliveries["missing"][0])
    need(page == source.raw(folder / "index.html"), "CASE_PAGE")
    original.recheck()
    return folder, result, review, original


def verify(args, progress):
    folder, result, _ = verified_case(args.folder, args.expect_case_sha256, progress)
    response = receipt(folder, result, "verify")
    if args.event:
        progress["stage"] = "event"
        response["event"] = case.identify_event(result, refund_collection.read(args.event))
    return response


def run(args, progress, *, choose_cell=None, source_ready=None):
    need(refund_case_view.page_template().is_valid(), "CASE_TEMPLATE")
    if args.command == "verify":
        return verify(args, progress)
    folder = experiment.scope(args.out or source.six.REHEARSAL_ROOT / ("review-" + uuid4().hex))
    need(not folder.exists(), "OUTPUT_EXISTS")
    sdk = args.sdk_python
    fresh = args.command == "start"

    def selected(engine):
        return case.select(engine, choose_cell(engine) if choose_cell else args.cell)[0]

    def checked(path, pin):
        progress["stage"] = "source"
        original = source.verified(path, pin)
        if source_ready:
            source_ready(original)
        return original

    if fresh:
        cell = selected("openjiuwen" if sdk else "reference")
        path = folder / "original"
    else:
        path = experiment.scope(args.source)
        need(not folder.resolve().is_relative_to(path.resolve()), "OUTPUT_INSIDE_INPUT")
    need(folder.parent == source.six.REHEARSAL_ROOT, "OUTPUT_DIRECT_CHILD")
    if not fresh:
        pin = args.expect_source_sha256
        original = checked(path, pin)
        cell = selected(original.engine)
    if sdk:
        progress["stage"] = "environment"
        source.check_sdk(sdk)
    progress["stage"] = "destination"
    folder.mkdir(parents=True)
    if fresh:
        progress.update(stage="original", original=str(path))
        pin = source.start(path, sdk)
        original = checked(path, pin)
    # Always recover a completed run with 'reuse'. Never fall back to 'start'.
    progress.update(stage="investigation", source=str(path), source_sha256=pin, cell=cell)
    result, calls = create(folder, original, cell, sdk)
    return receipt(folder / "case", result, args.command, calls)


def show(result, args):
    if args.json:
        print(canonical(result).decode())
        return

    def say(zh, en):
        print(en if args.en else zh)

    if result["status"] == "CASE_STOPPED":
        print("CASE_STOPPED ·", result["stage"], "·", result["reason"])
        if result.get("source_file"):
            print(result["source_file"])
        if result.get("source_sha256"):
            say("原场已保存。用 reuse 和下方原场指纹在新目录继续，勿重跑退款。",
                "Use reuse with this source and digest in a new folder. Do not repeat the refunds.")
            print(result["source"], result["source_sha256"], sep="\n")
        elif result.get("original"):
            say("保留目录，先检查是否已经生成完整原场。不要重新发起退款。",
                "Keep the folder and inspect the original run before proceeding. Do not repeat refunds.")
            print(result["original"])
        elif result["stage"] == "environment":
            say("先核对 SDK 环境。本次尚未创建演练目录。", "Check the SDK environment first. No run folder was created.")
        elif result["reason"] == "OUTPUT_EXISTS":
            say("已保留原目录。接手时用 reuse，核对交接用 verify。", "Folder preserved. Use reuse or verify to continue.")
        elif result["reason"] in ("OUTPUT_DIRECT_CHILD", "EVALUATION_OUTPUT_SCOPE"):
            say("请使用 .local/rpf-128-129 内的目录。输出只能放在它的下一层新目录。",
                "Use a directory under .local/rpf-128-129. Choose a new direct child for output.")
        else:
            say("请核对上方步骤对应的原件与另存的指纹。", "Check the named step, its originals and the independent digest.")
        return
    print(result["status"], "·", result["cell"], "·", VERDICTS[result["controller"]][int(args.en)])
    n, held, retries = result["source_sessions"], result["source_refusals"], result["source_retries"]
    say(f"原场 {n} 笔合成退款，拦下 {held} 次配置提议，退款重试 {retries} 次。",
        f"Original run · {n} synthetic refunds, {held} blocked configuration proposals, {retries} refund retries.")
    steps = len(result["sdk_review_steps_this_command"])
    attempts = result["refund_attempts_this_command"]
    say(f"本次发起 {attempts} 笔合成退款，openJiuwen 复查 {steps} 步，模型请求 0。",
        f"This command · {attempts} synthetic refunds, {steps} openJiuwen review steps, 0 model requests.")
    if "event" in result:
        event = result["event"]
        print(event["status"], event["cell"] or "")
        if event["status"] != "MATCH":
            say("文件不属于这笔，请保留并核对来源。", "File does not match. Keep it and check the source.")
    say("在浏览器中打开", "Open in your browser")
    print(Path(result["html"]).as_uri())
    say("换人复核时单独保留这枚指纹", "Keep this digest separate for verification")
    print(result["case_sha256"])


def main(argv=None):
    args = arguments().parse_args(argv)
    if args.command == "compare":
        from demo import refund_compare
        return refund_compare.main(args)
    progress = {"stage": "input"}
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            result = run(args, progress)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = {"status": "CASE_STOPPED", "reason": reason, "writes_authorized": False, **progress}
        if isinstance(exc, source.SourceFileError):
            result.update(reason=str(exc), source_file=exc.name)
        if "source_sha256" in result:
            result["next"] = "REUSE_CHECKED_SOURCE"
        elif "original" in result:
            result["next"] = "PRESERVE_AND_CHECK_ORIGINAL"
        show(result, args)
        return 3
    show(result, args)
    return 0 if result.get("event", {}).get("status", "MATCH") == "MATCH" else 2


if __name__ == "__main__":
    raise SystemExit(main())
