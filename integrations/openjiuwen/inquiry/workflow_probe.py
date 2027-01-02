"""Bounded current-state investigations. Only the host sees the whole workflow."""
from collections import defaultdict
from itertools import combinations

from . import changes, workflow, workflow_comparison, workflow_mcp
from .sources import canonical, digest, fields, need

REPORT = "runproof.workflow-probe.v1"
EXAMPLES = ("conflict", "agree", "hidden_agree", "hidden_conflict")


def example(name):
    need(name in EXAMPLES, "EXAMPLE")
    data = workflow_comparison.example("conflict" if name == "conflict" else "agree")
    if name.startswith("hidden_"):
        before, after = (s["case"] for s in data["steps"][1:3])
        # The first request asks only for stock. Its snapshot also carries a
        # reservation count required by the second request, outside the first view.
        before["current"]["values"]["reserved"] = 3 if name == "hidden_conflict" else 2
        for values in (after["expected"], after["current"]["values"], after["history"][0]["values"]):
            values["reserved"] = 2
    return data


def _gaps(intents):
    return [(i, j) for i, j in combinations(range(len(intents)), 2)
            if intents[i]["target"] == intents[j]["target"]
            and intents[i]["values"].keys() != intents[j]["values"].keys()]


def _host(checked):
    cases = [s["case"] for s in checked["input"]["steps"]]
    scope = defaultdict(set)
    for c in cases:
        scope[c["system"], c["target"]].update(c["expected"])
    conflicts = []
    # Distinguish contradictory current snapshots from a conflict involving history.
    for a, b in combinations(cases, 2):
        x, y = a["current"], b["current"]
        if (x is None or y is None or a["system"] != b["system"]
                or (x["target"], x["version"]) != (y["target"], y["version"])):
            continue
        common = scope[a["system"], x["target"]] & x["values"].keys() & y["values"].keys()
        if any(canonical(x["values"][k]) != canonical(y["values"][k]) for k in common):
            conflicts.append([a["id"], b["id"]])
    intents, _ = workflow_mcp.probe_view(checked["input"])
    return dict(decision="confirm" if checked["status"] == "verified" else "hold",
                pending=checked["priority"], conflicts=[r["id"] for r in checked["rows"] if r["conflicts"]],
                current_conflicts=conflicts, hidden_pairs=[[cases[i]["id"], cases[j]["id"]] for i, j in _gaps(intents)])


def _shared(a, b):
    if a is None or b is None or a["target"] != b["target"]:
        return set()
    return {k for k in a["values"].keys() & b["values"].keys()
            if a["values"][k] is not None and b["values"][k] is not None}


def _next(intents, seen, linked):
    remaining = [i for i in range(len(intents)) if i not in seen]
    if not linked:
        return remaining[0]

    def priority(i):
        # Prefer completing an observed comparison over starting a new one.
        # A missing first read makes that partner less useful on the next turn.
        return (sum(bool(_shared(intents[i], row)) for row in seen.values()),
                sum(bool(_shared(intents[i], intents[j])) for j in remaining if i != j))

    return max(remaining, key=priority)


def investigate(data, limit, *, linked=True, select=None):
    """Collect masked observations one at a time. Selectors never receive host findings."""
    intents, read = workflow_mcp.probe_view(data)
    ids = [s["case"]["id"] for s in data["steps"]]
    seen, rows, pair = {}, [], []
    missing = False
    while True:
        if select is not None:
            # Fixed two-read model trial. A claim requires two observed snapshots.
            action = select(intents, seen, limit)
            if action == "conflict":
                stop = "conflict" if pair else "unsupported"
                break
            if action in ("handoff", "invalid"):
                stop = action
                break
            need(type(action) is int and 0 <= action < len(ids) and action not in seen
                 and len(seen) < limit, "PROBE_ACTION")
            index = action
        elif pair:
            stop = "conflict"
            break
        elif len(seen) >= min(limit, len(ids)):
            if missing:
                stop = "missing"
            elif any(i in seen and j in seen for i, j in _gaps(intents)):
                stop = "blind"
            else:
                stop = "complete" if len(seen) == len(ids) else "limit"
            break
        else:
            index = _next(intents, seen, linked)
        obs = read(index)
        matched = []
        if obs is None or obs["target"] != intents[index]["target"] or None in obs["values"].values():
            missing = True
        if obs is not None and obs["target"] == intents[index]["target"]:
            for prior, other in seen.items():
                common = _shared(obs, other)
                if not common or obs["version"] != other["version"] or other["target"] != intents[prior]["target"]:
                    continue
                matched.append(ids[prior])
                if not pair and any(obs["values"][k] != other["values"][k] for k in common):
                    pair = [ids[prior], ids[index]]
        seen[index] = obs
        rows.append(dict(id=ids[index], matched=matched, available=obs is not None))
    return dict(reads=rows, calls=1 + len(ids) + len(rows), stop=stop, pair=pair if stop == "conflict" else [])


def command(body):
    from .workflow_probe_trial import recorded

    need(type(body) is dict, "COMMAND")
    verify = body.get("schema") == REPORT
    if not verify:
        fields(body, "workflow_probe", "limit")
    limit = body["limit"]
    need(type(limit) is int and 1 <= limit <= 32, "PROBE_LIMIT")
    source = body["input" if verify else "workflow_probe"]
    data = example(source) if type(source) is str and not verify else source
    need(type(data) is dict and data.get("schema") == workflow.INPUT, "WORKFLOW_REQUIRED")
    checked = workflow.command(data)
    report = dict(schema=REPORT, input=data, input_sha256=checked["input_sha256"], limit=limit,
                  setup_calls=1 + len(data["steps"]), fixed=investigate(data, limit, linked=False),
                  linked=investigate(data, limit), model=recorded(data, limit), host=_host(checked),
                  writes_authorized=False, new_provider_requests=0)
    need(len(canonical(report)) <= changes.LIMIT, "REPORT_SIZE")
    if verify:
        need(canonical(report) == canonical(body), "REPORT_MISMATCH")
    return report
