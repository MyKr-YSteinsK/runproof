"""Continue one registered synthetic refund without repeating a refund or discarding a wrong delivery."""
import argparse
from contextlib import redirect_stdout
from pathlib import Path
import re
import subprocess
import sys

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_consult, refund_relay_files as storage, verify_refunds
from demo import refund_contrast, refund_returns, refund_supplement, refund_trial, refund_versions
from demo.refund_collection_view import RESULTS
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_relay as relay
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


class Delivery(argparse.Action):
    """Keep ordinary deliveries and custodian parcels in the order supplied by the verifier."""
    def __call__(self, parser, namespace, values, option_string=None):
        batches = getattr(namespace, self.dest, None) or []
        setattr(namespace, self.dest, [*batches, (option_string[2:], values)])


def parse(argv):
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="command", required=True)
    refund_consult.commands(modes)
    refund_contrast.commands(modes)
    refund_trial.commands(modes)
    refund_supplement.commands(modes)
    refund_versions.commands(modes)
    refund_returns.commands(modes)
    for cmd, label in (("practice", "follow the wrong file with a matching reply from the same synthetic case"),
                       ("open", "adopt one or two verified intake receipts"),
                       ("add", "check the previous package before adding the last declared delivery"),
                       ("verify", "rebuild all batches, downloads and pages with ordinary Python")):
        p = modes.add_parser(cmd, help=label, allow_abbrev=False)
        refund_case.display_options(p)
        if cmd == "practice":
            p.add_argument("case", nargs=2, metavar="CASE_AND_SHA256", help="case folder and independent SHA-256")
        else:
            source = p.add_mutually_exclusive_group(required=True)
            source.add_argument("--case", nargs=2, action=io.Once, metavar=("FOLDER", "SHA256"))
            source.add_argument("--session", nargs=2, action=io.Once, metavar=("FOLDER", "SHA256"))
            p.add_argument("--from", dest="branch", choices=("missing", "other"), action=io.Once,
                           help="case only, default other (wrong event received)")
            p.add_argument("--note", action=io.Once, help="session only, original synthetic note")
            p.add_argument("--original", action="append", help="session only, independently registered reference")
            p.add_argument("--collection", nargs=2, action="append", metavar=("FOLDER", "SHA256"),
                           help="session only, original intake then optional second receipt")
            p.add_argument("--item", type=Path, action="append", default=[], help="session only, each initial file")
        if cmd in ("add", "verify"):
            p.add_argument("--prior", nargs=2, required=True, action=io.Once, metavar=("FOLDER", "SHA256"),
                           help="relay to extend or verify, with its separately retained digest")
            p.add_argument("--files", nargs="+", type=Path, dest="deliveries", action=Delivery, metavar="FILE",
                           help="one batch of loose files, repeat earlier batches in order")
            p.add_argument("--parcel", nargs=2, dest="deliveries", action=Delivery, metavar=("FOLDER", "SHA256"),
                           help="one custodian reply in delivery order")
        if cmd == "verify":
            p.add_argument("--practice", action="store_true", help="also check the exercise request and reply")
        else:
            p.add_argument("--out", type=Path, action=io.Once, help="fresh child of a local working directory")
            p.add_argument("--sdk-python", type=Path, action=io.Once, help="locked project SDK, offline")
    return parser.parse_args(argv)


def source(args):
    if args.command == "practice":
        return storage.from_case(args.case, "other")
    if args.case:
        need(not (args.collection or args.note is not None or args.original or args.item), "CASE_ONLY")
        return storage.from_case(args.case, args.branch or "other")
    need(not args.branch, "SESSION_ONLY")
    return storage.from_session(args.session, args.note, args.original, args.collection or [], args.item)


def review_tools(channel, calls):
    def dispatch(payload):
        trace = native.run_registered(channel, payload, "evidence_review")
        calls.extend(step["tool"] for step in trace)
        return trace

    def investigate(payload):
        report = channel.run(payload)
        calls.extend(step["action"] for step in report["steps"])
        return report

    return {"dispatch": dispatch, "investigate": investigate} if channel else {}


def apply(origin, deliveries, output, *, channel=None, calls=None):
    # A resumed shift dispatches only its last new batch. Prefixes always replay locally.
    tools = review_tools(channel, calls)
    current = relay.adopt(origin, **({} if deliveries else tools))
    for number, item in enumerate(deliveries, 1):
        files, manifest = storage.supplement(current, item, output)
        current = current.extend(files, parcel=manifest, **(tools if number == len(deliveries) else {}))
    return current


def prepare(args, out, original, *, exercise, create=False):
    deliveries = getattr(args, "deliveries", None) or []
    need(len(deliveries) < relay.desk.MAX_ROUNDS, "LIMIT")
    if args.command in ("add", "verify"):
        storage.pinned(args.prior, "relay.json")
    if args.command == "add":
        need(deliveries, "DELIVERY_REQUIRED")
    if exercise:
        need(args.case and not deliveries and getattr(args, "branch", None) in (None, "other"), "PRACTICE_ONLY")
    prefix = deliveries[:-1] if args.command == "add" else deliveries
    current = apply(original, prefix, out)
    if exercise:
        receipt = (out / "request", digest(current.record()))
        if create:
            out.mkdir()
            storage.publish(current, receipt[0])
        storage.verify(current, receipt)
        deliveries = [storage.practice_reply(args.case, current, out, create=create)]
    if args.command == "add":
        storage.verify(current, args.prior)
    if exercise or args.command == "add":
        files, manifest = storage.supplement(current, deliveries[-1], out)
        current = current.extend(files, parcel=manifest)
    if args.command == "verify":
        storage.verify(current, args.prior)
    return current, deliveries


def execute(args):
    if args.command == "review-positions":
        return refund_returns.execute(args)
    if args.command == "compare-versions":
        return refund_versions.execute(args)
    if args.command == "supplement":
        return refund_supplement.execute(args)
    if args.command == "trial":
        return refund_trial.execute(args)
    # Reopen and validate all files. Share identical pure plugin calls within this command only.
    with ledger.verified_batch(fresh=args.fresh_tools):
        return _single(args)


def _single(args):
    if args.command == "contrast":
        return refund_contrast.execute(args)
    if args.command in refund_consult.COMMANDS:
        return refund_consult.execute(args, review_tools)
    verify = args.command == "verify"
    exercise = args.command == "practice" or (verify and args.practice)
    calls = []
    if verify:
        target = storage.directory(args.prior[0])
        out = target.parent if exercise else target
    else:
        inputs = [args.case[0] if args.case else args.session[0]]
        inputs.extend(c[0] for c in getattr(args, "collection", None) or [])
        if args.command == "add":
            inputs.append(args.prior[0])
            inputs.extend(v[0] for k, v in args.deliveries or [] if k == "parcel")
        out = storage.destination(args.out, inputs)
        target = out / "relay"
        if args.sdk_python:
            need(args.sdk_python == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    # One independent replay per command. Pin every file around it, including financial evidence.
    if args.command in ("add", "verify"):
        storage.pinned(args.prior, "relay.json")
    before = storage.case_files(args.case) if args.case else None
    original = source(args)
    if before:
        need(before == storage.case_files(args.case), "SOURCE_CHANGED")
    current, deliveries = prepare(args, out, original, exercise=exercise, create=not verify and exercise)
    if not verify:
        if not exercise:
            out.mkdir()
        if args.sdk_python:
            from demo.refund_case_source import check_sdk
            check_sdk(args.sdk_python)
            with native.session(args.sdk_python, out / "framework") as channel:
                observed = apply(current.origin, deliveries, out, channel=channel, calls=calls)
            need(canonical(observed.record()) == canonical(current.record()), "WORKER_RESULT")
        # Re-open originals, prior views and sealed parcels after any worker and before publishing.
        again, _ = prepare(args, out, original if before else source(args), exercise=exercise)
        need(current.files == again.files and current.record() == again.record(), "INPUT_CHANGED")
    if before:
        need(before == storage.case_files(args.case), "SOURCE_CHANGED")
    if not verify:
        storage.publish(current, target)
    record = current.record()
    result = {k: record[k] for k in ("selected", "matched", "excluded", "missing", "complete", "review",
                                     "refund_attempts", "provider_requests", "issuer_verified", "writes_authorized")}
    return {**result, "status": "REVIEW_REQUIRED" if record["review"] else "CHECKED",
            "operation": args.command, "practice": exercise, "recomputed": verify,
            "folder": str(target), "html": str(target / "index.html"), "relay_sha256": digest(record),
            "batches": len(current.batches), "register_sha256": current.book.sha256,
            "limit_reached": current.exhausted, "issued": [] if current.exhausted else current.batches[-1]["issued"],
            "desk_sha256": current.batches[-1]["desk_sha256"],
            "collection_sha256": record["collection_sha256"], "sdk_calls": calls}


def show(result, args):
    if args.json:
        print(canonical(result).decode())
        return

    def say(zh, en):
        print(en if args.en else zh)

    if args.command == "review-positions":
        refund_returns.show(result, say)
        return
    if args.command == "compare-versions" and result["status"] != "RELAY_STOPPED":
        refund_versions.show(result, say)
        return
    if args.command == "supplement" and result["status"] != "RELAY_STOPPED":
        refund_supplement.show(result, say)
        return
    if args.command == "trial" and result["status"] != "RELAY_STOPPED":
        refund_trial.show(result, say)
        return
    if args.command == "contrast" and result["status"] != "RELAY_STOPPED":
        refund_contrast.show(result, say)
        return
    if args.command in refund_consult.COMMANDS and result["status"] != "RELAY_STOPPED":
        refund_consult.show(result, say)
        return
    print(result["status"])
    if result["status"] == "RELAY_STOPPED":
        print(result["reason"])
        if result["reason"] == "EXTRA_REPLY":
            say(*refund_consult.EXTRA_ANSWER)
            return
        say("保留原目录。请检查原件、另存的指纹和各批次的顺序。不要重发退款。",
            "Keep the originals. Check the independent digests and batch order. Do not retry the refund.")
        return
    print(result["selected"]["request"])
    say(*RESULTS[result["selected"]["decision"]])
    n, m, x = result["batches"], len(result["matched"]), len(result["excluded"])
    say(f"共 {n} 批，收齐 {m}/2 份，隔离 {x} 份。未发起退款。", f"{n} batches, {m}/2 matched, {x} set aside. No refunds sent.")
    if result["review"]:
        say("仍需人工核实。", "Review is still required.")
    if result["limit_reached"]:
        say("已达收件上限。保留各批原件和记录并转人工。", "Limit reached. Retain all deliveries for manual review.")
    for item in result["issued"]:
        print(item["to"], "desk/" + item["file"], item["reference"], sep="\n")
    say("打开本地交接记录", "Open the local handover")
    print(Path(result["html"]).as_uri())
    say("单独保留交接指纹", "Keep this handover digest separately")
    print(result["relay_sha256"])


def main(argv=None):
    args = parse(argv)
    if getattr(args, "stdio", False):
        # Reserve stdout for public questions. Keep the final report and any diagnostics with the host.
        args.streams = (sys.stdin.buffer, sys.stdout.buffer)
        with redirect_stdout(sys.stderr):
            return finish(args)
    return finish(args)


def finish(args):
    try:
        result = execute(args)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        code = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        result = {"status": "RELAY_STOPPED", "reason": code, "writes_authorized": False,
                  "provider_requests": 0, "refund_attempts": 0}
        show(result, args)
        return 3
    show(result, args)
    return 2 if result["review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
