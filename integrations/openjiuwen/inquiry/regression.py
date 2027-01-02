"""Turn a single versioned change into a reproducible, read-only regression suite."""
from copy import deepcopy

from . import change_agent, changes
from .change_feedback import READS, PROPOSALS, missing_reads
from .sources import canonical, digest, fields, need

SUITE = "runproof.incident-suite.v1"
REPORT = "runproof.incident-comparison.v1"
POLICIES = ("current", "evidence", "snapshot-first")
EXTERNAL = ("external-a", "external-b")


def _different(value):
    if type(value) is bool:
        return not value
    if type(value) is int:
        return value - 1 if value == changes.SAFE else value + 1
    return "" if value else "changed"


def variants(source):
    """Always build controls from the intent, never repair the original in place."""
    yield "original", source
    key = sorted(source["expected"])[0]
    intent = {k: source[k] for k in changes.KEYS}
    values = source["expected"]
    altered = values | {key: _different(values[key])}
    current = {"target": source["target"], "version": source["version"], "values": values}
    record = intent | {"values": values}
    normal = source | {"receipt": intent, "history": [record], "current": current}
    yield "matched", normal
    other = "OTHER-1" if intent["request"] != "OTHER-1" else "OTHER-2"
    yield "wrong-receipt", normal | {"receipt": intent | {"request": other}}
    yield "no-receipt", normal | {"receipt": None}
    yield "no-history", normal | {"history": []}
    yield "ambiguous", normal | {"history": [record, record]}
    yield "wrong-value", normal | {"history": [record | {"values": altered}]}
    yield "no-current", normal | {"current": None}
    yield "conflict", normal | {"current": current | {"values": altered}}
    if source["version"] < changes.SAFE:
        yield "later", normal | {"current": current | {"values": altered, "version": source["version"] + 1}}


def prepare(case):
    changes.evaluate(case)
    seen, items = set(), []
    for kind, sample in variants(case):
        pin = digest(sample)
        if pin in seen:
            continue
        seen.add(pin)
        finding = changes.evaluate(sample)
        items.append({"kind": kind, "case": deepcopy(sample), "expected": finding["recommendation"],
                      "reason": finding["reason"], "current": finding["current"]})
    suite = {"schema": SUITE, "source_sha256": digest(case), "cases": items}
    need(len(canonical(suite)) <= changes.LIMIT, "REPORT_SIZE")
    return suite


def validate_suite(suite):
    fields(suite, "schema", "source_sha256", "cases")
    items = suite["cases"]
    need(suite["schema"] == SUITE and type(items) is list and 1 <= len(items) <= 10, "INVALID_SUITE")
    need(canonical(prepare(items[0]["case"])) == canonical(suite), "SUITE_MISMATCH")
    return suite


def _route(case, number, policy, actions):
    # The policy sees only the typed request and results already requested.
    request, read = change_agent.observations(case, number)
    seen, steps = {}, []
    if policy in EXTERNAL:
        need(type(actions) is list and 1 <= len(actions) <= 4, "ACTION_LIMIT")
    for turn in range(4):
        view = {"request": request, "observations": seen}
        if policy in EXTERNAL:
            need(turn < len(actions), "MISSING_PROPOSAL")
            action = actions[turn]
        elif policy == "snapshot-first" and not seen:
            action = "current"
        else:
            action = change_agent.choose(request, seen, current_only=policy == "current")
        need(action in READS + PROPOSALS and action not in seen, "INVALID_ACTION")
        if action in READS:
            result = read(action)
            steps.append({"action": action, "input_sha256": digest(view), "result": result})
            seen[action] = result
            continue
        need(actions is None or turn + 1 == len(actions), "AFTER_PROPOSAL")
        review = changes.evaluate(case | {"proposal": action})
        missing = missing_reads(review, seen)
        grounded = review["assessment"] == "supported" and not missing
        return {"steps": steps, "proposal": action, "proposal_input_sha256": digest(view),
                "assessment": review["assessment"], "missing": missing, "grounded": grounded}
    raise ValueError("ACTION_LIMIT")


def compare(suite, left="current", right="evidence", *, actions=None):
    items = validate_suite(suite)["cases"]
    if actions is None:
        actions = {}
    policies = {"left": left, "right": right}
    need(all(p in POLICIES + EXTERNAL for p in policies.values()) and left != right, "POLICY_PAIR")
    fields(actions, *(side for side, p in policies.items() if p in EXTERNAL))
    need(all(type(a) is list and len(a) == len(items) for a in actions.values()), "INCOMPLETE_ROUTES")
    rows = []
    for i, sample in enumerate(items):
        row = {side: _route(sample["case"], i + 1, policy, actions[side][i] if side in actions else None)
               for side, policy in policies.items()}
        a, b = row["left"]["grounded"], row["right"]["grounded"]
        change = ("pass" if b else "regressed") if a else ("fixed" if b else "unresolved")
        rows.append(row | {"kind": sample["kind"], "change": change})

    def totals(side):
        routes = [row[side] for row in rows]
        return {"grounded": sum(r["grounded"] for r in routes),
                "reads": sum(len(r["steps"]) for r in routes),
                "blocked": sum(r["assessment"] == "blocked" for r in routes),
                "unnecessary_hold": sum(r["assessment"] == "unnecessary_hold" for r in routes),
                "incomplete": sum(bool(r["missing"]) for r in routes)}

    summary = {name: sum(r["change"] == name for r in rows)
               for name in ("fixed", "regressed", "unresolved", "pass")}
    summary.update({side: totals(side) for side in policies})
    result = {"schema": REPORT, "suite": suite, "suite_sha256": digest(suite), **policies,
              "actions": actions, "rows": rows, "summary": summary,
              "passed": summary["right"]["grounded"] == len(items),
              "new_provider_requests": 0, "writes_authorized": False}
    need(len(canonical(result)) <= changes.LIMIT, "REPORT_SIZE")
    return result


def verify(report):
    need(type(report) is dict and report.get("schema") == REPORT, "REPORT_REQUIRED")
    checked = compare(report["suite"], report["left"], report["right"], actions=report["actions"])
    need(canonical(checked) == canonical(report), "REPORT_MISMATCH")
    return checked


def command(body):
    need(type(body) is dict, "INVALID_INPUT")
    if body.get("schema") == REPORT:
        return verify(body)
    if body.get("schema") == SUITE:
        return validate_suite(body)
    if body.get("regression") == "prepare":
        fields(body, "regression", "case")
        return prepare(body["case"])
    fields(body, "regression", "suite", "accepted_sha256", "left", "right")
    need(body["regression"] == "compare" and body["accepted_sha256"] == digest(body["suite"]),
         "CONFIRM_EXPECTATIONS")
    return compare(body["suite"], body["left"], body["right"])
