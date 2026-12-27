"""Generate, investigate, revise and verify a local, portable timeout ticket. No paid API."""
import argparse
from pathlib import Path
import json
import re
import sys

from integrations.openjiuwen.inquiry import config_history, imports, ticket
from integrations.openjiuwen.inquiry.policy import ADAPTIVE, RULE, rule
from integrations.openjiuwen.inquiry.retry_probe import measure
from integrations.openjiuwen.inquiry.samples import CASES, sample
from integrations.openjiuwen.inquiry.session import Once, make_dir, write_new
from integrations.openjiuwen.inquiry.sources import digest, need, pinned, validate


def pair(parser, name, required=False):
    parser.add_argument("--" + name, nargs=2, metavar=("FILE", "SHA256"), required=required, action=Once)


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    fixture = commands.add_parser("sample", help="create synthetic evidence in a new directory")
    fixture.add_argument("case", choices=CASES)
    fixture.add_argument("--seed", type=int, default=13)
    pair(commands.add_parser("check", help="recompute all revisions"), "ticket", True)
    run = commands.add_parser("run", help="inspect source using the offline rules or replay a pinned report")
    pair(run, "source", True)
    opt = run.add_mutually_exclusive_group()
    opt.add_argument("--rule", choices=(RULE, ADAPTIVE))
    pair(opt, "report")
    restore = commands.add_parser("restore", help="supply the exact original registered in an earlier ticket")
    pair(restore, "ticket", True)
    restore.add_argument("--original", type=Path, required=True, action=Once)
    refund = commands.add_parser("refund", help="project one turn from a sealed interactive session")
    refund.add_argument("--session", nargs=2, required=True, action=Once, metavar=("FOLDER", "MANIFEST_SHA256"))
    refund.add_argument("--turn", type=int, required=True, action=Once)
    save = commands.add_parser("config", help="project a pinned ConfigCenter save")
    pair(save, "intent", True)
    pair(save, "snapshot")
    save.add_argument("--prior-snapshot", action="append", default=[], metavar="FILE", type=Path,
                      help="supply one earlier snapshot registered by --previous or --compare, repeat in any order")
    retry = commands.add_parser("retry-probe", help="test the controller with an isolated counting double")
    pair(retry, "source", True)
    for sub in (run, save):
        pair(sub, "previous")
    for sub in (fixture, run, restore, retry):
        sub.add_argument("--out", type=Path, required=True, action=Once)
    for sub in (save, refund):
        group = sub.add_mutually_exclusive_group(required=True)
        group.add_argument("--out", type=Path, action=Once)
        pair(group, "compare")
    return parser.parse_args(argv)


def execute(args):
    if args.cmd == "sample":
        src = sample(args.case, args.seed)
        folder = make_dir(args.out)
        result = {"source_sha256": write_new(folder / "source.json", src), "request": src["request"]}
        if src["original"] is not None:
            result["file_sha256"] = write_new(folder / "original.json", src["original"])
        return result, 0
    if args.cmd == "retry-probe":
        probe = measure(pinned(*args.source))
        write_new(make_dir(args.out) / "probe.json", probe)
        return probe, 0
    previous = ticket.load(*args.previous) if getattr(args, "previous", None) else None
    compare = getattr(args, "compare", None)
    originals = None
    if args.cmd == "check":
        packet = ticket.load(*args.ticket)
    elif args.cmd == "restore":
        old = ticket.load(*args.ticket)
        original_pin = old["entries"][-1]["source"]["original_sha256"]
        need(original_pin is not None, "NO_REGISTERED_ORIGINAL")
        packet = ticket.supplement(old, pinned(args.original, original_pin))
    elif args.cmd == "run":
        source = validate(pinned(*args.source))
        report = pinned(*args.report) if args.report else rule(source, args.rule or ADAPTIVE)
        packet = ticket.issue(source, report, previous)
    else:
        if args.cmd == "refund":
            source, origin = imports.refund(*args.session, args.turn)
        else:
            need(len(args.prior_snapshot) < ticket.MAX_EDITS, "UNEXPECTED_SNAPSHOT")
            need(not args.prior_snapshot or previous or compare, "UNEXPECTED_SNAPSHOT")
            originals = config_history.Originals.read(args.intent, args.snapshot, args.prior_snapshot)
            source, origin = originals.project()
        if compare:
            need(previous is None, "UNEXPECTED_PREVIOUS")
            packet = ticket.load(*compare)
            last = packet["entries"][-1]
            need(last["origin"] == origin and digest(source) == digest(last["source"]), "ORIGINALS_DIFFER")
        else:
            packet = ticket.issue(source, previous=previous, origin=origin, originals=originals)
    info = ticket.summary(packet, originals=originals)
    if compare:
        if info["scope"] == "SUPPLIED_SOURCES_ONLY":
            info["scope"] = "LATEST_ORIGINALS_RECHECKED"
    elif args.cmd != "check":
        out = make_dir(args.out)
        write_new(out / "source.json", packet["entries"][-1]["source"])
        write_new(out / "ticket.json", packet)
        write_new(out / "receipt.json", info)
    return info, 2 if info["assessment"]["review"] else 0


def main(argv=None):
    try:
        data, code = execute(arguments(argv))
    except config_history.Conflict as conflict:
        data, code = conflict.result(), 2
    except (ValueError, OSError, OverflowError, TypeError, KeyError, RecursionError, IndexError, AttributeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z_0-9]{2,64}", str(exc)) else "UNREADABLE"
        print(json.dumps({"integrity": "REJECTED", "reason": reason, "writes_authorized": False}), file=sys.stderr)
        return 3
    print(json.dumps(data, ensure_ascii=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
