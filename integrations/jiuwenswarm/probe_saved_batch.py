"""Check the local MCP interpreter and tool using a pinned received batch."""

import argparse
import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .prepare_saved_batch import desktop_probe_entry, prepare_received_batch
from .saved_files import DEFAULT_SCOPE


def only_tool(page):
    if page.nextCursor is not None or len(page.tools) != 1:
        return None
    return page.tools[0]


async def probe(entry):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.shared.exceptions import McpError

    config = StdioServerParameters(command=entry["command"], args=entry["args"], cwd=entry["cwd"], env=entry["env"])
    reply = None
    try:
        async with stdio_client(config) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tool = only_tool(await session.list_tools())
            if tool is not None:
                hints = tool.annotations
                if (tool.name == "inspect_saved_batch" and tool.inputSchema.get("type") == "object"
                        and not tool.inputSchema.get("properties") and not tool.inputSchema.get("required")
                        and hints and hints.readOnlyHint is True and hints.destructiveHint is False
                        and hints.openWorldHint is False):
                    reply = await session.call_tool(tool.name, {})
    except (McpError, ExceptionGroup) as error:
        raise ValueError("BATCH_MCP_STDIO_UNAVAILABLE") from error
    if reply is None:
        raise ValueError("BATCH_MCP_UNEXPECTED_TOOL")
    return checked_reply(reply)


def checked_reply(reply):
    if reply.isError:
        raise ValueError("BATCH_MCP_UNEXPECTED_REPLY")
    result = reply.structuredContent
    if reply.content:
        if (len(reply.content) != 1 or reply.content[0].type != "text"
                or len(reply.content[0].text) > 256 * 1024):
            raise ValueError("BATCH_MCP_UNEXPECTED_REPLY")
        try:
            displayed = strict(reply.content[0].text.encode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise ValueError("BATCH_MCP_UNEXPECTED_REPLY") from error
        if result is not None and canonical(result) != canonical(displayed):
            raise ValueError("BATCH_MCP_RESULT_MISMATCH")
        result = displayed
    if not isinstance(result, dict):
        raise ValueError("BATCH_MCP_UNEXPECTED_REPLY")
    if result.get("status") == "REJECTED":
        reason = result.get("reason")
        if not isinstance(reason, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,95}", reason):
            raise ValueError("BATCH_MCP_UNEXPECTED_REPLY")
        raise ValueError(reason)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--index-sha256", type=str.lower, required=True)
    parser.add_argument("--scope", default=DEFAULT_SCOPE)
    parser.add_argument("--connector", nargs=2, metavar=("FILE", "SHA256"),
                        help="test the exact saved WorkSwarm import and its isolated working directory")
    args = parser.parse_args(argv)
    try:
        sdk_version = version("mcp")
        if args.connector:
            entry, expected = desktop_probe_entry(args.directory, args.index_sha256, args.connector)
        else:
            entry, expected = prepare_received_batch(args.directory, args.index_sha256, scope=args.scope)
        try:
            checked = asyncio.run(asyncio.wait_for(probe(entry), timeout=30))
            if canonical(checked) != canonical(expected):
                raise ValueError("BATCH_MCP_RESULT_MISMATCH")
        finally:
            if not args.connector:
                Path(entry["cwd"]).rmdir()
    except (PackageNotFoundError, ImportError):
        print(json.dumps({"status": "REJECTED", "reason": "BATCH_MCP_SDK_UNAVAILABLE"}))
        return 3
    except TimeoutError:
        print(json.dumps({"status": "REJECTED", "reason": "BATCH_MCP_PROBE_TIMEOUT"}))
        return 3
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "BATCH_MCP_PROBE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    binding = {"connector_sha256": args.connector[1].lower()} if args.connector else {}
    print(json.dumps({**binding, "status": checked["status"], "checked": checked["checked"], "manual_review": checked["manual_review"],
                      "handoff": checked["handoff"], "mcp_version": sdk_version, "tool": "inspect_saved_batch",
                      "provider_requests": checked["provider_requests"]}, sort_keys=True))
    return 2 if checked["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
