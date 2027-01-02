"""Compare bounded read orders offline. Exit 0 means the report was built or verified, never permission to write."""
import argparse
import json
from pathlib import Path
import sys

from demo.inquiry_practice import _fresh, _read, error_code
from demo.workflow_compare import source
from integrations.openjiuwen.inquiry import workflow_probe
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import digest, need


def _trace(trace):
    return {"calls": trace["calls"], "order": [step["id"] for step in trace["reads"]],
            "stop": trace["stop"], "pair": trace["pair"]}


def execute(args):
    limit = 2 if args.limit is None else args.limit
    need(1 <= limit <= 32, "PROBE_LIMIT")
    if args.op == "check":
        saved = _read(*args.report)
        need(saved.get("schema") == workflow_probe.REPORT, "REPORT_REQUIRED")
        result = workflow_probe.command(saved)
        need(result["input_sha256"] == args.input_sha256, "WRONG_WORKFLOW")
        need(result["limit"] == limit, "WRONG_LIMIT")
        pin = digest(result)
        need(pin == args.report[1], "REPORT_MISMATCH")
    else:
        task = args.example or source(args)
        result = workflow_probe.command({"workflow_probe": task, "limit": limit})
        pin = write_new(_fresh(args.out) / "report.json", result)

    summary = {k: result[k] for k in ("input_sha256", "limit", "setup_calls", "host",
                                      "writes_authorized", "new_provider_requests")}
    model = result["model"]
    summary["model"] = None if model is None else {
        "name": model["name"], "calls": model["calls"], "trace": _trace(model["trace"])}
    return summary | {"sha256": pin, "fixed": _trace(result["fixed"]), "linked": _trace(result["linked"])}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: error: {message}\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    subs = parser.add_subparsers(dest="op", required=True)
    pair = dict(nargs=2, metavar=("FILE", "SHA256"), action=Once)
    run = subs.add_parser("run", allow_abbrev=False, help="compare two policies on one task")
    select = run.add_mutually_exclusive_group(required=True)
    select.add_argument("--example", choices=workflow_probe.EXAMPLES, action=Once)
    select.add_argument("--file", **pair, help="workflow, mapped CSV or workflow report and original file digest")
    run.add_argument("--limit", type=int, action=Once, help="current reads per policy, 1-32 (default 2)")
    run.add_argument("--out", required=True, action=Once, type=Path, help="fresh directory under .local")
    check = subs.add_parser("check", allow_abbrev=False, help="rebuild a report without new model requests")
    check.add_argument("--report", required=True, **pair)
    check.add_argument("--input-sha256", required=True, action=Once, help="trusted canonical task digest")
    check.add_argument("--limit", required=True, type=int, action=Once, help="expected read limit, 1-32")
    args = parser.parse_args(argv)
    try:
        result = execute(args)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RuntimeError, RecursionError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
