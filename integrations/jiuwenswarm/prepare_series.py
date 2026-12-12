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

from integrations.openjiuwen.investigate_series import Once, describe, read_brief
from integrations.openjiuwen.review_batch import ROOT
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

from .prepare_saved_batch import connector_file
from .probe_saved_batch import probe
from .saved_files import DEFAULT_SCOPE, SHA256, prepare_entry, registration_bytes, require_scope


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


def prepare(kit, key, *, scope, save=False):
    require_scope(scope)
    path = os.path.abspath(kit[0])
    pin = kit[1].lower()
    checked = checked_request((path, pin), key)
    args = ["--kit", path, pin, "--investigate-key", key]
    entry = prepare_entry(ROOT, scope, SERVER, args, {}, save_entry=save, desktop=save)
    return entry, checked


def connect(entry, checked):
    expected = canonical(checked)
    value = asyncio.run(asyncio.wait_for(probe(entry, tool_name=TOOL), timeout=30))
    if canonical(value) != expected:
        raise ValueError("SERIES_MCP_RESULT_MISMATCH")


def operate(args):
    if args.register:
        entry, checked = prepare(args.kit, args.investigate_key, scope=args.scope, save=True)
        return checked | {"registration": {"entry": str(Path(entry["cwd"]) / "entry.json"),
                                            "entry_sha256": sha256(registration_bytes(entry)).hexdigest(),
                                            **connector_file(entry)}, "verified_connections": 0}
    sdk = version("mcp")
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--register", action="store_true", help="create entry.json and workswarm.json in a new directory")
    mode.add_argument("--probe", action="store_true", help="test a new connection and compare its reply to direct review")
    args = parser.parse_args(argv)
    args.scope = args.scope if args.scope is not None else DEFAULT_SCOPE
    try:
        result = operate(args)
    except (ImportError, OSError, ValueError, RuntimeError) as error:
        reason = ("SERIES_MCP_SDK_UNAVAILABLE" if isinstance(error, ImportError) else
                  "SERIES_MCP_TIMEOUT" if isinstance(error, TimeoutError) else public_reason(error))
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if args.summary:
        for line in describe(result, args.summary):
            print(line, file=sys.stderr)
    return 2 if result["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
