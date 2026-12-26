"""Review two registered exports locally or verify a saved review using only Python."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from . import refund_ledger as ledger
    from .refund_view import render
else:
    # -I deliberately omits the script directory. Load only the adjacent trusted helpers.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refund_ledger as ledger
    from refund_view import render

need = ledger.need
read = ledger.plugins.read
FILES = {"register", *ledger.SLOTS}
PORTABLE = "PINNED_PLUGIN_CLI"


def check_folder(folder):
    need(folder.is_dir() and not folder.is_symlink() and
         not getattr(folder, "is_junction", lambda: False)(), "FOLDER")


def folder_bytes(folder, *, proof=False):
    check_folder(folder)
    names = {k + ".json" for k in FILES}
    if proof:
        names.update(("report.json", "index.html"))
    present = set()
    for entry in folder.iterdir():
        need(entry.name in names, "UNEXPECTED_FILE")
        present.add(entry.name)
    need("register.json" in present, "REGISTER_REQUIRED")
    return {k: read(folder / (k + ".json")) for k in sorted(FILES) if k + ".json" in present}


def verified(folder, expected):
    check_folder(folder)
    original = read(folder / "report.json")
    need(ledger.digest(original) == expected, "WRONG_REPORT")
    report = ledger.plugins.decode(original)
    raw = folder_bytes(folder, proof=True)
    pins = report.get("files")
    need(type(pins) is dict and pins == {k: ledger.digest(v) for k, v in raw.items()}, "SOURCE_BYTES")
    case = ledger.load_case(raw, pins["register"])
    rebuilt = ledger.make_report(raw, case, ledger.replay(case))
    need(ledger.encode(rebuilt) == original, "REPORT_MISMATCH")
    need(render(case, rebuilt) == read(folder / "index.html", 1024 * 1024), "PAGE_MISMATCH")
    return raw, rebuilt


def add_original(raw, path):
    supplied = read(path)
    reg = ledger.plugins.decode(raw["register"])
    matches = [s for s in ledger.SLOTS if s not in raw and ledger.digest(supplied) == reg[s]["sha256"]]
    need(len(matches) == 1, "UNREQUESTED_ORIGINAL")
    return raw | {matches[0]: supplied}


def write_new(path, raw):
    with path.open("xb") as f:
        f.write(raw)


def receipt(folder, report, engine):
    result = report["assessment"]
    return {"status": "REVIEW_REQUIRED" if result["review"] else "CHECKED",
            "engine": engine, "folder": str(folder), "html": str(folder / "index.html"),
            "report_sha256": ledger.digest(ledger.encode(report)), "register_sha256": report["files"]["register"],
            "calls": [step["tool"] for step in report["trace"]], "unresolved": result["unresolved"],
            "history_block": result["history_block"], "missing": result["missing"],
            "provider_requests": 0, "writes_authorized": False}


def evaluate(raw, case, *, invoke=None):
    """Compare an optional SDK trace with local tool execution before publishing anything."""
    trace = invoke(case) if invoke is not None else None
    replay = ledger.replay(case)
    if invoke is not None:
        need(ledger.encode(trace) == ledger.encode(replay), "NATIVE_REPLAY_MISMATCH")
    return ledger.make_report(raw, case, trace if trace is not None else replay)


def write_proof(folder, raw, report):
    case = ledger.load_case(raw, report["files"]["register"])
    page = render(case, report)
    folder.mkdir()
    for name, original in raw.items():
        write_new(folder / (name + ".json"), original)
    write_new(folder / "index.html", page)
    write_new(folder / "report.json", ledger.encode(report))


def publish(raw, pin, out, *, agent=None):
    case = ledger.load_case(raw, pin)
    need(not out.exists() and not out.is_symlink(), "OUTPUT_EXISTS")
    out.mkdir(parents=True, exist_ok=False)
    invoke = None if agent is None else lambda prepared: agent(prepared, out / "framework")
    report = evaluate(raw, case, invoke=invoke)
    folder = out / "proof"
    write_proof(folder, raw, report)
    return report, folder, case


class Once(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"Repeated argument {option_string}")
        setattr(namespace, self.dest, value)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Exit 2 is reserved for a verified investigation that still needs review.
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: {message}\n")


def parser(with_agent):
    cli = Parser(description=__doc__, allow_abbrev=False)
    modes = cli.add_subparsers(dest="mode", required=True)
    example = modes.add_parser("example", allow_abbrev=False, help="run editable synthetic inputs")
    example.add_argument("--scenario", action=Once, choices=("same", "changed", "missing", "conflict"), required=True)
    example.add_argument("--cap-minor", action=Once, type=int, required=True, help="positive order cap in fen")
    inspect = modes.add_parser("inspect", allow_abbrev=False, help="read a new register and its original exports")
    inspect.add_argument("--source", type=Path, action=Once, required=True)
    inspect.add_argument("--expect-register-sha256", action=Once, required=True)
    verify = modes.add_parser("verify", allow_abbrev=False, help="rebuild a review and its HTML offline")
    supplement = modes.add_parser("supplement", allow_abbrev=False, help="add an exact missing file to a new review")
    supplement.add_argument("--original", type=Path, action=Once, required=True)
    for command in (verify, supplement):
        command.add_argument("--folder", type=Path, action=Once, required=True, help="received proof directory")
        command.add_argument("--expect-report-sha256", action=Once, required=True)
    writers = [example, inspect, supplement]
    if with_agent:
        play = modes.add_parser("play", allow_abbrev=False, help="take turns in one offline SDK session")
        play.add_argument("--language", action=Once, choices=("zh-CN", "en-US"))
        writers.append(play)
    for command in writers:
        command.add_argument("--out", type=Path, action=Once, required=True, help="a new output directory")
        if with_agent:
            command.add_argument("--sdk-python", action=Once, type=Path, required=True,
                                 help="absolute path to the verified openJiuwen SDK Python")
    return cli


def execute(args, agent=None, engine=PORTABLE):
    parent = None
    if args.mode in ("inspect", "supplement"):
        source = args.source if args.mode == "inspect" else args.folder
        need(not args.out.resolve().is_relative_to(source.resolve()), "OUTPUT_INSIDE_INPUT")
    if args.mode == "example":
        raw = ledger.example(args.cap_minor, args.scenario)
        pin = ledger.digest(raw["register"])
    elif args.mode == "inspect":
        raw, pin = folder_bytes(args.source), args.expect_register_sha256
    else:
        raw, previous = verified(args.folder, args.expect_report_sha256)
        if args.mode == "verify":
            return receipt(args.folder, previous, PORTABLE), previous, None
        raw = add_original(raw, args.original)
        pin = previous["files"]["register"]
        parent = args.expect_report_sha256

    report, folder, case = publish(raw, pin, args.out, agent=agent)
    result = receipt(folder, report, engine)
    if parent:
        result["prior_report_sha256"] = parent
    if args.mode == "example" and args.scenario == "missing":
        # The prior export is held separately. It did not enter the initial investigation.
        finance = args.out / "finance"
        finance.mkdir()
        write_new(finance / "previous.json", ledger.example(args.cap_minor, "changed")["previous"])
        result["example_original"] = str(finance / "previous.json")
    write_new(args.out / "run.json", ledger.encode(result))
    return result, report, case


def main(native=None, interactive=None):
    args = parser(native is not None).parse_args()
    try:
        if args.mode == "play":
            return interactive(args)
        if native and args.mode != "verify":
            result, _, _ = execute(args, lambda case, folder: native.run(args.sdk_python, folder, case), native.ENGINE)
        else:
            result, _, _ = execute(args)
    except (ValueError, OSError, RecursionError, OverflowError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_]{2,60}", str(exc)) else "CHECK_INPUT_OR_RUN"
        result = {"status": "INVALID", "reason": reason, "writes_authorized": False}
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return {"INVALID": 3, "REVIEW_REQUIRED": 2, "CHECKED": 0}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
