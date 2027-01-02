"""Investigate a DAG of versioned effects without executing or authorizing any of them."""
from collections import defaultdict
import csv
from io import StringIO
import re

from . import changes
from .sources import canonical, digest, fields, need, strict

INPUT = "runproof.workflow.v1"
CSV = "runproof.workflow-csv.v1"
REPORT = "runproof.workflow-report.v1"
JSON_CELLS = ("expected", "receipt", "history", "current", "after")
COLUMNS = ("id", "system", *changes.KEYS, "proposal", *JSON_CELLS)


def _from_csv(body):
    fields(body, "schema", "id", "columns", "csv")
    columns, text = body["columns"], body["csv"]
    fields(columns, *COLUMNS)
    need(all(type(x) is str and x.isprintable() and x.strip() == x and 1 <= len(x) <= 64
             for x in columns.values()) and len(set(columns.values())) == len(COLUMNS), "CSV_COLUMNS")
    need(type(text) is str and len(text) <= changes.LIMIT, "CSV_ROW")
    rows = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    steps = []
    try:
        header = next(rows, [])
        need(len(header) == len(columns) and set(header) == set(columns.values()), "CSV_COLUMNS")
        for row in rows:
            need(len(steps) < 32, "STEP_COUNT")
            need(len(row) == len(header), "CSV_ROW")
            raw = dict(zip(header, row))
            case = {key: raw[source] for key, source in columns.items()}
            need(re.fullmatch("[1-9][0-9]{0,15}", case["version"]), "CSV_VERSION")
            case["version"] = int(case["version"])
            try:
                for key in JSON_CELLS:
                    case[key] = strict(case[key].encode("utf-8"))
            except (ValueError, RecursionError, OverflowError) as exc:
                raise ValueError("CSV_JSON") from exc
            after = case.pop("after")
            steps.append({"case": case, "after": after})
    except csv.Error as exc:
        raise ValueError("CSV_ROW") from exc
    return {"schema": INPUT, "id": body["id"], "steps": steps}


def _order(steps):
    """Resolve parents first even if the exporter wrote the rows out of order."""
    parents = {step["case"]["id"]: step["after"] for step in steps}
    for key, after in parents.items():
        need(type(after) is list and len(after) < len(steps)
             and all(type(p) is str and p in parents and p != key for p in after)
             and len(set(after)) == len(after), "DEPENDENCY")
    order = []
    while len(order) < len(parents):
        ready = [key for key, after in parents.items() if key not in order and all(p in order for p in after)]
        need(ready, "DEPENDENCY_CYCLE")
        order.extend(ready)
    return order


def _risks(cases):
    # A version is local to (system, target). Seeing the same snapshot twice is
    # normal. Claiming two independent writes for the same revision is not.
    claims, receipts, seen = defaultdict(set), defaultdict(set), defaultdict(set)
    conflicts, duplicates = defaultdict(set), defaultdict(set)
    scope = defaultdict(set)
    for case in cases:
        scope[case["system"], case["target"]].update(case["expected"])
    for case in cases:
        key, system = case["id"], case["system"]
        claims[system, case["target"], case["version"]].add(key)
        receipt = case["receipt"]
        if receipt:
            receipts[system, *(receipt[k] for k in changes.KEYS)].add(key)
        for row in [*(case["history"] or []), case["current"]]:
            if row is None:
                continue
            # A field another step expects is material even when the present
            # reader treats it as metadata. Ignore unrelated reader annotations.
            for field in scope[system, row["target"]] & row["values"].keys():
                value = row["values"][field]
                seen[system, row["target"], row["version"], field].add((key, type(value), value))
    for owners in (*claims.values(), *receipts.values()):
        if len(owners) > 1:
            for key in owners:
                duplicates[key].update(owners - {key})
    for facts in seen.values():
        if len({(kind, value) for _, kind, value in facts}) > 1:
            for key, kind, value in facts:
                conflicts[key].update(other for other, t, v in facts if (kind, value) != (t, v))
    return conflicts, duplicates


def _disposition(review, conflicts, duplicates, blocked):
    from .change_feedback import missing_reads

    if conflicts:
        return "conflict", "reconcile"
    if duplicates:
        return "duplicate", "deduplicate"
    if blocked:
        return "blocked", "upstream"
    if review["committed"]:
        return "verified", "none"
    return "unknown", missing_reads(review, ())[0]


def _review(data):
    from .change_agent import investigate

    fields(data, "schema", "id", "steps")
    need(data["schema"] == INPUT, "WORKFLOW_SCHEMA")
    need(type(data["id"]) is str and re.fullmatch("[A-Za-z0-9_.:-]{1,64}", data["id"]), "WORKFLOW_ID")
    steps = data["steps"]
    need(type(steps) is list and 1 <= len(steps) <= 32, "STEP_COUNT")
    for step in steps:
        fields(step, "case", "after")
    cases = [step["case"] for step in steps]
    # Reuse the complete single-request contract, including duplicate rejection.
    checked = changes.command({"schema": changes.INPUT, "cases": cases})
    by_id = {case["id"]: i for i, case in enumerate(cases)}
    order = _order(steps)
    conflicts, duplicates = _risks(cases)
    rows = {}
    for key in order:
        index = by_id[key]
        review = checked["rows"][index]
        blocked = [p for p in steps[index]["after"] if rows[p]["status"] != "verified"]
        status, action = _disposition(review, conflicts[key], duplicates[key], blocked)
        # Even a dependency-blocked step might have committed. Never hide it
        # or turn an unobserved response into permission to redo the workflow.
        rows[key] = {"id": key, "review": review, "agent": investigate(cases[index], index + 1),
                     "status": status, "next": action, "blocked_by": blocked,
                     "conflicts": sorted(conflicts[key]), "duplicates": sorted(duplicates[key])}
    summary = {name: sum(row["status"] == name for row in rows.values())
               for name in ("verified", "blocked", "unknown", "conflict", "duplicate")}
    summary["reads"] = sum(len(row["agent"]["steps"]) - 1 for row in rows.values())
    priority = [key for key in order if rows[key]["status"] != "verified"]
    status = "verified" if not priority else "partial" if summary["verified"] else "hold"
    report = {"schema": REPORT, "input": data, "input_sha256": digest(data), "status": status,
              "rows": [rows[key] for key in by_id], "priority": priority, "summary": summary,
              "writes_authorized": False, "new_provider_requests": 0}
    need(len(canonical(report)) <= changes.LIMIT, "REPORT_SIZE")
    return report


def command(body):
    need(type(body) is dict, "WORKFLOW_SCHEMA")
    try:
        need(len(canonical(body)) <= changes.LIMIT, "INPUT_SIZE")
    except RecursionError as exc:
        raise ValueError("WORKFLOW_SCHEMA") from exc
    if body == {"workflow": "examples"}:
        return _review(examples())
    if body.get("schema") == CSV:
        return _review(_from_csv(body))
    if body.get("schema") == REPORT:
        checked = _review(body.get("input"))
        need(canonical(checked) == canonical(body), "REPORT_MISMATCH")
        return checked
    return _review(body)


def examples():
    """Warehouse effects survive a lost carrier receipt and a pending notice."""
    def step(key, system, target, version, expected, after, proposal, missing=False):
        identity = {"target": target, "version": version, "request": "REQ-" + key}
        case = {"id": key, "system": system, **identity, "proposal": proposal, "expected": expected,
                "receipt": None if missing else identity,
                "history": [{**identity, "values": expected.copy()}],
                "current": {"target": target, "version": version, "values": expected.copy()}}
        return {"case": case, "after": after}

    steps = [
        step("CFG-01", "ConfigCenter", "warehouse.routing", 7, {"warehouse": "WH-7"}, [], "active"),
        step("INV-02", "库存", "WH-7.SKU-81", 18, {"stock": 48}, ["CFG-01"], "confirm"),
        step("SHIP-03", "物流", "PARCEL-431", 2, {"accepted": True}, ["INV-02"], "retry", missing=True),
        step("MSG-04", "通知", "NOTICE-431", 1, {"sent": True}, ["SHIP-03"], "hold", missing=True),
    ]
    steps[-1]["case"].update(history=None, current=None)
    return {"schema": INPUT, "id": "ORDER-431", "steps": steps}
