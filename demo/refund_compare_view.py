"""A small first read of a verified comparison. Full original pages remain independently usable."""
from pathlib import Path

from demo.refund_consult_view import ACTIONS, DECISIONS, REASONS
from demo.refund_contrast_view import STATE
from integrations.openjiuwen.inquiry.refund_versions import SIDES
from integrations.openjiuwen.inquiry.sources import canonical, need

TOKEN = "__CHECKED_EXAMPLES__"


def template():
    page = Path(__file__).with_name("refund_compare.html").read_text(encoding="utf-8")
    need(page.count(TOKEN) == 1, "EXAMPLE_TEMPLATE")
    return page


def _steps(route, side):
    steps = []
    for step in route["steps"]:
        # The next tool's result belongs to the next step, never to this decision.
        view = side.views[step["group"]]
        seen = view["observations"]
        state = "not_read" if not seen.get("state") else (seen["state"].get("snapshot") or {}).get("transaction", "unavailable")
        receipt = seen.get("receipts")
        count = "not_read" if not receipt else (len(receipt["rows"]) if receipt.get("rows") is not None else "unavailable")
        steps.append({"received": view["received"], "state": state, "count": count,
                      "action": step["action"], "arrival": step["arrival"]})
    return {"steps": steps, "result": route["result"]}


def examples(report, sides, review):
    rows = report["rows"]
    choices = {key: [] for key in ("retry", "later", "both", "different")}
    for item in review["findings"]:
        if len(item["retry_replies"]) == 2:
            key = "both"
        elif item["later_retry"]:
            key = "later"
        else:
            key = "retry" if item["retry_replies"] else "different"
        choices[key].append(item["row"])
    tasks = review["follow_up"]
    for label in ("unresolved", "unavailable", "stopped_early", "delivery", "blocked"):
        choices[label] = tasks[label]
    if not any(choices.values()):
        choices["same"] = list(range(1, len(rows) + 1))
    picks = []
    for label, group in choices.items():
        if not group:
            continue
        # Prefer a retry after a longer exchange so a person can go back to the missed check.
        n = max(group, key=lambda i: max(rows[i - 1][k]["retry_at"] or 0 for k in SIDES))
        row = rows[n - 1]
        source = row["origin"]["source"]
        queue = next(q for q in report["queues"] if q["source"] == source)
        jumps = [row[k]["retry_at"] for k in SIDES if row[k]["retry_at"]]
        pair = {k: _steps(row[k], side) for k, side in zip(SIDES, sides, strict=True)}
        last = max(len(v["steps"]) for v in pair.values())
        picks.append({"kind": label, "size": len(group), "origin": row["origin"], "at": min(jumps) if jumps else last,
                      "position": queue["rows"].index(n) + 1, "first": row["first_change"],
                      "control": row["control"]["decision"], **pair})
    return picks


def render(report, sides, review, pins):
    cases = []
    for h in pins:
        origin = [k for k, s in report["sources"].items() if s["case_sha256"] == h]
        need(len(origin) == 1, "CASE_UNBOUND")
        cases.append({"name": origin[0], "pin": h, "cell": report["sources"][origin[0]]["cell"]})
    data = {"conditions": len(report["rows"]), "cases": cases, "same": report["same_record"],
            "groups": review["groups"], "summary": review["summary"], "picks": examples(report, sides, review),
            "rules": {k: s["rule"] for k, s in report["sides"].items()},
            "practice": all(s["practice"] for s in report["sides"].values()),
            "actions": ACTIONS, "states": STATE, "decisions": DECISIONS, "reasons": REASONS}
    return template().replace(TOKEN, canonical(data).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
