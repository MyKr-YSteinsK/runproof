"""Request missing originals, prepare a local reply or restore an independently pinned session handoff."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .batch_report import read_report, save_report
from .review_sessions import ROOT, compare_folder, comparison_summary, inspect_folder
from .session_folder import index_files, new_directory, save_file

SCHEMA = "runproof.session-resend/v1"


def request_bytes(folder, pins):
    if not pins or not pins <= folder.expected:
        raise ValueError("INVALID_RESEND_SELECTION")
    return canonical({"schema": SCHEMA, "before": folder.reports[1], "review": folder.reports[3],
                      "scope": folder.scope[1], "missing": folder.items(pins)}) + b"\n"


def requested(folder, request):
    # Never follow a filename or action from a request. Rebuild every field from the pinned lists.
    raw = read_report(Path(request[0]), request[1].lower(), maximum=16 * 1024)
    try:
        pins = {item["sha256"] for item in strict(raw)["missing"]}
        if raw != request_bytes(folder, pins):
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("RESEND_REQUEST_MISMATCH") from exc
    return pins


def separate(path, *inputs):
    if any(path.resolve().is_relative_to(Path(source).resolve()) for source in inputs):
        raise ValueError("RESEND_OUTPUT_OVERLAP")


def request(directory, line, output):
    folder = inspect_folder(directory, line)
    if not folder.missing:
        raise ValueError("NO_MISSING_ORIGINALS")
    output = Path(output)
    separate(output, directory, product_local_session.ROOT)
    data = request_bytes(folder, folder.missing)
    save_report(ROOT, output, data)
    return {"status": "REQUEST_ONLY", "request_sha256": sha256(data).hexdigest(),
            "missing": folder.items(folder.missing)}


def copy_originals(folder, files, target, cleanup):
    target.mkdir(mode=0o700)
    cleanup.callback(target.rmdir)
    for item in folder.items(files.keys()):
        pin = item["sha256"]
        data = read_report(files[pin], pin)
        save_file(target / f"{item['role']}-{pin}.json", data, cleanup)


def pack(directory, line, request_file, output):
    target = new_directory(ROOT, output)
    separate(target, directory)
    folder = inspect_folder(directory, line)
    wanted = requested(folder, request_file)
    # An incomplete or fabricated donor must not supply even a single selected file.
    compare_folder(directory, line)
    with ExitStack() as cleanup:
        copy_originals(folder, {pin: folder.files[pin] for pin in wanted}, target, cleanup)
        if index_files(target).keys() != wanted:
            raise ValueError("RESEND_OUTPUT_MISMATCH")
        cleanup.pop_all()
    return {"status": "RESEND_PREPARED", "request_sha256": request_file[1].lower(),
            "prepared": folder.items(wanted)}


def received_folder(directory, line, request_file):
    folder = inspect_folder(directory, line)
    if requested(folder, request_file) != folder.missing:
        raise ValueError("RESEND_REQUEST_STALE")
    return folder


def restore(directory, line, request_file, replies, output, *, details=None):
    target = new_directory(ROOT, output)
    separate(target, directory, replies)
    folder = received_folder(directory, line, request_file)
    return restore_files(folder, line, index_files(replies), target, details=details)


def restore_files(folder, line, returned, target, *, details=None):
    if returned.keys() != folder.missing:
        raise ValueError("RESEND_FILES_MISMATCH")

    # Copy only pinned members. Leave the entire received folder, including extras, untouched.
    selected = {pin: path for pin, path in folder.files.items() if pin in folder.expected}
    with ExitStack() as cleanup:
        copy_originals(folder, selected | returned, target, cleanup)
        reports = folder.reports
        for name, path, pin in (("before", *reports[:2]), ("review", *reports[2:]), ("scope", *folder.scope)):
            save_file(target / f"{name}.json", read_report(path, pin), cleanup)
        result = compare_folder(target, line, details=details)
        cleanup.pop_all()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("request", "pack", "restore"):
        command = commands.add_parser(action, allow_abbrev=False)
        command.add_argument("directory", type=Path)
        command.add_argument("pins", help="Quoted independent before=… review=… scope=… line")
        command.add_argument("--output", type=Path, required=True, help="New JSON (request) or directory under .local")
        if action != "request":
            command.add_argument("--request", nargs=2, metavar=("FILE", "SHA256"), required=True)
        if action == "restore":
            command.add_argument("--replies", type=Path, required=True)
            command.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.action == "request":
            result = request(args.directory, args.pins, args.output)
        elif args.action == "pack":
            result = pack(args.directory, args.pins, args.request, args.output)
        else:
            details = {}
            result = restore(args.directory, args.pins, args.request, args.replies, args.output, details=details)
            print(comparison_summary(result, args.summary == "zh-CN", details=details)
                  if args.summary else json.dumps(result))
            return 2 if result["status"] == "MANUAL_REVIEW_REQUIRED" else 0
    except (OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,90}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
