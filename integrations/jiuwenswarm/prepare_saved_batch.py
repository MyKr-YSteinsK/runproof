"""Bind pinned registrations or a received batch directory to one read-only MCP tool."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from integrations.openjiuwen.review_batch import ROOT, read_selections
from integrations.openjiuwen.batch_handoff import verify

from runtime.runproof_runtime.effectwitness.product_local_contracts import strict

from .saved_files import (DEFAULT_SCOPE, SHA256, owner_environment, prepare_entry, read_saved_file, registration_bytes,
                          require_received_directory, require_saved_owner, require_scope, workswarm_connector)


def prepare(entries, *, scope, save_entry=False):
    require_scope(scope)
    selected = [(str(Path(file).absolute()), digest.lower()) for file, digest in entries]
    read_selections(selected)
    arguments = [value for path, pin in selected for value in ("--batch-entry", path, pin)]
    return prepare_entry(ROOT, scope, "runproof-saved-batch", arguments, {}, save_entry=save_entry)


def prepare_received_batch(directory, index_sha256, *, scope, save_entry=False, desktop=False):
    require_scope(scope)
    directory = require_received_directory(ROOT, directory)
    # Registration creates this parent even when entry.json is not requested.
    parent = ROOT / ".local" / scope / "jiuwenswarm"
    if parent.is_relative_to(directory) or directory.is_relative_to(parent):
        raise ValueError("CONNECTOR_OUTPUT_OVERLAPS_INPUT")
    pin = index_sha256.lower()
    checked = verify(directory, pin)
    arguments = ["--handoff-directory", str(directory), "--index-sha256", pin]
    entry = prepare_entry(ROOT, scope, "runproof-saved-batch", arguments, {}, save_entry=save_entry, desktop=desktop)
    return entry, checked


def prepare_handoff(directory, index_sha256, *, scope, save_entry=False):
    entry, _ = prepare_received_batch(directory, index_sha256, scope=scope, save_entry=save_entry)
    return entry


def read_connector(path, digest, index_pin):
    """Treat the previous desktop configuration strictly as data, even with a matching pin."""
    if not SHA256.fullmatch(digest.lower()):
        raise ValueError("CONNECTOR_DIGEST_INVALID")
    path = Path(path).absolute()
    try:
        parent = require_received_directory(ROOT, path.parent, allow_local_root=True)
        raw = read_saved_file(parent / path.name, 65536)
    except (OSError, ValueError) as error:
        raise ValueError("CONNECTOR_FILE_UNAVAILABLE") from error
    if len(raw) > 65536:
        raise ValueError("CONNECTOR_FILE_TOO_LARGE")
    if sha256(raw).hexdigest() != digest.lower():
        raise ValueError("CONNECTOR_DIGEST_MISMATCH")
    try:
        value = strict(raw)
        server = value["mcpServers"]["runproof-saved-batch"]
        args, env = server["args"], server["env"]
        directory, pin, owner = args[4], args[6], args[8]
        project, command = env["PYTHONPATH"], server["command"]
        if not all(isinstance(s, str) and s and "\x00" not in s for s in (directory, pin, owner, project, command)):
            raise ValueError
        template = {"name": "runproof-saved-batch", "command": command, "cwd": owner,
                    "args": ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--handoff-directory",
                             directory, "--index-sha256", pin], "env": owner_environment(project, owner)}
        if value != workswarm_connector(template):
            raise ValueError
    except (ValueError, TypeError, IndexError, KeyError, RecursionError) as error:
        raise ValueError("INVALID_WORKSWARM_CONNECTOR") from error
    if pin != index_pin:
        raise ValueError("CONNECTOR_BATCH_MISMATCH")
    return server


def inspect_connector(directory, index_pin, connector):
    pin = index_pin.lower()
    server = read_connector(*connector, pin)
    directory = require_received_directory(ROOT, directory)
    checked = verify(directory, pin)
    changes = []
    if server["command"] != sys.executable:
        changes.append("INTERPRETER_CHANGED")
    if server["args"][4] != str(directory):
        changes.append("RECEIVED_DIRECTORY_CHANGED")
    if server["env"]["PYTHONPATH"] != str(ROOT):
        changes.append("PROJECT_DIRECTORY_CHANGED")
    else:
        owner = Path(server["args"][8])
        try:
            # Reject foreign or indirect locations before resolving an isolated owner.
            if not owner.is_absolute() or ".." in owner.parts or not owner.is_relative_to(ROOT / ".local"):
                raise ValueError
            require_received_directory(ROOT, owner)
            require_saved_owner(ROOT, owner)
        except (OSError, RuntimeError, ValueError):
            changes.append("OWNER_UNAVAILABLE")
    return server, checked, changes


def desktop_probe_entry(directory, index_pin, connector):
    server, checked, changes = inspect_connector(directory, index_pin, connector)
    if changes:
        raise ValueError("CONNECTOR_STALE")
    # Rebuild the exact launch from trusted local inputs. Never run the command from a JSON document.
    owner = Path(server["args"][8])
    directory = require_received_directory(ROOT, directory)
    arguments = ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--handoff-directory", str(directory),
                 "--index-sha256", index_pin.lower(), "--owner-directory", str(owner)]
    launch = {"command": sys.executable, "args": arguments, "env": owner_environment(ROOT, owner)}
    if server != launch:
        raise ValueError("INVALID_WORKSWARM_CONNECTOR")
    return launch | {"cwd": str(ROOT)}, checked


def connector_file(entry):
    data = registration_bytes(workswarm_connector(entry))
    return {"connector": str(Path(entry["cwd"]) / "workswarm.json"), "sha256": sha256(data).hexdigest()}


def review_registration(args):
    saved = args.check_connector or args.rebind_connector
    _, checked, changes = inspect_connector(args.handoff_directory, args.index_sha256, saved)
    report = {"status": "CONNECTOR_STALE" if changes else "CONNECTOR_CURRENT", "changes": changes,
              "handoff": checked["handoff"], "checked": checked["checked"], "manual_review": checked["manual_review"],
              "connection_tested": False, "connector": saved[0], "sha256": saved[1].lower()}
    if changes and args.rebind_connector:
        # Only the handoff pin carries over. Never reuse a previous command or environment.
        entry, _ = prepare_received_batch(args.handoff_directory, args.index_sha256, scope=args.scope,
                                          save_entry=True, desktop=True)
        report.update(connector_file(entry), status="CONNECTOR_REBUILT", previous_sha256=saved[1].lower())
    print(json.dumps(report))
    if report["status"] == "CONNECTOR_STALE":
        return 3
    return 2 if checked["manual_review"] else 0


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
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check-connector", nargs=2, metavar=("FILE", "SHA256"),
                        help="compare the saved desktop JSON with this location and interpreter, without launching it")
    action.add_argument("--rebind-connector", nargs=2, metavar=("FILE", "SHA256"),
                        help="save a new local desktop import for the same verified batch if its registration is stale")
    args = parser.parse_args(argv)
    if (args.handoff_directory is None) != (args.index_sha256 is None):
        parser.error("--handoff-directory and --index-sha256 must be supplied together")
    workswarm = args.format == "workswarm-json"
    if workswarm and args.handoff_directory is None:
        parser.error("workswarm-json requires --handoff-directory and --index-sha256")
    review = args.check_connector or args.rebind_connector
    if review and (args.handoff_directory is None or args.save_entry or workswarm):
        parser.error("connector review requires a received directory without output options")
    try:
        if review:
            return review_registration(args)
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
        if args.save_entry:
            print(json.dumps(connector_file(entry)), file=sys.stderr)
        entry = workswarm_connector(entry)
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
