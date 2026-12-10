"""Bind a group of pinned, local evidence registrations to one read-only MCP tool."""

import argparse
import json
from pathlib import Path
import sys

from integrations.openjiuwen.review_batch import ROOT, read_selections

from .saved_files import DEFAULT_SCOPE, prepare_entry, require_scope


def prepare(entries, *, scope, save_entry=False):
    require_scope(scope)
    selected = [(str(Path(file).absolute()), digest.lower()) for file, digest in entries]
    read_selections(selected)
    arguments = [value for path, pin in selected for value in ("--batch-entry", path, pin)]
    return prepare_entry(ROOT, scope, "runproof-saved-batch", arguments, {}, save_entry=save_entry)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", nargs=2, action="append", required=True, metavar=("FILE", "SHA256"),
                        help="prepared entry and its independently retained SHA-256")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="directory name under .local for the new entry")
    parser.add_argument("--save-entry", action="store_true", help="also write entry.json in the new directory")
    args = parser.parse_args(argv)
    try:
        entry = prepare(args.entry, scope=args.scope, save_entry=args.save_entry)
    except (ValueError, OSError) as error:
        reason = "MCP_PREPARATION_FAILED" if isinstance(error, OSError) else str(error)
        print(json.dumps({"status": "REJECTED", "reason": reason}), file=sys.stderr)
        return 3
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
