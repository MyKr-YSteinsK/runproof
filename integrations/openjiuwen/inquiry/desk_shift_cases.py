"""Request-level triage over already checked desk histories. Never merge two timelines."""
from collections import defaultdict

from . import desk_intake, refund_collection
from .sources import need

PROVEN = ("confirmed", "rolled_back")
ORDER = ("CHECK", "LOCATE", "TRACE", "KNOWN", "EARLIER")
# Order fixes the most useful first instruction, independent of delivery order.
NEXT = ("LOCATE", "REGISTER", "CONFLICT", "STATE", "RECEIPTS", "MISSING", "PICKUP", "APPLICANT",
        "DECLINED", "UNAVAILABLE", "WAITING", "CHECK_ACCOUNT", "MISMATCH", "DIFFERENCE", "NONCE",
        "PROGRAM", "CONTROL", "REVIEW")


def issues(path, events):
    """One file can have both a correction and an anomaly. Keep the earlier step."""
    items = []

    def add(code, owner, step=None, **detail):
        items.append(dict(code=code, owner=owner, step=step, **detail))

    if path["turn"] is None:
        add("LOCATE", "registration", status=path["intake"]["status"])
    if problems := path.get("intake", {}).get("issues"):
        add("REGISTER", "registration", issues=problems)
    if path["reused_nonce"]:
        add("NONCE", "maintainer")
    for i, event in enumerate(events):
        outcome, step = event["outcome"], event["step"]
        if outcome == "state_unavailable":
            add("STATE", "ledger", step)
        if outcome == "receipts_unavailable":
            add("RECEIPTS", "receipts", step)
        if event["action"].startswith("ask_"):
            owner = event["action"][4:]
            if outcome == "mismatch":
                fixed = next((s["step"] for s in events[i + 1:] if s["action"] == event["action"]
                              and s["outcome"] == "match"), None)
                add("MISMATCH", owner, step, corrected_at=fixed)
            elif outcome in ("declined", "unavailable", "waiting"):
                add(outcome.upper(), owner, step)
            elif outcome in ("applicant", "pickup_stopped"):
                clue = path["clues"][-1]
                add("APPLICANT" if outcome == "applicant" else "PICKUP", owner, step,
                    field=clue["field"], status=clue["status"])
    if path["turn"] and path["missing"] and not path["waiting"] and not any(
            i["code"] in ("DECLINED", "UNAVAILABLE") for i in items):
        for key in path["missing"]:
            add("MISSING", refund_collection.OWNERS[key])
    if path["result"] and path["result"]["decision"] == "hold" and not path["missing"] and not any(
            i["code"] in ("STATE", "RECEIPTS") for i in items):
        add("CHECK_ACCOUNT", "ledger", len(events))
    return items


def _differences(source, slots):
    # Keep both sides and the exact common question. A later continuation can
    # contain the very same earlier answer; it does not add a vote.
    for item in source["differences"]:
        groups = [sorted(n for path in group for n in slots[path]) for group in item["alternatives"]]
        yield {**item, "slots": groups}


def _merchant(rows):
    decisions = {row["decision"] for row in rows}
    if len(decisions) == 1:
        return decisions.pop()
    return "CONFLICT" if decisions else "UNKNOWN"


def _group(key, rows, paths, differences):
    case, turn, opening = key
    selected = {r["path"] for r in rows}
    first = paths[rows[0]["path"]]
    need(all(paths[p]["request"] == first["request"] for p in selected), "SHIFT_REQUEST")
    live = [r for r in rows if not r["continued_in"]]
    affected = [i for i, d in enumerate(differences, 1)
                if any(selected.intersection(part) for part in d["alternatives"])]
    slots = sorted(i for r in rows for i in r["slots"])
    # Only a verified original decision is business evidence. The agent may
    # reach it again, but it does not constitute a second source.
    support = []
    for row in rows:
        result = paths[row["path"]]["result"]
        if result and result["decision"] in PROVEN:
            support.append({"slots": row["slots"], "path": row["path"], "step": len(row["evidence"]),
                            "decision": result["decision"]})
    merchant = _merchant(support)
    agenda = defaultdict(set)
    for row in live:
        for issue in row["issues"]:
            agenda[issue["code"], issue["owner"]].update(row["slots"])
        if any(test["status"] != "SUPPORTED" for test in row.get("controls", [])):
            agenda["CONTROL", "maintainer"].update(row["slots"])
    # An already blocked action is still worth investigating after a file arrives.
    # Never treat a separate test or a one-question probe as an actual proposal.
    for row in rows:
        if any(s["status"] == "BLOCKED" for s in row["previous"]):
            agenda["PROGRAM", "maintainer"].update(row["slots"])
    for n in affected:
        diff = differences[n - 1]
        agenda["DIFFERENCE", diff["to"]].update(i for group in diff["slots"] for i in group)
    if merchant == "CONFLICT":
        agenda["CONFLICT", "ledger"].update(slots)
    if not agenda and any(desk_intake.needs_review(paths[r["path"]]) for r in live):
        agenda["REVIEW", "maintainer"].update(slots)
    tasks = [{"code": code, "owner": owner, "slots": sorted(refs)}
             for (code, owner), refs in sorted(agenda.items(), key=lambda pair: (NEXT.index(pair[0][0]), pair[0][1]))]
    if not live and not affected:
        state = "EARLIER"
    elif turn is None:
        state = "LOCATE"
    elif merchant not in PROVEN:
        state = "CHECK"
    else:
        state = "TRACE" if tasks else "KNOWN"
    attention = state in ("LOCATE", "CHECK", "TRACE")
    need(bool(tasks) == attention, "SHIFT_ATTENTION")
    need(all(row["amount_fen"] == rows[0]["amount_fen"] for row in rows), "SHIFT_AMOUNT")
    return {"case_sha256": case, "turn": turn, "opening": opening, "amount_fen": rows[0]["amount_fen"],
            "request": first["request"], "slots": slots, "records": len(rows),
            "openings": len({paths[k]["opening"] for k in selected}), "differences": affected,
            "state": state, "attention": attention, "merchant": merchant if turn else None,
            "support": support, "tasks": tasks}


def queue(source, rows):
    by_key, slots = defaultdict(list), defaultdict(list)
    for row in rows:
        path = source["paths"][row["path"]]
        turn = path["turn"]
        by_key[path["case_sha256"], turn, None if turn else path["opening"]].append(row)
        slots[row["path"]].extend(row["slots"])
    differences = list(_differences(source, slots))
    groups = [_group(k, members, source["paths"], differences) for k, members in by_key.items()]
    groups.sort(key=lambda x: (ORDER.index(x["state"]), x["case_sha256"], x["turn"] or 0, x["opening"]))
    need(sum(g["turn"] is not None for g in groups) == source["counts"]["requests"], "SHIFT_COUNT")
    return groups, differences


def totals(source, rows, groups):
    statuses = [g["state"] for g in groups]
    conversations = [s for r in rows for s in r["previous"]]
    isolated = [s for r in rows for s in r["singles"]]
    modes = [r["work"] for r in rows]
    branches = [r["route"] for r in rows if r["route"]]
    return {**source["counts"], "records": len(rows), "unresolved": statuses.count("CHECK"),
            "trace": statuses.count("TRACE"), "follow_requests": statuses.count("CHECK") + statuses.count("TRACE"),
            "unlocated": statuses.count("LOCATE"), "earlier_registrations": statuses.count("EARLIER"),
            "program_turns": sum(s["actor"] == "program" for s in conversations),
            "program_singles": sum(s["actor"] == "program" for s in isolated),
            "reviewer_turns": sum(s["actor"] == "reviewer" for s in conversations),
            "reviewer_singles": sum(s["actor"] == "reviewer" for s in isolated),
            "blocked": sum(s["status"] == "BLOCKED" for s in conversations),
            "kept": modes.count("KEEP"), "started": modes.count("START"), "resumed": modes.count("RESUME"),
            "rechecked": modes.count("RECHECK"), "stopped": modes.count("STOP"),
            "agent_paths": len(branches), "agent_turns": sum(len(b["steps"]) for b in branches),
            **{"agent_" + status.lower(): sum(b["status"] == status for b in branches)
               for status in ("GAP", "BLOCKED", "HOLD", "SUPPORTED")}}
