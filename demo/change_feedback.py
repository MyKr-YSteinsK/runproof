"""Review versioned proposals locally, exchange bounded prompts, or verify a saved correction."""
import argparse
import json
from pathlib import Path
import sys

from demo.inquiry_lab import change_file
from demo.inquiry_practice import _fresh, _read, error_code
from integrations.openjiuwen.inquiry import change_feedback as feedback
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import digest, need


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = dict(nargs=2, action=Once, metavar=("FILE", "SHA256"))
    cli.add_argument("--input", required=True, **pair)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="begin a file exchange with an external client")
    mode.add_argument("--resume", **pair)
    mode.add_argument("--verify", **pair)
    cli.add_argument("--reply", **pair)
    cli.add_argument("--out", type=Path, action=Once)
    args = cli.parse_args(argv)
    try:
        need(bool(args.reply) == bool(args.resume), "RESUME_WITH_REPLY")
        need(bool(args.verify) != bool(args.out), "OUTPUT_MODE")
        data = change_file(*args.input)
        if args.resume:
            files = feedback.exchange(data, _read(*args.resume), _read(*args.reply))
        elif args.start:
            files = feedback.exchange(data)
        else:
            body = {"feedback": data}
            if args.verify:
                body["trace"] = _read(*args.verify)
            files = {"feedback.json": feedback.command(body)}
        status = {"input_sha256": digest(data), "writes_authorized": False}
        if args.out:
            folder = _fresh(args.out)
            status["files"] = {name: write_new(folder / name, doc) for name, doc in files.items()}
        trace = files.get("feedback.json")
        if trace is None:
            status.update(share_only="prompts.json", pending=len(files["prompts.json"]["prompts"]))
        else:
            status.update(engine=trace["engine"], summary=trace["summary"], verified=bool(args.verify),
                          feedback_sha256=digest(trace))
        print(json.dumps(status))
        return 2 if trace and trace["summary"]["unresolved"] else 0
    except (OSError, TypeError, ValueError, KeyError, OverflowError, RecursionError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
