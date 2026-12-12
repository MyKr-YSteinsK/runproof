"""Bind pinned registrations or a received batch directory to one read-only MCP tool."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from integrations.openjiuwen.review_batch import ROOT, read_selections
from integrations.openjiuwen.batch_handoff import verify

from .saved_files import (DEFAULT_SCOPE, prepare_entry, registration_bytes, require_received_directory,
                          require_scope, workswarm_connector)


def prepare(entries, *, scope, save_entry=False):
    require_scope(scope)
    selected = [(str(Path(file).absolute()), digest.lower()) for file, digest in entries]
    read_selections(selected)
    arguments = [value for path, pin in selected for value in ("--batch-entry", path, pin)]
    return prepare_entry(ROOT, scope, "runproof-saved-batch", arguments, {}, save_entry=save_entry)


def prepare_received_batch(directory, index_sha256, *, scope, save_entry=False, desktop=False):
    require_scope(scope)
    directory = require_received_directory(ROOT, directory)
    pin = index_sha256.lower()
    checked = verify(directory, pin)
    arguments = ["--handoff-directory", str(directory), "--index-sha256", pin]
    entry = prepare_entry(ROOT, scope, "runproof-saved-batch", arguments, {}, save_entry=save_entry, desktop=desktop)
    return entry, checked


def prepare_handoff(directory, index_sha256, *, scope, save_entry=False):
    entry, _ = prepare_received_batch(directory, index_sha256, scope=scope, save_entry=save_entry)
    return entry


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--entry", nargs=2, action="append", metavar=("FILE", "SHA256"),
                      help="prepared entry and its independently retained SHA-256")
    mode.add_argument("--handoff-directory", type=Path, help="received batch directory under .local")
    parser.add_argument("--index-sha256", help="independently retained SHA-256 for the received directory")
    parser.add_argument("--format", choices=("entry", "workswarm-json"), default="entry",
                        help="use workswarm-json for the desktop connector's JSON import")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="directory name under .local for the new entry")
    parser.add_argument("--save-entry", action="store_true",
                        help="write entry.json and, for desktop import, workswarm.json in the new directory")
    args = parser.parse_args(argv)
    if (args.handoff_directory is None) != (args.index_sha256 is None):
        parser.error("--handoff-directory and --index-sha256 must be supplied together")
    workswarm = args.format == "workswarm-json"
    if workswarm and args.handoff_directory is None:
        parser.error("workswarm-json requires --handoff-directory and --index-sha256")
    try:
        if args.handoff_directory is not None:
            entry, _ = prepare_received_batch(args.handoff_directory, args.index_sha256, scope=args.scope,
                                              save_entry=args.save_entry, desktop=workswarm)
        else:
            entry = prepare(args.entry, scope=args.scope, save_entry=args.save_entry)
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "MCP_PREPARATION_FAILED"
        print(json.dumps({"status": "REJECTED", "reason": reason}), file=sys.stderr)
        return 3
    if workswarm:
        owner = Path(entry["cwd"])
        entry = workswarm_connector(entry)
        if args.save_entry:
            print(json.dumps({"connector": str(owner / "workswarm.json"),
                              "sha256": sha256(registration_bytes(entry)).hexdigest()}), file=sys.stderr)
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
