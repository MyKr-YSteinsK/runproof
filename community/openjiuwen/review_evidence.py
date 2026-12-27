"""Check actual files against an independently pinned register. Never send a request."""
import argparse
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

if not __package__:
    # -I omits the script directory. Load only helpers beside this trusted command.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import evidence as desk
    import evidence_view
else:
    from . import evidence as desk, evidence_view

encode, digest, need = desk.encode, desk.digest, desk.need
MIB = 1024 * 1024
PORTABLE = "PINNED_PLUGIN_CLI"


def plain(path, *, directory=False):
    path = path.absolute()
    if os.name == "nt":
        need(not path.drive.startswith("\\\\") and all(":" not in p for p in path.parts[1:]), "LOCAL_PATH")
    for entry in (path, *path.parents):
        info = entry.lstat()
        need(not stat.S_ISLNK(info.st_mode) and
             not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, "LINK")
        if entry == path and not directory:
            need(stat.S_ISREG(info.st_mode), "FILE")
        else:
            need(stat.S_ISDIR(info.st_mode), "FOLDER")


def read(path, limit=256 * 1024):
    plain(path)
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    need(len(raw) <= limit, "SIZE")
    return raw


def inventory(paths):
    need(len(paths) <= desk.MAX_FILES, "FILE_COUNT")
    pins = []
    remaining = 64 * MIB
    for i, path in enumerate(paths, 1):
        try:
            data = read(path, min(remaining, 16 * MIB))
        except (OSError, ValueError):
            raise ValueError(f"CHECK_FILE_{i}") from None
        pins.append(digest(data))
        remaining -= len(data)
    return pins


def contents(report):
    return {"report.json": encode(report), "index.html": evidence_view.render(report),
            **{name: encode(data) for name, data in report["requests"].items()}}


def check_output(folder, expected):
    plain(folder, directory=True)
    seen = set()
    for entry in folder.iterdir():
        need(entry.name in expected, "EXTRA_FILE")
        need(read(entry, MIB) == expected[entry.name], "CHANGED_FILE")
        seen.add(entry.name)
    need(seen == expected.keys(), "MISSING_FILE")


def verified(folder, expected, register, pins):
    original = read(folder / "report.json")
    need(digest(original) == expected, "WRONG_REPORT")
    report = desk.rebuild(register, pins, desk.ledger.plugins.decode(original))
    need(encode(report) == original, "REPORT_MISMATCH")
    check_output(folder, contents(report))
    return report


def execute(args, agent=None, engine=PORTABLE):
    book = desk.Register.load(read(args.register), args.expect_register_sha256, args.slot)
    inputs = args.file + getattr(args, "reply", [])
    pins = inventory(inputs)
    old = None
    if args.mode != "inspect":
        old = verified(args.folder, args.expect_report_sha256, book, pins[:len(args.file)])
    if args.mode == "verify":
        report, target = old, args.folder
        engine = PORTABLE
    else:
        plain(args.out.parent, directory=True)
        need(not os.path.lexists(args.out), "OUTPUT_EXISTS")
        if old:
            need(not args.out.resolve().is_relative_to(args.folder.resolve()), "INSIDE_PRIOR")
        target = args.out / "handover"

        def dispatch(case):
            args.out.mkdir()
            return agent(args.sdk_python, args.out / "execution", case)

        report = desk.advance(book, pins, old, dispatch=dispatch if agent else None)
    need(digest(read(args.register)) == book.sha256 and inventory(inputs) == pins, "INPUT_CHANGED")
    if old:
        check_output(args.folder, contents(old))
    if args.mode != "verify":
        expected = contents(report)
        if not agent:
            args.out.mkdir()
        target.mkdir()
        # Write the receipt last. An incomplete output is never accepted as a handover.
        for name in sorted(expected, key=lambda n: n == "report.json"):
            with (target / name).open("xb") as stream:
                stream.write(expected[name])
        check_output(target, expected)
    return {"status": "REVIEW_REQUIRED" if report["review"] else "CHECKED",
            "operation": args.mode, "engine": engine, "folder": str(target.absolute()),
            "html": (target / "index.html").absolute().as_uri(), "report_sha256": digest(encode(report)),
            "register_sha256": book.sha256, "previous_sha256": report["previous_sha256"],
            "complete": report["complete"], "missing": len(report["missing"]),
            "omitted": len(report["omitted"]), "outside": sum(x["kind"] != "MATCH" for x in report["items"]),
            "copies": sum(x["copy_of"] is not None for x in report["items"]),
            "requests": list(report["requests"]), "calls": [x["tool"] for x in report["trace"]],
            "provider_requests": 0, "writes_authorized": False, "issuer_verified": False}


class Single(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error("REPEATED_OPTION")
        setattr(namespace, self.dest, value)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        raise ValueError("ARGUMENTS")


def parser(sdk):
    cli = Parser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest="mode", required=True)
    for mode in ("inspect", "add", "verify"):
        p = commands.add_parser(mode, allow_abbrev=False)
        p.add_argument("--register", required=True, type=Path, action=Single, help="trusted references JSON")
        p.add_argument("--expect-register-sha256", required=True, action=Single)
        p.add_argument("--slot", required=True, action="append", help="intended register slot, repeat for each")
        p.add_argument("--file", default=[], type=Path, action="append", help="originals in order, including prior replies")
        if mode != "inspect":
            p.add_argument("--folder", required=True, type=Path, action=Single, help="received handover directory")
            p.add_argument("--expect-report-sha256", required=True, action=Single)
        if mode == "add":
            p.add_argument("--reply", required=True, type=Path, action="append", help="additional files in this reply")
        if mode != "verify":
            p.add_argument("--out", required=True, type=Path, action=Single, help="new directory with an existing parent")
            if sdk:
                p.add_argument("--sdk-python", required=True, type=Path, action=Single, help="verified SDK interpreter")
    return cli


def main(agent=None, engine=PORTABLE):
    try:
        args = parser(agent is not None).parse_args()
        result = execute(args, agent, engine)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else ""
        result = {"status": "INVALID", "writes_authorized": False, "provider_requests": 0,
                  "reason": reason if re.fullmatch(r"[A-Z][A-Z_0-9]{1,55}", reason) else "CHECK_INPUT"}
    print(encode(result).decode("ascii"))
    return {"CHECKED": 0, "REVIEW_REQUIRED": 2, "INVALID": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
