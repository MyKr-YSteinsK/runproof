"""Compare whole-workflow decisions locally or score two independent client replies."""
import argparse
import json
from pathlib import Path
import sys

from demo.incident import _input
from demo.inquiry_practice import _fresh, _read, error_code
from integrations.openjiuwen.inquiry import workflow, workflow_comparison as comparison
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import digest, need


def source(args):
    if args.example:
        return comparison.example(args.example)
    doc = _input(*args.file)
    need(doc["schema"] in (workflow.INPUT, workflow.CSV, workflow.REPORT), "WORKFLOW_REQUIRED")
    return workflow.command(doc)["input"]


def execute(args):
    if args.op == "check":
        result = comparison.verify(_read(*args.report))
        need(args.input_sha256 == result["input_sha256"], "WRONG_WORKFLOW")
        need(args.candidate == result["right"]["version"], "WRONG_CANDIDATE")
    else:
        data = source(args)
        if args.op == "export":
            packets = comparison.start(data)
            directory = _fresh(args.out)
            return 0, {"input_sha256": digest(data),
                       "files": {name: write_new(directory / name, doc) for name, doc in packets.items()}}
        if args.op == "score":
            replies = {name: _read(*getattr(args, name)) for name in ("session", "left", "right")}
            result = comparison.compare(data, *comparison.EXTERNAL, external=replies)
        else:
            pair = reversed(comparison.POLICIES) if args.reverse else comparison.POLICIES
            result = comparison.compare(data, *pair)
    summary = {k: result[k] for k in ("input_sha256", "left", "right", "expected", "summary", "first_difference")}
    trials = result.get("losses", [])
    required = getattr(args, "require_losses", False)
    need(not required or trials, "NO_RECEIPT_TRIALS")
    if args.op != "check":
        write_new(_fresh(args.out) / "report.json", result)
    failed = [r["id"] for r in trials if not r["right_passed"]]
    ok = result["right"]["passed"] and (not required or not failed)
    return (0 if ok else 2), summary | {"sha256": digest(result), "receipt_trials": len(trials),
                                      "candidate_failed_trials": failed, "require_losses": required}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="op", required=True)
    pair = dict(nargs=2, metavar=("FILE", "SHA256"), action=Once)
    for name in ("run", "export", "score", "check"):
        cmd = subs.add_parser(name, allow_abbrev=False)
        if name in ("run", "check"):
            cmd.add_argument("--require-losses", action="store_true",
                             help="also require at least one receipt-loss trial and a correct candidate on all trials")
        if name == "check":
            cmd.add_argument("--report", required=True, **pair)
            cmd.add_argument("--input-sha256", required=True, action=Once)
            cmd.add_argument("--candidate", required=True, choices=(*comparison.POLICIES, "external-b"), action=Once)
            continue
        select = cmd.add_mutually_exclusive_group(required=True)
        select.add_argument("--example", choices=("agree", "conflict"), action=Once)
        select.add_argument("--file", **pair)
        cmd.add_argument("--out", action=Once, type=Path, required=True)
        if name == "run":
            cmd.add_argument("--reverse", action="store_true")
        if name == "score":
            for item in ("session", "left", "right"):
                cmd.add_argument("--" + item, required=True, **pair)
    args = parser.parse_args(argv)
    try:
        code, result = execute(args)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RuntimeError, RecursionError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3
    print(json.dumps(result | {"writes_authorized": False, "new_provider_requests": 0}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
