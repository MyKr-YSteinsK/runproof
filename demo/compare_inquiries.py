"""Review archived comparisons offline, print the protocol or run one explicitly authorized pair."""
import argparse
import json
from pathlib import Path
import sys

from integrations.openjiuwen.inquiry import comparison, session, ticket
from integrations.openjiuwen.inquiry.sources import digest, need


def pair_for(spec, batch):
    need(type(batch) is int and 1 <= batch <= len(spec["trials"]) // 2, "PAIR_NUMBER")
    return [(r["case"], r["seed"]) for r in spec["trials"][batch * 2 - 2:batch * 2]]


def run(args):
    spec = comparison.protocol(args.paired)
    if args.command == "protocol":
        return {"sha256": digest(spec), "spec": spec}
    if args.command == "run":
        need(args.live and args.protocol_pin == digest(spec) and args.max_requests == 8, "EXPLICIT_LIMITS")
        return session.invoke(args.sdk_python, args.out, pair_for(spec, args.pair),
                              live=True, pin=args.budget_pin, limit=args.max_requests,
                              indexed=args.paired and args.pair > len(spec["trials"]) // 4)
    archive, scores = comparison.archived(args.paired)
    if args.command == "check":
        return scores
    need(1 <= args.trial <= len(spec["trials"]), "TRIAL_NUMBER")
    index = args.trial - 1
    src, report = comparison.reconstruct(spec["trials"][index], archive["cases"][index], set())
    packet = ticket.issue(src, report)
    dest = session.make_dir(args.out)
    session.write_new(dest / "ticket.json", packet)
    session.write_new(dest / "source.json", src)
    return ticket.summary(packet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", action="store_true", help="use the separate matched trial of the row index")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("protocol")
    commands.add_parser("check")
    export = commands.add_parser("export")
    export.add_argument("--trial", type=int, required=True)
    export.add_argument("--out", type=Path, required=True)
    live = commands.add_parser("run")
    live.add_argument("--sdk-python", type=Path, required=True)
    live.add_argument("--out", type=Path, required=True)
    live.add_argument("--pair", type=int, required=True)
    live.add_argument("--protocol-pin", required=True)
    live.add_argument("--live", action="store_true", required=True)
    live.add_argument("--budget-pin", required=True)
    live.add_argument("--max-requests", required=True, type=int)
    args = parser.parse_args()
    try:
        result = run(args)
    except Exception as error:
        print(json.dumps({"status": "ERROR", "reason": type(error).__name__}), file=sys.stderr)
        return 3
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
