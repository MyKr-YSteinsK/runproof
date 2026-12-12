"""Register or test one operator-selected multi-handoff request for a local MCP client."""

import argparse
import asyncio
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import sys

from integrations.openjiuwen.batch_report import new_report_target
from integrations.openjiuwen.investigate_series import Once, describe, read_brief, save_brief
from integrations.openjiuwen.review_batch import ROOT
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .prepare_saved_batch import connector_file
from .probe_saved_batch import probe
from .saved_files import (DEFAULT_SCOPE, SHA256, local_registration, prepare_entry, read_connector_bytes,
                          read_saved_file, registration_bytes, require_received_directory, require_saved_owner,
                          require_scope, workswarm_connector)


TOOL = "inspect_handoff_request"
SERVER = "runproof-handoff-request"


def checked_request(kit, key):
    path, pin = kit
    path = Path(path)
    if not path.is_absolute() or not SHA256.fullmatch(pin) or path.resolve(strict=True) != path:
        raise ValueError("SERIES_SOURCE_INVALID")
    return read_brief((path, pin), key)


def public_reason(error):
    if isinstance(error, ValueError) and re.fullmatch(r"[A-Z][A-Z0-9_]{1,95}", str(error)):
        return str(error)
    return "SERIES_MCP_UNAVAILABLE"


def _arguments(path, pin, key):
    return ["--kit", path, pin, "--investigate-key", key]


def prepare(kit, key, *, scope, save=False):
    require_scope(scope)
    path = os.path.abspath(kit[0])
    pin = kit[1].lower()
    checked = checked_request((path, pin), key)
    args = _arguments(path, pin, key)
    entry = prepare_entry(ROOT, scope, SERVER, args, {}, save_entry=save, desktop=save)
    return entry, checked


def connect(entry, checked):
    expected = canonical(checked)
    value = asyncio.run(asyncio.wait_for(probe(entry, tool_name=TOOL), timeout=30))
    if canonical(value) != expected:
        raise ValueError("SERIES_MCP_RESULT_MISMATCH")


def checked_connector(kit, key, connector):
    """Read a pinned desktop file as data, then match a fresh local registration byte for byte."""
    raw = read_connector_bytes(ROOT, *connector)
    try:
        server = strict(raw)["mcpServers"][SERVER]
        owner = Path(server["args"][-1])
        if not owner.is_absolute() or ".." in owner.parts or not owner.is_relative_to(ROOT / ".local"):
            raise ValueError
        require_received_directory(ROOT, owner)
        require_saved_owner(ROOT, owner)
        stored = read_saved_file(owner / "entry.json", 65536)
    except (KeyError, IndexError, ValueError, TypeError, RuntimeError, RecursionError, OSError) as error:
        raise ValueError("SERIES_CONNECTOR_UNAVAILABLE") from error
    path, pin = os.path.abspath(kit[0]), kit[1].lower()
    entry = local_registration(ROOT, owner, SERVER, _arguments(path, pin, key))
    configured = workswarm_connector(entry)
    if raw != registration_bytes(configured) or stored != registration_bytes(entry):
        raise ValueError("SERIES_CONNECTOR_MISMATCH")
    # Simulate a host which ignores cwd. The explicit owner argument belongs to the trusted local entry.
    return configured["mcpServers"][SERVER] | {"cwd": str(ROOT)}, checked_request((path, pin), key)


def operate(args, progress):
    if args.register:
        entry, checked = prepare(args.kit, args.investigate_key, scope=args.scope, save=True)
        return checked | {"registration": {"entry": str(Path(entry["cwd"]) / "entry.json"),
                                            "entry_sha256": sha256(registration_bytes(entry)).hexdigest(),
                                            **connector_file(entry)}, "verified_connections": 0}
    sdk = version("mcp")
    if args.connector:
        baseline = None
        for _ in range(2 if args.reconnect else 1):
            entry, checked = checked_connector(args.kit, args.investigate_key, args.connector)
            current = canonical(checked)
            if baseline is not None and current != baseline:
                raise ValueError("SERIES_RECONNECT_MISMATCH")
            connect(entry, checked)
            progress["verified_connections"] += 1
            baseline = current
        return checked | progress | {"mcp_version": sdk, "tool": TOOL, "connector_sha256": args.connector[1].lower()}
    entry, checked = prepare(args.kit, args.investigate_key, scope=args.scope)
    try:
        connect(entry, checked)
    finally:
        Path(entry["cwd"]).rmdir()
    return checked | {"mcp_version": sdk, "tool": TOOL, "verified_connections": 1}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kit", nargs=2, action=Once, required=True, metavar=("FILE", "SHA256"))
    parser.add_argument("--investigate-key", action=Once, required=True, metavar="TOOL:REQUEST_ID")
    parser.add_argument("--scope", action=Once, help="directory name under .local for the registration")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"), action=Once)
    parser.add_argument("--save-brief", type=Path, action=Once, help="save the verified probe result under .local")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--register", action="store_true", help="create entry.json and workswarm.json in a new directory")
    mode.add_argument("--probe", action="store_true", help="test a new connection and compare its reply to direct review")
    parser.add_argument("--connector", nargs=2, action=Once, metavar=("FILE", "SHA256"),
                        help="verify this exact saved desktop connector during --probe")
    parser.add_argument("--reconnect", action="store_true", help="close and recheck the same saved connector")
    args = parser.parse_args(argv)
    if args.save_brief and not args.probe:
        parser.error("--save-brief requires --probe")
    if args.connector and (not args.probe or args.scope is not None):
        parser.error("--connector requires --probe without a new registration scope")
    if args.reconnect and not args.connector:
        parser.error("--reconnect requires --connector")
    progress = {"verified_connections": 0} if args.connector else {}
    args.scope = args.scope if args.scope is not None else DEFAULT_SCOPE
    try:
        if args.save_brief:
            new_report_target(ROOT, args.save_brief)
        result = operate(args, progress)
        if args.save_brief:
            result = save_brief(ROOT, args.save_brief, result)
    except (ImportError, OSError, ValueError, RuntimeError) as error:
        reason = ("SERIES_MCP_SDK_UNAVAILABLE" if isinstance(error, ImportError) else
                  "SERIES_MCP_TIMEOUT" if isinstance(error, TimeoutError) else public_reason(error))
        print(json.dumps({"status": "REJECTED", "reason": reason, **progress}))
        return 3
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if args.summary:
        for line in describe(result, args.summary):
            print(line, file=sys.stderr)
    return 2 if result["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
