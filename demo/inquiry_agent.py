"""Run an isolated openJiuwen investigation. Network access is explicitly opt-in."""
import argparse
import json
from pathlib import Path
import re
import sys

from community.openjiuwen.review_refunds import Once
from integrations.openjiuwen.inquiry import budget, session
from integrations.openjiuwen.inquiry.sources import read_bytes, strict
from integrations.openjiuwen.inquiry.samples import CASES


def scenario(spec):
    try:
        name, seed = spec.split("/")
        if name in CASES and re.fullmatch(r"\d{1,8}", seed):
            return name, int(seed)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use CASE/SEED with a numeric seed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    setup = modes.add_parser("init-budget", help="create local accounting once, no API call")
    setup.add_argument("policy", type=Path)
    renew = modes.add_parser("renew-budget", help="link a separately authorized policy after expiry, no API call",
                             allow_abbrev=False)
    renew.add_argument("policy", type=Path)
    renew.add_argument("--previous-pin", required=True, action=Once)
    renew.add_argument("--previous-ledger-sha256", required=True, action=Once)
    run = modes.add_parser("run", help="offline scripted SDK, or live DeepSeek with explicit limits", allow_abbrev=False)
    run.add_argument("--sdk-python", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--sample", action="append", type=scenario, required=True,
                     help="CASE/SEED from " + ", ".join(CASES))
    run.add_argument("--live", action="store_true")
    run.add_argument("--indexed", action="store_true", help="add a deterministic index of observed rows")
    run.add_argument("--budget-pin", action=Once)
    run.add_argument("--max-requests", type=int, action=Once)
    args = parser.parse_args()
    try:
        if args.mode == "init-budget":
            result = {"budget_pin": budget.initialize(strict(read_bytes(args.policy)))}
        elif args.mode == "renew-budget":
            result = {"budget_pin": budget.renew(strict(read_bytes(args.policy)), args.previous_pin,
                                                  args.previous_ledger_sha256)}
        else:
            result = session.invoke(args.sdk_python, args.out, args.sample, live=args.live,
                                    pin=args.budget_pin, limit=args.max_requests, indexed=args.indexed)
    except Exception as exc:
        code = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z_]{3,60}", str(exc)) else type(exc).__name__
        print(json.dumps({"status": "ERROR", "stop": code, "writes_authorized": False}), file=sys.stderr)
        return 3
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
