"""Read a host-pinned retry queue. Run with the published ZIP and five host files, without RunProof."""
import argparse
import asyncio
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory

ARCHIVE = "runproof-retry-review-1.0.1.zip"
PACKAGE = "55b40ef5f97d8478c5543c045276d0c6aa4fc6baabbaf8fdab5d823ce59d671c"
NAMES = ("reference.json", "left.json", "right.json", "audit.json")
INDEX = "positions.json"
SCHEMA = "runproof-review-positions/v1"


def require(condition):
    if not condition:
        raise ValueError("CHECK_REVIEW_INPUTS")


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode()


def pin(raw):
    return sha256(raw).hexdigest()


def file_bytes(path, expected, limit=65536):
    require(not path.anchor.startswith(("//", "\\\\")))
    for part in (path, *path.parents):
        mode = part.lstat()
        require(not stat.S_ISLNK(mode.st_mode) and not getattr(mode, "st_file_attributes", 0) & 1024)
        require(stat.S_ISREG(mode.st_mode) if part == path else stat.S_ISDIR(mode.st_mode))
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(0 < len(raw) <= limit and pin(raw) == expected)
    return raw


def binding(folder, expected):
    raw = file_bytes(folder / INDEX, expected)
    info = json.loads(raw)
    require(type(info) is dict and set(info) == {"schema", "files", "size"} and encode(info) == raw)
    require(info["schema"] == SCHEMA and type(info["size"]) is int and 1 <= info["size"] <= 128)
    require(type(info["files"]) is dict and set(info["files"]) == set(NAMES))
    require({p.name for p in folder.iterdir()} == {INDEX, *NAMES})
    pairs = [(folder / name, info["files"][name]) for name in NAMES]
    for pair in pairs:
        file_bytes(*pair)
    return info["size"], pairs


def inspect_queue(review, size, anchor):
    """Walk every page and detail locally. The assistant receives no host filenames or case identifiers."""
    seen, items, transcript = set(), [], []

    def query(selection, status):
        data = review(selection)
        require(data["status"] == status and data["audit_sha256"] == anchor and data["mode"] == "host")
        require(data["writes_authorized"] is False and type(data["total"]) is int and data["total"] == size)
        transcript.append((selection, data))
        return data

    selection, page, total = "queue", 0, None
    while selection is not None:
        page += 1
        require(page <= 16)
        current = query(selection, "REVIEW_QUEUE")
        if total is None:
            total = current["differences"]
        require(type(total) is int and 0 <= total <= size and current["differences"] == total)
        require(current["page"] == page and len(current["items"]) == min(8, total - len(items)))
        for entry in current["items"]:
            i = entry["position"]
            require(type(i) is int and 1 <= i <= size and i not in seen)
            seen.add(i)
            detail = query(entry["inspect"], "REVIEW_DETAIL")
            require(detail["position"] == i and detail["priority"] == entry["priority"])
            items.append({key: detail[key] for key in
                          ("position", "priority", "retry_replies", "unsupported_replies")})
        selection = current["next"]
        require((selection is None) == (len(items) == total))
    return {"size": size, "pages": page, "calls": len(transcript), "items": items,
            "transcript_sha256": pin(encode(transcript))}, transcript


async def probe(module, pairs, transcript):
    """Use the package's actual stdio server and compare every returned field."""
    require(version("mcp") == "1.30.0")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    launch = "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('runproof_retry_review',run_name='__main__')"
    args = ["-I", "-B", "-X", "utf8", "-c", launch, str(module)]
    for option, (path, trust) in zip(("--reference", "--reply", "--reply", "--audit"), pairs, strict=True):
        args.extend((option, str(path), trust))
    config = StdioServerParameters(command=sys.executable, args=args, cwd=str(module.parents[2]))
    async with stdio_client(config) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        page = await session.list_tools()
        tool, = page.tools
        require(page.nextCursor is None and tool.name == "review_retry_advice" and tool.annotations.readOnlyHint)
        require(tool.annotations.destructiveHint is False and tool.annotations.openWorldHint is False)
        require(set(tool.inputSchema["properties"]) == {"selection"} and not tool.inputSchema["additionalProperties"])
        for selection, expected in transcript:
            response = await session.call_tool(tool.name, {"selection": selection})
            item, = response.content
            require(not response.isError and item.type == "text" and len(item.text) <= 65536)
            require(encode(json.loads(item.text)) == encode(expected) == encode(response.structuredContent))


def verify(folder, check, archive, mcp):
    size, pairs = binding(folder, check)
    package = file_bytes(archive, PACKAGE, 2 << 20)
    with TemporaryDirectory(prefix="runproof-positions-") as temp:
        # Import only from the byte-checked private copy. No installation, writable tool or remote server.
        path = Path(temp) / "review.zip"
        path.write_bytes(package)
        module = path / ARCHIVE[:-4] / "runproof-retry-review"
        sys.path.insert(0, str(module))
        try:
            from runproof_retry_review.review_core.retry_review import bind_review
            local = bind_review(pairs[0], pairs[1:3], pairs[3])
            summary, transcript = inspect_queue(local, size, pairs[-1][1])
            if mcp:
                asyncio.run(asyncio.wait_for(probe(module, pairs, transcript), timeout=120))
        finally:
            sys.path.pop(0)
    require(binding(folder, check) == (size, pairs) and file_bytes(archive, PACKAGE, 2 << 20) == package)
    return {"status": "POSITIONS_CHECKED", "positions_sha256": check, "package_sha256": PACKAGE,
            "transport": "mcp-stdio" if mcp else "offline", "writes_authorized": False, **summary}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("folder", type=Path)
    p.add_argument("sha256")
    p.add_argument("archive", type=Path)
    p.add_argument("--mcp", action="store_true", help="also use the bundled server via local stdio (mcp 1.30.0)")
    args = p.parse_args()
    try:
        require(re.fullmatch("[0-9a-f]{64}", args.sha256))
        report = verify(args.folder.absolute(), args.sha256, args.archive.absolute(), args.mcp)
    except (ValueError, KeyError, TypeError, OSError, ImportError, RecursionError, TimeoutError, ExceptionGroup):
        print('{"status":"REJECTED","reason":"CHECK_INPUTS_OR_ENVIRONMENT","writes_authorized":false}')
        return 3
    print(encode(report).decode())
    return 2 if report["items"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
