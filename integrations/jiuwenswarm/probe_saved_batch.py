"""Check the local MCP interpreter and tool using a pinned received batch."""

import argparse
import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .prepare_saved_batch import desktop_probe_entry, explain, prepare_received_batch
from .saved_files import DEFAULT_SCOPE


def only_tool(page):
    if page.nextCursor is not None or len(page.tools) != 1:
        return None
    return page.tools[0]


async def probe(entry, *, tool_name="inspect_saved_batch"):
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
                if (tool.name == tool_name and tool.inputSchema.get("type") == "object"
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


def verify_connection(args):
    if args.connector:
        entry, expected = desktop_probe_entry(args.directory, args.index_sha256, args.connector)
    else:
        entry, expected = prepare_received_batch(args.directory, args.index_sha256, scope=args.scope)
    try:
        reference = canonical(expected)
        checked = asyncio.run(asyncio.wait_for(probe(entry), timeout=30))
        if canonical(checked) != reference:
            raise ValueError("BATCH_MCP_RESULT_MISMATCH")
        return checked
    finally:
        if not args.connector:
            Path(entry["cwd"]).rmdir()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--index-sha256", type=str.lower, required=True)
    parser.add_argument("--scope", default=DEFAULT_SCOPE)
    parser.add_argument("--connector", nargs=2, metavar=("FILE", "SHA256"),
                        help="test the exact saved WorkSwarm import and its isolated working directory")
    parser.add_argument("--reconnect", action="store_true",
                        help="close the verified connection, then repeat discovery and verification from disk")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"), help="explain the verification result on stderr")
    args = parser.parse_args(argv)
    if args.reconnect and not args.connector:
        parser.error("--reconnect requires --connector FILE SHA256")
    progress = {"verified_connections": 0} if args.reconnect else {}

    def rejected(reason):
        report = {"status": "REJECTED", "reason": reason, **progress}
        print(json.dumps(report))
        explain(report, args.summary)
        return 3

    try:
        sdk_version = version("mcp")
        checked = verify_connection(args)
        if args.reconnect:
            progress["verified_connections"] = 1
            first = canonical(checked)
            checked = verify_connection(args)
            if canonical(checked) != first:
                raise ValueError("BATCH_MCP_RECONNECT_MISMATCH")
            progress["verified_connections"] = 2
    except (PackageNotFoundError, ImportError):
        return rejected("BATCH_MCP_SDK_UNAVAILABLE")
    except TimeoutError:
        return rejected("BATCH_MCP_PROBE_TIMEOUT")
    except (ValueError, OSError, RuntimeError) as error:
        return rejected(str(error) if isinstance(error, ValueError) else "BATCH_MCP_PROBE_UNAVAILABLE")
    binding = {"connector_sha256": args.connector[1].lower(), **progress} if args.connector else {}
    print(json.dumps({**binding, "status": checked["status"], "checked": checked["checked"], "manual_review": checked["manual_review"],
                      "handoff": checked["handoff"], "mcp_version": sdk_version, "tool": "inspect_saved_batch",
                      "provider_requests": checked["provider_requests"]}, sort_keys=True))
    explain(checked | progress, args.summary)
    return 2 if checked["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
