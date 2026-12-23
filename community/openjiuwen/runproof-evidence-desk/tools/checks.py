# SPDX-License-Identifier: Apache-2.0
"""Offline checks for redacted JSON. No paths or executable code in tool arguments."""
import json
import re
import sys

LIMIT = 256 * 1024


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "DUPLICATE_KEY")
    return obj


def token(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value)


def parse(raw):
    require(isinstance(raw, str) and len(raw) <= LIMIT and len(raw.encode()) <= LIMIT, "PAYLOAD")
    return json.loads(raw, object_pairs_hook=unique)


def dispatch(action, inputs):
    try:
        require(type(inputs) is dict and set(inputs) == {"payload"}, "EXPECTED_PAYLOAD")
        require(action in ACTIONS, "UNKNOWN_TOOL")
        result = ACTIONS[action](parse(inputs["payload"]))
        return dict(result, status="CHECKED", writes_authorized=False)
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        reason = str(exc)
        return {"status": "INVALID", "writes_authorized": False,
                "reason": reason if re.fullmatch("[A-Z_]{1,50}", reason) else "INVALID_JSON"}


def cli():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=list(ACTIONS))
    parser.add_argument("sample", type=Path, help="local JSON file")
    args = parser.parse_args()
    try:
        require(args.sample.is_file(), "FILE")
        with args.sample.open("rb") as f:
            raw = f.read(LIMIT + 1).decode("utf-8")
        result = dispatch(args.action, {"payload": raw})
    except (OSError, ValueError):
        result = {"status": "INVALID", "reason": "UNREADABLE_INPUT", "writes_authorized": False}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 3 if result["status"] == "INVALID" else 2 if result["review"] else 0


def pins(values):
    require(type(values) is list and len(values) <= 1024, "INVENTORY")
    require(all(isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x) for x in values), "SHA")
    return set(values)


def inventory(data, *, compare=False):
    fields = {"references", "available"} | ({"received"} if compare else set())
    require(type(data) is dict and set(data) == fields, "FIELDS")
    rows = data["references"]
    require(type(rows) is list and 0 < len(rows) <= 1024, "REFERENCES")
    index = {}
    cases = set()
    for i, row in enumerate(rows, 1):
        require(type(row) is list and len(row) == 4, "REFERENCE")
        case, custodian, before, review = row
        require(token(case) and token(custodian), "LABEL")
        require(case not in cases, "DUPLICATE_SLOT")
        cases.add(case)
        old, new = pins(before), pins(review)
        require(old or new, "EMPTY_REFERENCE")
        for digest in old | new:
            entry = index.setdefault(digest, {"rows": [], "omitted": [], "custodians": set()})
            entry["rows"].append(i)
            entry["custodians"].add("unknown" if custodian.lower() == "unknown" else custodian)
            if digest in old and digest not in new:
                entry["omitted"].append(i)
    return index, pins(data["available"])


def changes(data):
    index, available = inventory(data)
    omitted = [{"sha256": pin, "rows": item["omitted"], "on_hand": pin in available}
               for pin, item in sorted(index.items()) if item["omitted"]]
    return {"omitted": omitted, "review": bool(omitted), "scope": "LIST_CHANGES"}


def missing(index, available):
    requests = []
    for pin in sorted(index.keys() - available):
        sources = index[pin]["custodians"]
        # An unknown or conflicting owner is never resolved by taking the first row.
        owner = next(iter(sources)) if len(sources) == 1 and "unknown" not in sources else None
        requests.append({"sha256": pin, "rows": index[pin]["rows"], "ask": owner})
    return requests


def request(data):
    index, available = inventory(data)
    entries = missing(index, available)
    return {"requests": entries, "review": bool(entries), "scope": "MISSING_BYTES"}


def reconcile(data):
    index, available = inventory(data, compare=True)
    received = pins(data["received"])
    needed = index.keys() - available
    remaining = missing(index, available | received)
    omitted = sorted(k for k, row in index.items() if row["omitted"])
    return {"filled": sorted(needed & received), "remaining": remaining, "omitted": omitted,
            "unrequested_count": len(received - needed), "review": bool(remaining or omitted),
            "scope": "SUPPLEMENT_ONLY"}


ACTIONS = {"changes": changes, "request": request, "reconcile": reconcile}


if __name__ == "__main__":
    raise SystemExit(cli())


# The standalone command above needs only Python. The host loads these adapters.
from openjiuwen.core.foundation.tool import Tool, ToolCard


class DroppedReferences(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_evi_changes", name="rp_evi_changes",
            description="Find references dropped during review. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. references=[[uniqueSlot,custodianOrUnknown,[beforeSHA256],[reviewSHA256]]], available=[SHA256].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("changes", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class MissingOriginals(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_evi_request", name="rp_evi_request",
            description="Group missing originals by SHA-256 and flag uncertain custody. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. references=[[uniqueSlot,custodianOrUnknown,[beforeSHA256],[reviewSHA256]]], available=[SHA256].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("request", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class SupplementCheck(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_evi_reconcile", name="rp_evi_reconcile",
            description="Recheck received digests and retain unresolved omissions. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. references=[[uniqueSlot,custodianOrUnknown,[beforeSHA256],[reviewSHA256]]], available=[SHA256], received=[SHA256].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("reconcile", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)
