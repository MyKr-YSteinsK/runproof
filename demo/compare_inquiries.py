"""Compare or practice paired investigations offline, or run one explicitly authorized live pair."""
import argparse
import json
from pathlib import Path
import sys

from demo import inquiry_practice
from integrations.openjiuwen.inquiry import comparison, session, ticket
from integrations.openjiuwen.inquiry.session import Once
from integrations.openjiuwen.inquiry.sources import digest, need


def pair_for(spec, batch):
    need(type(batch) is int and 1 <= batch <= len(spec["trials"]) // 2, "PAIR_NUMBER")
    return [(r["case"], r["seed"]) for r in spec["trials"][batch * 2 - 2:batch * 2]]


def run(args):
    if args.command in inquiry_practice.COMMANDS:
        return inquiry_practice.dispatch(args)
    spec = comparison.protocol(args.paired)
    if args.command == "protocol":
        return {"sha256": digest(spec), "spec": spec}
    if args.command == "run":
        need(args.live and args.protocol_pin == digest(spec) and args.max_requests == 8, "EXPLICIT_LIMITS")
        return session.invoke(args.sdk_python, args.out, pair_for(spec, args.pair),
                              live=True, pin=args.budget_pin, limit=args.max_requests,
                              indexed=args.paired and args.pair > len(spec["trials"]) // 4)
    archive, scores = comparison.archived(args.paired, mistakes=args.command == "check" and args.mistakes)
    if args.command == "check":
        return scores
    need(1 <= args.trial <= len(spec["trials"]), "TRIAL_NUMBER")
    index = args.trial - 1
    src, report = comparison.reconstruct(spec["trials"][index], archive["cases"][index], set())
    packet = ticket.issue(src, report)
    if args.expect_ticket_sha256 is not None:
        need(digest(packet) == args.expect_ticket_sha256, "WRONG_TRIAL_TICKET")
    dest = session.make_dir(args.out)
    session.write_new(dest / "ticket.json", packet)
    session.write_new(dest / "source.json", src)
    return ticket.summary(packet)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", action="store_true", help="use the separate matched trial of the row index")
    commands = parser.add_subparsers(dest="command", required=True)
    inquiry_practice.add_commands(commands)
    commands.add_parser("protocol")
    check = commands.add_parser("check")
    check.add_argument("--mistakes", action="store_true",
                       help="locate wrong recorded model proposals and decisions by study, trial and ticket digest")
    export = commands.add_parser("export")
    export.add_argument("--trial", type=int, required=True, action=Once)
    export.add_argument("--out", type=Path, required=True, action=Once)
    export.add_argument("--expect-ticket-sha256", action=Once, help="match the selected ticket before writing files")
    live = commands.add_parser("run")
    live.add_argument("--sdk-python", type=Path, required=True)
    live.add_argument("--out", type=Path, required=True)
    live.add_argument("--pair", type=int, required=True)
    live.add_argument("--protocol-pin", required=True)
    live.add_argument("--live", action="store_true", required=True)
    live.add_argument("--budget-pin", required=True)
    live.add_argument("--max-requests", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except Exception as error:
        reason = "WRONG_TRIAL_TICKET" if isinstance(error, ValueError) and str(error) == "WRONG_TRIAL_TICKET" else type(error).__name__
        if args.command in inquiry_practice.COMMANDS:
            reason = inquiry_practice.error_code(error)
        print(json.dumps({"status": "ERROR", "reason": reason}), file=sys.stderr)
        return 3
    if args.command == "practice" and not args.json:
        print(inquiry_practice.describe(result, args.en))
    else:
        print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
