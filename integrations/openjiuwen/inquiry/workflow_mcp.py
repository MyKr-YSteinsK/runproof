"""Read-only, session-scoped MCP tools for one operator-pinned workflow."""
import argparse
import os
from pathlib import Path
import re
import sys
from uuid import uuid4

from demo.incident import _input
from demo.inquiry_practice import error_code
from integrations.jiuwenswarm.saved_files import SHA256
from . import workflow
from .change_feedback import READS
from .session import Once
from .sources import need

STEP = re.compile(r"[0-9a-f]{32}")


def _projection(new_label, *, field_order=iter):
    """Share field visibility and equality scope across the two read-only views."""
    labels = {}

    def alias(*identity):
        if identity not in labels:
            labels[identity] = new_label(len(labels) + 1)
        return labels[identity]

    def project(case, row, *, intent=False):
        system = case["system"]
        target = alias("target", system, row["target"])
        version = row["version"]
        item = {"target": target, "version": alias("version", target, version)}
        if "request" in row:
            item["request"] = alias("request", system, row["request"])
        if not intent and row["target"] == case["target"]:
            item["relative_version"] = ("same" if version == case["version"] else
                                        "later" if version > case["version"] else "earlier")
        if intent or "values" in row:
            source = row["expected"] if intent else row["values"]
            values = {}
            for key in field_order(case["expected"]):
                field = alias("field", target, key)
                value = source.get(key)
                values[field] = None if value is None else alias("value", field, type(value), value)
            item["values"] = values
        return item

    return project


def probe_view(data):
    """Project a validated workflow for one replay, labelling only what is observed."""
    # Consistent field order for the same JSON, even after a canonical round trip.
    project = _projection(lambda n: f"a{n}", field_order=sorted)
    cases = [step["case"] for step in data["steps"]]
    intents = [project(case, case, intent=True) for case in cases]

    def read_current(index):
        need(type(index) is int and 0 <= index < len(cases), "UNKNOWN_STEP")
        case = cases[index]
        row = case["current"]
        return None if row is None else project(case, row)

    return intents, read_current


def bind(path, pin):
    """Validate and load once. No tool accepts a path, a digest or new business data."""
    need(Path(path).is_absolute() and SHA256.fullmatch(pin), "PINNED_WORKFLOW_REQUIRED")
    body = _input(path, pin)
    need(body["schema"] in (workflow.INPUT, workflow.CSV, workflow.REPORT), "WORKFLOW_SCHEMA")
    steps = workflow.command(body)["input"]["steps"]
    ids = {step["case"]["id"]: uuid4().hex for step in steps}
    cases = {ids[step["case"]["id"]]: step["case"] for step in steps}
    # Random session-local labels keep MCP read order private.
    project = _projection(lambda _: uuid4().hex)

    def lookup(request_id):
        need(type(request_id) is str and request_id in cases, "UNKNOWN_STEP")
        return cases[request_id]

    async def workflow_map() -> dict:
        """List opaque step handles and prerequisites in input order. Handles expire on restart."""
        return {"steps": [{"request_id": ids[step["case"]["id"]], "after": [ids[k] for k in step["after"]]}
                          for step in steps]}

    async def workflow_request(request_id: str) -> dict:
        """Get one intended request. Opaque values compare by equality within a field and session only."""
        case = lookup(request_id)
        return {"request_id": request_id, "intent": project(case, case, intent=True)}

    async def workflow_read(request_id: str, source_id: str) -> dict:
        """Read only receipt, history or current. Null means unavailable. Compare opaque values with intent."""
        case = lookup(request_id)
        need(type(source_id) is str and source_id in READS, "UNKNOWN_READ")
        row = case[source_id]
        if row is None:
            result = None
        elif source_id == "history":
            result = {"count": len(row), "row": project(case, row[0]) if len(row) == 1 else None}
        else:
            result = project(case, row)
        return {"request_id": request_id, "source_id": source_id, "observation": result}

    return [(workflow_map, set()), (workflow_request, {"request_id"}), (workflow_read, {"request_id", "source_id"})]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--file", nargs=2, action=Once, required=True, metavar=("FILE", "SHA256"))
    parser.add_argument("--owner-directory", type=Path, action=Once, required=True)
    args = parser.parse_args(argv)
    try:
        from integrations.jiuwenswarm.mcp_readonly import ReadOnlyMCP, _require_owner

        need(args.owner_directory.is_absolute(), "OWNER_REQUIRED")
        owner = _require_owner(True, args.owner_directory)
        tools = bind(*args.file)
        os.chdir(owner)
        ReadOnlyMCP(tools, STEP).run(transport="stdio")
    except (ImportError, ValueError, RuntimeError, OSError, TypeError, KeyError, OverflowError) as error:
        print(error_code(error), file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
