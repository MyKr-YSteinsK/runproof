"""Ask a useful question before opening a single candidate. Synthetic, local, no account needed."""
from contextlib import nullcontext
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from community.openjiuwen import evidence, refund_ledger as ledger, review_refunds as io
from demo import clarify_sources as sources, clarify_view as view, refund_case, refund_relay_files as files
from demo import refund_case_source as source, verify_refunds
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import clarification as trial
from integrations.openjiuwen.inquiry import clarify_agent
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

LIMIT = 65536


def parser():
    cli = io.Parser(description=__doc__, allow_abbrev=False)
    modes = cli.add_subparsers(dest="mode", required=True)
    start = modes.add_parser("start", help="create local examples or import one existing comparison", allow_abbrev=False)
    group = start.add_mutually_exclusive_group()
    group.add_argument("--domain", choices=("refund", "config"), action=io.Once,
                       help="new synthetic examples, six config saves by default or three refunds")
    group.add_argument("--case", nargs=2, action=io.Once, metavar=("CASE", "PIN"),
                       help="use an existing refund case without issuing another request")
    reuse = modes.add_parser("reuse", help="try a different route with the same desk", allow_abbrev=False)
    reuse.add_argument("desk", type=Path)
    reuse.add_argument("pin")
    check = modes.add_parser("check", help="replay the record or downloaded JSON with the original desk", allow_abbrev=False)
    check.add_argument("record", type=Path)
    check.add_argument("pin")
    check.add_argument("--desk", type=Path, action=io.Once,
                       help="complete desk under .local/rpf-128-129, defaults to the desk next to the record folder")
    for cmd in (start, reuse):
        cmd.add_argument("--turn", type=int, action=io.Once, choices=range(1, 7), help="request number within the examples")
        cmd.add_argument("--limit", type=int, choices=range(3), action=io.Once, help="maximum questions (default 2)")
        cmd.add_argument("--rotate", type=int, choices=range(6), action=io.Once, help="move the first N entries to the end")
        cmd.add_argument("--condition", choices=trial.CONDITIONS, action=io.Once)
        cmd.add_argument("--lookup", choices=trial.INDEX_MODES, nargs="?", const="recorded", action=io.Once,
                         help="use original deposit metadata instead of questioning the applicant")
        cmd.add_argument("--out", type=Path, action=io.Once, help="new directory immediately under .local/rpf-128-129")
    for cmd in (start, reuse, check):
        cmd.add_argument("--sdk-python", type=Path, action=io.Once, help="checked local openJiuwen SDK, no model request")
        refund_case.display_options(cmd)
    return cli


def _load(args):
    path = Path(os.path.abspath(args.record))
    if path.suffix.lower() == ".json":
        need(args.desk is not None, "NEED_DESK")
        record, page = path, None
    else:
        path = files.directory(path)
        source.contents(path, {"report.json", "index.html"})
        record, page = path / "report.json", path / "index.html"
    raw = files.read(record, LIMIT)
    need(PIN.fullmatch(args.pin) and evidence.digest(raw) == args.pin, "REPORT_PIN")
    doc = strict(raw)
    need(doc["schema"] in (trial.REPORT, trial.LOOKUP_REPORT) and type(doc["options"]) is dict
         and ("lookup" in doc["options"]) == (doc["schema"] == trial.LOOKUP_REPORT)
         and canonical(doc) == raw, "REPORT_FORMAT")
    return doc, files.directory(args.desk or path.parent / "desk"), record, page


def _target(out):
    parent = source.six.REHEARSAL_ROOT
    target = refund_case.experiment.scope(out or parent / ("clarify-" + uuid4().hex))
    need(target.parent == parent and not os.path.lexists(target), "NEW_DIRECT_CHILD")
    return target


def _prepare(args, progress):
    if args.mode == "check":
        saved, desk, record, page = _load(args)
        return desk, saved["desk_sha256"], saved["turn"], saved["options"], saved, record, page
    if args.lookup:
        need(args.limit is None, "LOOKUP_OPTIONS")
        trial.index_options(args.lookup, args.condition or "available")
    need(args.condition != "interactive" or not args.json, "INTERACTIVE_OUTPUT")
    target = _target(args.out)
    if args.mode == "start":
        domain = "refund" if args.case else args.domain or "config"
        if args.case:
            need(files.directory(args.case[0]).is_relative_to(source.six.REHEARSAL_ROOT), "REFUND_DESK_SCOPE")
            files.pinned(args.case, "case.json")
        if not args.case and domain == "refund":
            need((args.turn or 3) <= 3 and (args.rotate or 0) < 3, "THREE_CELLS")
        progress.update(stage="source", work=str(target))
        target.mkdir(parents=True)
        desk = target / "desk"
        pin = sources.issue(desk, domain, args.case)
    else:
        desk, pin = files.directory(args.desk), args.pin
        summary = sources.read(desk, pin)
        if summary["domain"] == "refund":
            size = len(source.layout(summary["comparison"]["engine"])[0])
            need((args.turn or 3) <= size and (args.rotate or 0) < size, "CELL_RANGE")
        need(not target.is_relative_to(desk), "SEPARATE_OUTPUT")
        target.mkdir(parents=True)
    turn = args.turn or (3 if sources.read(desk, pin)["domain"] == "refund" else 2)
    progress.update(desk=str(desk), desk_sha256=pin, work=str(target), turn=turn)
    options = {"condition": args.condition or "available", "nonce": uuid4().hex, "rotation": args.rotate or 0}
    if args.lookup:
        options["lookup"] = args.lookup
    else:
        options["limit"] = 2 if args.limit is None else args.limit
    return desk, pin, turn, options, None, target / "record/report.json", target / "record/index.html"


def execute(args, progress):
    if args.sdk_python:
        source.check_sdk(args.sdk_python)
    desk, pin, turn, options, saved, record, page = _prepare(args, progress)
    checking = saved is not None
    progress.update(stage="request", desk=str(desk), desk_sha256=pin)
    calls = []
    if checking:
        sources.read(desk, pin)
    if args.sdk_python:
        # Keep worker scratch outside all supplied inputs, including on a read-only recheck.
        audit = _target(None)
        audit.mkdir(parents=True)
        worker = native.session(args.sdk_python, audit / "framework")
        progress["audit"] = str(audit)
    else:
        worker = nullcontext()
    with ledger.verified_batch(fresh=args.fresh_tools), worker as channel:
        task = sources.task(desk, pin, turn, channel, calls)
        if "lookup" in options:
            progress["stage"] = "lookup"
            doc = trial.by_index(task, pin, options, sources.deposits(desk, pin))
        else:
            progress["stage"] = "clarify"
            doc = trial.run(task, pin, options, prompt=view.prompt(args.en), chooser=clarify_agent.chooser(channel, calls),
                            card=lambda clues: view.instructions(args.en, clues),
                            replay=saved["exchange"]["public"]["answers"] if checking else None)
    progress["stage"] = "recheck"
    raw = canonical(doc)
    need(len(raw) <= LIMIT, "REPORT_SIZE")
    if checking:
        need(canonical(saved) == raw, "REPORT_CHANGED")
        if task.domain == "config":
            sources.audit_saves(desk, pin)
    html = view.render(doc) if page else None
    task.recheck()
    sources.read(desk, pin)
    if checking:
        if page:
            source.contents(page.parent, {"report.json", "index.html"})
            need(files.read(page, 1 << 20) == html, "PAGE_CHANGED")
        need(files.read(record, LIMIT) == raw, "REPORT_CHANGED")
    else:
        progress["stage"] = "save"
        record.parent.mkdir()
        io.write_new(page, html)
        io.write_new(record, raw)
        need(files.read(page, 1 << 20) == html and files.read(record, LIMIT) == raw, "DELIVERY_CHANGED")
        task.recheck()
        sources.read(desk, pin)
    selection = doc["exchange"]["selection"]
    new = args.mode == "start" and not args.case
    if "lookup" in options:
        extra = {"questions": [], "lookup": options["lookup"], "inventory_size": doc["exchange"]["inventory_size"],
                 "deposits": doc["exchange"]["deposits"], "reason": selection["reason"]}
    else:
        extra = {"questions": [a["field"] for a in doc["exchange"]["public"]["answers"]],
                 "reason": "WRONG_FILE" if selection["status"] == "WRONG_FILE" else doc["exchange"]["steps"][-1]["reason"]}
    return {"status": "CLARIFICATION_CHECKED" if checking else "CLARIFICATION_SAVED",
            "desk": str(desk), "desk_sha256": pin, "record": str(record), "report_sha256": digest(doc),
            "html": str(page) if page else None, "domain": task.domain, "turn": task.number,
            **extra,
            "position": selection["position"], "candidate_reads": selection["reads"], "match": selection["status"],
            "business": doc["business"], "review": doc["review"],
            "sdk_calls": calls, "audit": progress.get("audit"), "provider_requests": 0, "writes_authorized": False,
            "sources_checked": task.count if checking or task.domain == "refund" else 1,
            "new_synthetic_requests": task.count if new else 0, "refund_retries": 0, "issuer_verified": False}


def main(argv=None):
    args = parser().parse_args(argv)
    progress = {"stage": "input"}
    try:
        result = execute(args, progress)
    except (*verify_refunds.ERRORS, EOFError, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = dict(progress, status="CLARIFICATION_STOPPED", reason=reason, writes_authorized=False)
    if args.json:
        print(canonical(result).decode())
    else:
        view.show(result, args.en)
    if result["status"] == "CLARIFICATION_STOPPED":
        return 3
    return 2 if result["review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
