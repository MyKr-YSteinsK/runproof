"""Two exports of one refund ledger. Only the registered, redacted rows enter tools."""
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Condition

if __package__:
    from . import joint_check as plugins
else:
    import joint_check as plugins

need = plugins.need
ROOT = Path(__file__).resolve().parent
SCHEMA = "runproof-refund-register/v1"
REPORT = "runproof-refund-review/v1"
SLOTS = ("current", "previous")
TOOLS = {
    "request": ("handover", "rp_evi_request", "MissingOriginals"),
    "match": ("refund", "rp_settle_match", "RequestMatch"),
    "limits": ("refund", "rp_settle_limits", "OrderCaps"),
    "revisions": ("refund", "rp_settle_revisions", "LedgerDiff"),
}
MAX_ROWS = 16
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,23}")
PIN = re.compile(r"[0-9a-f]{64}")


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def example(cap_minor, scenario):
    """Three notifications, two receipts. The second refund may differ by one cent."""
    need(scenario in ("same", "changed", "missing", "conflict"), "SCENARIO")
    one = ["R1", "Q1", "ORDER7", "CNY", 2500]
    two = ["R2", "Q2", "ORDER7", "CNY", 2500]
    scope = {"ledger": "SHOP7", "window": "DAY1"}
    current = [one, one, two]
    previous = [one, two]
    if scenario in ("changed", "missing"):
        previous[1] = [*two[:-1], 2501]
    if scenario == "conflict":
        current[1] = [*one[:-1], 2501]
    files = {}
    register = {"schema": SCHEMA, **scope, "orders": [["ORDER7", "CNY", cap_minor]],
                "requests": [one[1:], two[1:]]}
    for slot, revision, table in (("current", 2, current), ("previous", 1, previous)):
        files[slot] = encode({**scope, "revision": revision, "receipts": table})
        register[slot] = {"revision": revision, "sha256": digest(files[slot])}
    files["register"] = encode(register)
    if scenario == "missing":
        del files["previous"]
    return files


def checked(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys), "FIELDS")


def labels(*values):
    need(all(type(v) is str and TOKEN.fullmatch(v) for v in values), "LABEL")


def rows(values, width, *, reference=False):
    need(type(values) is list and len(values) <= MAX_ROWS, "ROWS")
    for row in values:
        need(type(row) is list and len(row) == width, "COLUMNS")
        labels(*row[:-2])
        need(isinstance(row[-2], str) and re.fullmatch("[A-Z]{3}", row[-2]), "CURRENCY")
        need(type(row[-1]) is int and 0 < row[-1] <= 10**12, "MINOR_UNITS")
    if reference:
        need(values and len({r[0] for r in values}) == len(values), "REFERENCE")


def load_case(raw, pin):
    """Authenticate the register before using any of its fields to interpret the files."""
    need("register" in raw and set(raw) <= {"register", *SLOTS}, "REGISTER_REQUIRED")
    need(digest(raw["register"]) == pin, "WRONG_REGISTER")
    reg = plugins.decode(raw["register"])
    checked(reg, ("schema", "ledger", "window", "orders", "requests", *SLOTS))
    need(reg["schema"] == SCHEMA, "REGISTER_VERSION")
    labels(reg["ledger"], reg["window"])
    rows(reg["requests"], 4, reference=True)
    rows(reg["orders"], 3, reference=True)
    for slot in SLOTS:
        ref = reg[slot]
        checked(ref, ("revision", "sha256"))
        need(isinstance(ref["sha256"], str) and PIN.fullmatch(ref["sha256"]), "EXPORT_PIN")
        need(type(ref["revision"]) is int and 0 < ref["revision"] <= 10**9, "REVISION")
    need(reg["current"]["revision"] > reg["previous"]["revision"] and
         reg["current"]["sha256"] != reg["previous"]["sha256"], "REVISION_ORDER")
    exports = {}
    for slot in SLOTS:
        if slot not in raw:
            continue
        need(digest(raw[slot]) == reg[slot]["sha256"], "WRONG_EXPORT")
        doc = plugins.decode(raw[slot])
        checked(doc, ("ledger", "window", "revision", "receipts"))
        need(doc["ledger"] == reg["ledger"] and doc["window"] == reg["window"], "EXPORT_SCOPE")
        need(type(doc["revision"]) is int and doc["revision"] == reg[slot]["revision"], "EXPORT_REVISION")
        rows(doc["receipts"], 5)
        exports[slot] = doc["receipts"]
    return {"register": reg, "exports": exports}


def collapse(table):
    """Only identical copies can share a position in the unique-ID revisions tool."""
    by_id = {}
    positions = {}
    conflicts = set()
    for i, row in enumerate(table, 1):
        key = row[0]
        if by_id.setdefault(key, row) != row:
            conflicts.add(key)
        positions.setdefault(key, []).append(i)
    return {"unique": list(by_id.values()), "positions": list(positions.values()),
            "conflicting_rows": [v for k, v in positions.items() if k in conflicts]}


def missing(evidence):
    return {SLOTS[i - 1] for req in evidence["requests"] for i in req["rows"]}


def comparison_block(case, results):
    absent = missing(results["request"])
    if absent:
        return "MISSING_EXPORT"
    if any("RECEIPT_CONFLICT" in item["flags"] for item in results["match"]["exceptions"]):
        return "CURRENT_ID_CONFLICT"
    previous = case["exports"]["previous"]
    if not previous:
        # Version 1.0.0 of the plugin requires at least one row in its reference.
        return "EMPTY_PREVIOUS_EXPORT"
    if collapse(previous)["conflicting_rows"]:
        return "PREVIOUS_ID_CONFLICT"
    return None


def next_query(case, results):
    """A bounded offline policy shared by the SDK and the independent command-line replay."""
    reg, exports = case["register"], case["exports"]
    if "request" not in results:
        refs = [[slot, "finance", [reg[slot]["sha256"]], [reg[slot]["sha256"]]] for slot in SLOTS]
        return "request", {"references": refs, "available": [reg[s]["sha256"] for s in SLOTS if s in exports]}
    if "current" in missing(results["request"]):
        return None
    if "match" not in results:
        return "match", {"requests": reg["requests"], "receipts": exports["current"]}
    if "limits" not in results:
        return "limits", {"orders": reg["orders"], "receipts": exports["current"]}
    if "revisions" not in results and not comparison_block(case, results):
        return "revisions", {s: collapse(exports[s])["unique"] for s in SLOTS}
    return None


def record(action, payload, result, tools=TOOLS):
    need(type(result) is dict and result.get("status") == "CHECKED" and
         result.get("writes_authorized") is False and type(result.get("review")) is bool, "PLUGIN_RESULT")
    return {"tool": tools[action][1], "payload_sha256": digest(encode(payload)), "result": result}


def plugin_bytes(family):
    path = ROOT / "packages" / ("runproof-" + plugins.HOSTS[family] + ".zip")
    return plugins.checked_script(family, path)


_batch = ContextVar("runproof_ledger_batch", default=None)


@contextmanager
def verified_batch(*, fresh=False):
    """Limit reuse of the pinned offline tools to one synchronous comparison. No disk cache."""
    totals = {"process_calls": 0, "reused": 0}
    state = {"replies": {}, "size": 0, "totals": totals, "enabled": not fresh,
             "guard": Condition(), "running": set()}
    token = _batch.set(state)
    try:
        yield totals
    finally:
        state["enabled"] = False
        state["replies"].clear()
        _batch.reset(token)


def verified_map(function, items):
    """Bound work to one open batch. Only that batch travels to the read-only workers."""
    batch = _batch.get()
    if batch is None or not batch["enabled"]:
        return list(map(function, items))

    from concurrent.futures import ThreadPoolExecutor

    def run(item):
        token = _batch.set(batch)
        try:
            return function(item)
        finally:
            _batch.reset(token)

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(run, items))
    except RuntimeError as exc:
        raise ValueError("TOOL_BATCH_FAILED") from exc


def _run_tool(batch, code, action, payload, tools):
    with TemporaryDirectory(prefix="RunProof ledger ") as tmp:
        script = Path(tmp) / (action + "-tool.py")
        script.write_bytes(code)
        if batch is not None:
            with batch["guard"]:
                batch["totals"]["process_calls"] += 1
        return record(action, payload, plugins.execute(script, action, payload), tools)


def _checked_tool(family, code, action, payload, tools):
    batch = _batch.get()
    if batch is None or not batch["enabled"]:
        return _run_tool(batch, code, action, payload, tools)

    # Serialize only identical inputs. The external program never runs under the lock.
    key = family, code, action, plugins.tool_input(payload)
    guard = batch["guard"]
    with guard:
        guard.wait_for(lambda: key not in batch["running"])
        saved = batch["replies"].get(key)
        if saved is not None:
            batch["totals"]["reused"] += 1
            return record(action, payload, plugins.decode(saved), tools)
        batch["running"].add(key)
    try:
        entry = _run_tool(batch, code, action, payload, tools)
        # Cache private bytes only after validation. The caller owns the returned dict.
        saved = json.dumps(entry["result"], ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode()
        size = len(code) + len(key[-1]) + len(saved)
        with guard:
            if len(batch["replies"]) < 2048 and batch["size"] + size <= 16 << 20:
                batch["replies"][key] = saved
                batch["size"] += size
        return entry
    finally:
        with guard:
            batch["running"].remove(key)
            guard.notify_all()


def replay(case, *, tools=TOOLS, query_for=next_query):
    """Reopen each pinned package on every replay, even within an explicit batch."""
    scripts = {family: plugin_bytes(family) for family in sorted({spec[0] for spec in tools.values()})}
    results, trace = {}, []
    while query := query_for(case, results):
        action, payload = query
        need(action in tools and action not in results, "UNEXPECTED_TOOL")
        family = tools[action][0]
        entry = _checked_tool(family, scripts[family], action, payload, tools)
        trace.append(entry)
        results[action] = entry["result"]
    return trace


def history_changes(exports, result):
    old, new = (collapse(exports[s]) for s in ("previous", "current"))
    differences = []
    for change in result["changed"]:
        i, j = change["before"] - 1, change["after"] - 1
        before, after = old["unique"][i], new["unique"][j]
        differences.append({"previous_rows": old["positions"][i], "current_rows": new["positions"][j],
                            "fields": [k for k, a, b in zip(("receipt", "request", "order", "currency", "minor"),
                                                            before, after) if a != b]})
    return {"changed": differences, "removed": [old["positions"][i - 1] for i in result["removed"]],
            "added": [new["positions"][i - 1] for i in result["added"]]}


def summarize(case, trace):
    results = {}
    for entry in trace:
        query = next_query(case, results)
        need(query is not None, "EXTRA_TOOL")
        action, payload = query
        need(encode(record(action, payload, entry["result"])) == encode(entry), "TOOL_DISAGREEMENT")
        results[action] = entry["result"]
    need(next_query(case, results) is None, "MISSING_TOOL")
    reg, exports = case["register"], case["exports"]
    totals = []
    for account in results.get("limits", {}).get("accounts", []):
        pos, total = account["order_row"], account["observed_minor"]
        limit = reg["orders"][pos - 1][2] if pos else None
        totals.append(account | {"limit_minor": limit, "excess_minor": None if total is None or limit is None
                                 else max(0, total - limit)})
    blocked = comparison_block(case, results)
    checks = [a for a, r in results.items() if r["review"]]
    groups = {s: collapse(rows) for s, rows in exports.items()}
    return {
        "review": bool(checks or blocked), "writes_authorized": False, "scope": "TWO_REGISTERED_EXPORTS",
        "unresolved": checks, "history_block": blocked,
        "missing": [s for s in SLOTS if s in missing(results["request"])],
        "totals": totals, "match_exceptions": results["match"]["exceptions"] if "match" in results else None,
        "positions": {s: g["positions"] for s, g in groups.items()},
        "conflicts": {s: g["conflicting_rows"] for s, g in groups.items()},
        "repeat_notifications": results["match"]["repeat_notifications"] if "match" in results else None,
        "history": history_changes(exports, results["revisions"]) if "revisions" in results else None,
    }


def make_report(raw, case, trace):
    return {"schema": REPORT, "files": {k: digest(v) for k, v in raw.items()},
            "plugins": {s: plugins.CATALOG[s][-1] for s in plugins.HOSTS.values()},
            "trace": trace, "assessment": summarize(case, trace)}
