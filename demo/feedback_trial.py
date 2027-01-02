"""Replay a fixed pair of investigations per change. No model client or business connection."""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from demo.inquiry_practice import _fresh, _read, error_code
from integrations.openjiuwen.inquiry import bridge, changes, feedback_trial as trial
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict

DECK = "94b6db27894b0bd00bef42da1de754753e29e6c6d38adae71b833e4953c77c0e"
RECORDING = "ed008c1c586d574d546c060da7f1d1781cbe7150e1502502d48758a625feadbb"


def _load(name, pin):
    try:
        raw = Path(__file__).with_name(name).read_bytes()
    except OSError:
        raise ValueError("TRIAL_UNAVAILABLE") from None
    need(sha256(raw).hexdigest() == pin, "TRIAL_CHANGED")
    return strict(raw)


def command(body, channel=None):
    need(body == {"trial": "feedback"}, "TRIAL_REQUIRED")
    data = _load("feedback_cases.json", DECK)
    recording = _load("feedback_recording.json", RECORDING)
    result = trial.compare(data, recording, channel)
    need(len(canonical(result)) <= changes.LIMIT, "REPORT_SIZE")
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, action=Once, help="fresh output under .local")
    mode.add_argument("--verify", nargs=2, action=Once, metavar=("REPORT", "SHA256"))
    cli.add_argument("--sdk-python", type=Path, action=Once, help="re-dispatch recorded actions in a trusted SDK with --out")
    args = cli.parse_args(argv)
    try:
        context = nullcontext()
        if args.sdk_python is not None:
            from demo.refund_case_source import check_sdk
            need(args.out is not None, "SDK_REQUIRES_OUTPUT")
            check_sdk(args.sdk_python)
            folder = _fresh(args.out)
            context = bridge.worker(args.sdk_python, folder / "framework")
        with context as channel:
            result = command({"trial": "feedback"}, channel)
        if args.verify:
            need(canonical(_read(*args.verify)) == canonical(result), "REPORT_MISMATCH")
        else:
            if args.sdk_python is None:
                folder = _fresh(args.out)
            write_new(folder / "runproof-feedback-trial.json", result)
        print(json.dumps(dict(summary=result["summary"], paired=result["paired"], sha256=digest(result), verified=bool(args.verify),
                              sdk_replayed=args.sdk_python is not None, new_provider_requests=0, writes_authorized=False)))
        return 0
    except (ValueError, KeyError, TypeError, OSError, OverflowError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
