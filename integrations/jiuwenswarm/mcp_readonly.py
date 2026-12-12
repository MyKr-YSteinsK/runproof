"""Read-only MCP stdio tools for RunProof evidence."""
from __future__ import annotations
import argparse
import os
import re
import json
import sys
from pathlib import Path
import anyio
from mcp.server.fastmcp import FastMCP
from mcp.server.stdio import stdio_server
from mcp.types import ToolAnnotations
from runtime.runproof_runtime.effectwitness.product_local_contracts import REQUEST

from .saved_files import OWNER_ENV_KEYS, SHA256, require_saved_owner

ROOT = Path(__file__).resolve().parents[2]


def _require_owner(saved_request, owner_directory=None):
    cwd = owner_directory if owner_directory is not None else Path.cwd()
    if saved_request:
        owner = require_saved_owner(ROOT, cwd)
    else:
        owner = cwd.resolve()
        if (not re.fullmatch(r"[0-9a-f]{32}", owner.name)
                or owner.parent != (ROOT / ".local/rpf-95-jiuwenswarm").resolve()):
            raise RuntimeError("TASK_OWNER_CWD_REQUIRED")
    for key in OWNER_ENV_KEYS:
        value = os.environ.get(key)
        if not value or not Path(value).is_absolute() or not Path(value).resolve().is_relative_to(owner):
            raise RuntimeError("TASK_OWNER_ENV_REQUIRED:" + key)
    return owner


class ReadOnlyMCP(FastMCP):
    def __init__(self, tools, request_pattern):
        super().__init__("runproof-readonly")
        self.allowed_arguments = {}
        self.request_pattern = request_pattern
        annotations = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
        for function, arguments in tools:
            self.add_tool(function, annotations=annotations)
            self.allowed_arguments[function.__name__] = arguments

    async def run_stdio_async(self):
        async with stdio_server(stdin=BoundedInput()) as (read, write):
            await self._mcp_server.run(read, write, self._mcp_server.create_initialization_options())

    async def call_tool(self, name, arguments):
        expected = self.allowed_arguments.get(name)
        if expected is None or not isinstance(arguments, dict) or set(arguments) != expected:
            raise ValueError("UNSUPPORTED_OPERATION_OR_ARGUMENTS")
        if "source_id" in arguments and (type(arguments["source_id"]) is not str or len(arguments["source_id"]) > 64):
            raise ValueError("INVALID_SOURCE")
        if "request_id" in arguments:
            request_id = arguments["request_id"]
            if type(request_id) is not str or not self.request_pattern.fullmatch(request_id):
                raise ValueError("INVALID_REQUEST")
        return await super().call_tool(name, arguments)

def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result

class BoundedInput:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raw = await anyio.to_thread.run_sync(sys.stdin.buffer.readline, 16385)
        if not raw:
            raise StopAsyncIteration
        if len(raw) > 16384 or not raw.endswith(b"\n"):
            raise StopAsyncIteration
        try:
            line = raw.decode("utf-8", errors="strict")
            json.loads(line, object_pairs_hook=_unique, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("INVALID_CONSTANT")))
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise StopAsyncIteration
        return line

async def get_capabilities() -> dict:
    from .recorded_sources import capabilities

    return capabilities()


async def inspect_recorded_experiment(source_id: str) -> dict:
    from .recorded_sources import inspect

    return inspect(source_id)


async def verify_witness(source_id: str) -> dict:
    from .recorded_sources import witness

    return witness(source_id)


def main():
    from integrations.openjiuwen.investigate_series import Once

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--request-id", help="Enable inspection of this saved request")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--investigation-sha256", help="Trusted SHA-256 of investigation.json")
    modes.add_argument("--config-handoff-sha256", help="Trusted SHA-256 of the ConfigCenter handoff.txt")
    modes.add_argument("--batch-entry", nargs=2, action="append", metavar=("FILE", "SHA256"),
                       help="Enable batch inspection of a pinned local registration. Repeat to select more.")
    modes.add_argument("--handoff-directory", type=Path, help="Enable batch inspection of a received directory.")
    modes.add_argument("--kit", nargs=2, action=Once, metavar=("FILE", "SHA256"))
    parser.add_argument("--investigate-key", action=Once, metavar="TOOL:REQUEST_ID")
    parser.add_argument("--index-sha256", help="Trusted SHA-256 of the received directory's index.json")
    parser.add_argument("--owner-directory", type=Path, action=Once, help="isolated registration directory")
    parser.add_argument("--witness-sha256", help="Trusted SHA-256 of the optional witness.json")
    parser.add_argument("--config-additional-snapshot-sha256", help="Trusted SHA-256 of additional-snapshot.json")
    args = parser.parse_args()
    if (args.kit is None) != (args.investigate_key is None):
        parser.error("--kit and --investigate-key must be supplied together")
    if args.kit:
        if (args.request_id is not None or args.index_sha256 is not None or args.witness_sha256 is not None
                or args.config_additional_snapshot_sha256 is not None):
            parser.error("kit mode only accepts a fixed request key and optional owner directory")
        if (not Path(args.kit[0]).is_absolute() or not SHA256.fullmatch(args.kit[1])
                or args.owner_directory is not None and not args.owner_directory.is_absolute()):
            parser.error("kit mode requires absolute paths and a lowercase SHA-256")
        from .prepare_series import checked_request, public_reason

        owner = _require_owner(True, args.owner_directory)
        os.chdir(owner)

        async def inspect_handoff_request() -> dict:
            """Recheck the operator-selected request from saved handoffs. No writes or replay are authorized."""
            try:
                return checked_request(args.kit, args.investigate_key)
            except (ValueError, OSError, RuntimeError) as error:
                return {"status": "REJECTED", "reason": public_reason(error)}

        ReadOnlyMCP([(inspect_handoff_request, set())], REQUEST).run(transport="stdio")
        return
    if (args.handoff_directory is None) != (args.index_sha256 is None):
        parser.error("--handoff-directory and --index-sha256 must be supplied together")
    if args.handoff_directory is not None and (not args.handoff_directory.is_absolute()
                                              or not SHA256.fullmatch(args.index_sha256)):
        parser.error("received batch mode requires an absolute directory and lowercase index SHA-256")
    if args.owner_directory is not None and (args.handoff_directory is None or not args.owner_directory.is_absolute()):
        parser.error("--owner-directory requires received batch mode and an absolute directory")
    saved = any(value is not None for name, value in vars(args).items()
                if name not in {"batch_entry", "handoff_directory", "index_sha256", "owner_directory"})
    if args.batch_entry or args.handoff_directory is not None:
        if saved:
            parser.error("batch mode is exclusive with saved request options")
        from integrations.openjiuwen.batch_handoff import verify
        from integrations.openjiuwen.review_batch import inspect_selections, read_selections, summarize

        owner = _require_owner(True, args.owner_directory)
        if args.owner_directory is not None:
            os.chdir(owner)

        async def inspect_saved_batch() -> dict:
            """Recheck the operator-selected batch evidence and list the cases that need manual review."""
            try:
                if args.handoff_directory is not None:
                    return verify(args.handoff_directory, args.index_sha256)
                return summarize(inspect_selections(read_selections(args.batch_entry)))
            except ValueError as error:
                return {"status": "REJECTED", "reason": str(error)}
            except (OSError, RuntimeError):
                return {"status": "REJECTED", "reason": "SAVED_BATCH_UNAVAILABLE"}

        ReadOnlyMCP([(inspect_saved_batch, set())], REQUEST).run(transport="stdio")
        return
    config_mode = args.config_handoff_sha256 is not None
    if config_mode:
        from integrations.jiuwenswarm import config_save

        request_pattern = config_save.REQUEST_NUMBER
        if args.witness_sha256 is not None:
            parser.error("--witness-sha256 requires --investigation-sha256")
    else:
        if args.config_additional_snapshot_sha256 is not None:
            parser.error("--config-additional-snapshot-sha256 requires --config-handoff-sha256")
        request_pattern = REQUEST
    if saved:
        if not args.request_id or not request_pattern.fullmatch(args.request_id):
            parser.error("saved request mode requires a valid --request-id")
        for flag, digest in (("--investigation-sha256", args.investigation_sha256),
                             ("--config-handoff-sha256", args.config_handoff_sha256),
                             ("--config-additional-snapshot-sha256", args.config_additional_snapshot_sha256),
                             ("--witness-sha256", args.witness_sha256)):
            if digest is not None and not SHA256.fullmatch(digest):
                parser.error(f"{flag} requires a lowercase SHA-256")
        if not config_mode and args.investigation_sha256 is None:
            parser.error("saved request mode requires --investigation-sha256")
    owner = _require_owner(saved)
    if config_mode:
        async def inspect_config_save(request_id: str) -> dict:
            """Recheck the selected ConfigCenter save handoff and any registered extra snapshot."""
            return config_save.inspect(owner, args.request_id, request_id, args.config_handoff_sha256,
                                       additional_snapshot_sha256=args.config_additional_snapshot_sha256)

        tools = [(inspect_config_save, {"request_id"})]
    elif saved:
        from integrations.jiuwenswarm import saved_request

        async def inspect_saved_request(request_id: str) -> dict:
            """Verify saved evidence for the request selected in the server configuration."""
            return saved_request.inspect(owner, args.request_id, request_id,
                                         investigation_sha256=args.investigation_sha256,
                                         witness_sha256=args.witness_sha256)

        tools = [(inspect_saved_request, {"request_id"})]
    else:
        tools = [(get_capabilities, set()), (inspect_recorded_experiment, {"source_id"}),
                 (verify_witness, {"source_id"})]
    ReadOnlyMCP(tools, request_pattern).run(transport="stdio")


if __name__ == "__main__":
    main()
