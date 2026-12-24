"""A narrow read-only second opinion. It can flag contradictory rollbacks but can never clear a case."""
from . import followup, review
from .sources import canonical, digest, fields, need

STATES = "shift_transactions"
ROWS = "shift_receipt_positions"


def observations(sheet, case):
    """Return transaction labels and related receipt positions only. No raw ids, amounts or verdicts."""
    facts = sheet["facts"]
    stems = [p[:-7] for p in facts if p.endswith(".request")]
    local = [stem for stem in stems if int(stem.split(".")[0]) in case["heads"]]
    request = facts[local[0] + "request"]
    states, rows = {}, {}
    for stem in local:
        state = facts[stem + "state"]
        if state and all(state[k] == facts[stem + "request"][k] for k in ("id", "target")):
            states[stem + "state"] = state["transaction"]
    if ROWS in reads(states):
        seen = set()
        for at, value in facts.items():
            stem, key = at.rsplit(".", 1)
            if facts[stem + ".request"]["kind"] != request["kind"]:
                continue
            row = value if key.startswith("row") else value.get("row") if key == "original" else None
            if row and row["id"] == request["id"] and (key == "original" or (stem, digest(row)) not in seen):
                seen.add((stem, digest(row)))
                rows[at] = "same_request"
    return {STATES: states, ROWS: rows}


def reads(states):
    return [STATES, ROWS] if "rolled_back" in states.values() else [STATES]


def suggest(case_id, states, rows):
    if "rolled_back" not in states.values() or not rows:
        return None
    issues = ["ROLLBACK_CONFLICT"]
    if "committed" in states.values():
        issues.append("TRANSACTION_CONFLICT")
    return {"case": case_id, "status": "manual_review", "findings": issues,
            "citations": sorted([*states, *rows])}


def via_sdk(bridge, key, data, mode=None, count=0):
    command = {"op": "shift", "case": key}
    if mode:
        command.update(op="shift_follow", mode=mode, heads=count)
    bridge.send(command)
    expected = reads(data[STATES])
    if followup.TOOL in data:
        expected.append(followup.TOOL)
    for name in expected:
        need(bridge.get() == {"op": "inspect", "case": key, "tool": name}, "SHIFT_DISPATCH")
        bridge.send({"observation": data[name]})
    result = bridge.get()
    fields(result, "op", "case", "answer", "trace")
    trace = [{"tool": k, "sha256": digest(data[k])} for k in expected]
    need(result["op"] == "cited" and result["case"] == key and result["trace"] == trace, "SHIFT_FEEDBACK")
    return result["answer"]


def opinion(sheet, selection, case, mode=None, bridge=None):
    key = selection["case"]
    data = observations(sheet, selection)
    first = suggest(key, data[STATES], data[ROWS])
    expanded = followup.selected(mode, len(selection["heads"]), first)
    expected = first
    if expanded:
        extra = data[followup.TOOL] = followup.project(sheet, selection)
        expected = followup.refine(first, extra)
    if bridge is not None:
        answer = via_sdk(bridge, key, data, mode, len(selection["heads"]))
        need(canonical(answer) == canonical(expected), "SHIFT_PROPOSAL")
    # Assessment starts after both proposals are fixed. Never use a missed fact to choose a tool.
    row = {"case": key, "tools": reads(data[STATES]), "suggestion": first,
           "check": review.assess(case, first) if first else None}
    if expanded:
        row["tools"].append(followup.TOOL)
        row["followup"] = {"limited": extra["limited"], "positions": sorted(extra["facts"]),
                           "bytes": len(canonical(extra)), "observation_sha256": digest(extra),
                           "suggestion": expected, "check": review.assess(case, expected)}
    return row


def audit(batch, register_pin, bridge=None, *, mode=None):
    need(mode is None or mode in followup.MODES, "FOLLOWUP_MODE")
    sheet = review.worksheet(batch, register_pin)
    cases = {review.name(c): c for c in batch["report"]["cases"]}
    rows = [opinion(sheet, selection, cases[selection["case"]], mode, bridge) for selection in sheet["cases"]]
    result = {"batch_sha256": sheet["batch_sha256"], "engine": "openjiuwen/tools" if bridge else "offline-rule",
              "rows": rows, "matched_flags": sum(bool(r["check"] and r["check"]["matched"]) for r in rows),
              "partial_flags": sum(bool(r["check"] and not r["check"]["matched"]) for r in rows),
              "abstentions": sum(r["check"] is None for r in rows), "pending": batch["report"]["pending"],
              "missing": sheet["missing"], "provider_requests": 0, "writes_authorized": False}
    if mode:
        extra = [r["followup"] for r in rows if "followup" in r]
        checks = [r.get("followup", r)["check"] for r in rows if r["suggestion"]]
        result["followup"] = {
            "mode": mode, "reads": len(extra), "limited": sum(r["limited"] for r in extra),
            "positions": sum(len(r["positions"]) for r in extra), "bytes": sum(r["bytes"] for r in extra),
            "complete": sum(c["matched"] for c in checks), "partial": sum(not c["matched"] for c in checks),
            "unsupported": sum(any(e.startswith("UNSUPPORTED_") for e in c["errors"]) for c in checks),
            "silent_holds": [r["case"] for r in rows if not r["suggestion"] and cases[r["case"]]["status"] == "manual_review"],
        }
    return result


async def run_tools(key, exchange, mode=None, count=0):
    """Use real openJiuwen FunctionTools in the existing keyless, network-denied worker."""
    from openjiuwen.core.foundation.tool import tool

    trace = []

    @tool(name=STATES, description="Read transaction labels for this shift case only.")
    def transactions(case: str) -> dict:
        return exchange(STATES, case)

    @tool(name=ROWS, description="Find receipt positions for the same request in this shift only.")
    def receipts(case: str) -> dict:
        return exchange(ROWS, case)

    @tool(name=followup.TOOL, description="Read related masked facts for a flagged case only.")
    def related(case: str) -> dict:
        return exchange(followup.TOOL, case)

    async def invoke(ability):
        result = await ability.invoke({"case": key})
        trace.append({"tool": ability.card.name, "sha256": digest(result)})
        return result

    states = await invoke(transactions)
    rows = await invoke(receipts) if ROWS in reads(states) else {}
    first = suggest(key, states, rows)
    answer = followup.refine(first, await invoke(related)) if followup.selected(mode, count, first) else first
    return {"op": "cited", "case": key, "answer": answer, "trace": trace}
