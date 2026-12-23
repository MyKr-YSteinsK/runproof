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


def table(rows, columns):
    require(type(rows) is list and len(rows) <= 512, "ROWS")
    for row in rows:
        require(type(row) is list and len(row) == columns, "COLUMNS")
        require(all(token(key) for key in row[:-2]), "IDENTIFIER")
        require(isinstance(row[-2], str) and re.fullmatch("[A-Z]{3}", row[-2]), "CURRENCY")
        require(type(row[-1]) is int and 0 < row[-1] <= 10**12, "MINOR_UNITS")
    return rows


def keyed(rows, columns):
    values = {}
    for row in table(rows, columns):
        require(row[0] not in values, "DUPLICATE_REFERENCE")
        values[row[0]] = tuple(row[1:])
    require(values, "EMPTY_REFERENCE")
    return values


def remittances(data, reference):
    require(type(data) is dict and set(data) == {reference, "receipts"}, "FIELDS")
    rows = table(data["receipts"], 5)
    # One ledger per call. Same receipt on a different order is a conflict on both sides.
    variants = {}
    for row in rows:
        variants.setdefault(row[0], set()).add(tuple(row[1:]))
    return rows, variants


def match(data):
    rows, variants = remittances(data, "requests")
    expected = keyed(data["requests"], 4)
    groups = {k: [] for k in expected}
    for i, row in enumerate(rows, 1):
        groups.setdefault(row[1], []).append(i)
    issues = []
    for pos, (key, indices) in enumerate(groups.items(), 1):
        receipts = {rows[i - 1][0] for i in indices}
        flags = []
        if key not in expected:
            flags.append("UNLISTED_REQUEST")
        if not indices:
            flags.append("NO_RECEIPT")
        if len(receipts) > 1:
            flags.append("MULTIPLE_RECEIPTS")
        if any(len(variants[r]) != 1 for r in receipts):
            flags.append("RECEIPT_CONFLICT")
        if key in expected:
            for j, field in enumerate(("ORDER", "CURRENCY", "AMOUNT")):
                if any(rows[i - 1][2 + j] != expected[key][j] for i in indices):
                    flags.append(field)
        if flags:
            issues.append({"request_row": pos if key in expected else None, "receipt_rows": indices, "flags": flags})
    repeats = len(rows) - sum(map(len, variants.values()))
    return {"exceptions": issues, "review": bool(issues), "scope": "REQUEST_MATCH",
            "repeat_notifications": repeats, "distinct_receipt_ids": len(variants)}


def limits(data):
    rows, variants = remittances(data, "orders")
    orders = keyed(data["orders"], 3)
    groups = {key: [] for key in orders}
    for i, row in enumerate(rows, 1):
        groups.setdefault(row[2], []).append(i)
    accounts = []
    for pos, (order, indices) in enumerate(groups.items(), 1):
        flags = []
        if order not in orders:
            flags.append("UNKNOWN_ORDER")
        receipts = {rows[i - 1][0] for i in indices}
        if any(len(variants[r]) != 1 for r in receipts):
            flags.append("CONFLICTING_RECEIPT")
        if order in orders and any(rows[i - 1][3] != orders[order][0] for i in indices):
            flags.append("CURRENCY")
        total = None
        if not flags:
            total = sum(next(iter(variants[r]))[-1] for r in receipts)
            if total > orders[order][1]:
                flags.append("ABOVE_LIMIT")
        accounts.append({"order_row": pos if order in orders else None, "receipt_rows": indices,
                         "observed_minor": total, "flags": flags})
    return {"accounts": accounts, "review": any(a["flags"] for a in accounts), "scope": "ORDER_LIMITS"}


def revisions(data):
    require(type(data) is dict and set(data) == {"previous", "current"}, "FIELDS")
    old = keyed(data["previous"], 5)
    now = {r[0]: tuple(r[1:]) for r in table(data["current"], 5)}
    require(len(now) == len(data["current"]), "DUPLICATE_REFERENCE")
    removed = [i for i, key in enumerate(old, 1) if key not in now]
    added = [i for i, key in enumerate(now, 1) if key not in old]
    new_pos = {key: i for i, key in enumerate(now, 1)}
    changed = [{"before": i, "after": new_pos[k]} for i, (k, value) in enumerate(old.items(), 1)
               if k in now and value != now[k]]
    return {"removed": removed, "added": added, "changed": changed, "review": bool(removed or added or changed),
            "scope": "LEDGER_CHANGES"}


ACTIONS = {"match": match, "limits": limits, "revisions": revisions}


if __name__ == "__main__":
    raise SystemExit(cli())


# The standalone command above needs only Python. The host loads these adapters.
from openjiuwen.core.foundation.tool import Tool, ToolCard


class RequestMatch(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_settle_match", name="rp_settle_match",
            description="Distinguish repeat notifications from multiple receipts per request. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. requests=[[request,order,ISOcurrency,minor]], receipts=[row]. row=[receipt,request,order,ISOcurrency,positiveIntMinor].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("match", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class OrderCaps(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_settle_limits", name="rp_settle_limits",
            description="Compare each order total with its refund limit. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. orders=[[order,ISOcurrency,capMinor]], receipts=[row]. row=[receipt,request,order,ISOcurrency,positiveIntMinor].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("limits", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class LedgerDiff(Tool):
    def __init__(self):
        super().__init__(ToolCard(
            id="rp_settle_revisions", name="rp_settle_revisions",
            description="Locate added, changed and removed receipts in two exports. Offline, one source, no write permission.",
            input_params={
                "type": "object", "required": ["payload"], "additionalProperties": False,
                "properties": {"payload": {
                    "type": "string",
                    "description": "JSON object. previous=[row], current=[row], unique IDs. row=[receipt,request,order,ISOcurrency,positiveIntMinor].",
                }},
            },
        ))

    async def invoke(self, inputs, **kwargs):
        return dispatch("revisions", inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)
