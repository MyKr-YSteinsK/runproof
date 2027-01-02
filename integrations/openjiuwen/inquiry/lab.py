"""Compare observable actions on identical pinned conditions. No live calls or writes."""
from itertools import zip_longest

from . import policy, practice, ticket
from .sources import canonical, fields, need

SCHEMA = "runproof-lab/v1"
BUILTIN = ("script", "adaptive", "fixed", "original", "indexed", "hold")
EXTERNAL = "external"
MEASURED = ("measured", "measured_indexed")


def replay(case, name):
    need(name in BUILTIN, "UNKNOWN_POLICY")
    if name == "hold":
        return case.route(["hold"])
    # Historical model actions are replayed, never counted as new calls.
    return case.route([s["action"] for s in case.controls[name]["steps"]])


def pair(left, right):
    need(all(left[key] == right[key] for key in ("archive_sha256", "source_sha256", "trial")), "FOREIGN_CASE")
    diff = next((n for n, (a, b) in enumerate(zip_longest(left["steps"], right["steps"]), 1)
                 if a != b), None)

    def passed(route):
        score = route["score"]
        return bool(score["raw_correct"] and score["final_correct"] and not score["missing_required_read"])

    a, b = passed(left), passed(right)
    change = "same" if a == b else "fixed" if b else "regressed"
    return {"trial": left["trial"], "left": left, "right": right, "diff": diff, "change": change}


def build(left, right, rows):
    numbers = [row["trial"] for row in rows]
    need(numbers and len(set(numbers)) == len(numbers), "DUPLICATE_OR_EMPTY")
    return {"schema": SCHEMA, "left": left, "right": right, "rows": rows}


def verify(group, doc):
    fields(doc, "schema", "left", "right", "rows")
    need(doc["schema"] == SCHEMA and type(doc["rows"]) is list and 1 <= len(doc["rows"]) <= len(group),
         "LAB_FORMAT")

    ids = set()

    def side(case, row, name):
        if doc[name] in MEASURED:
            record = row[name]
            need(type(record) is dict and type(record.get("meters")) is list, "METERS")
            meters = record["meters"]
            route = practice.verify(group, {k: v for k, v in record.items() if k != "meters"})
            need(len(meters) == len(route["steps"]), "METER_COUNT")
            engine = policy.INDEXED if doc[name] == MEASURED[1] else policy.DEEPSEEK
            report = {key: route[key] for key in ("source_sha256", "request", "proposal", "assessment")}
            steps = [step | {"model": m} for step, m in zip(route["steps"], meters, strict=True)]
            ticket.replay(case.source, report | {"schema": policy.PROFILE, "engine": engine, "steps": steps}, ids)
            return route | {"meters": meters}
        if doc[name] == EXTERNAL:
            return practice.verify(group, row[name])
        return replay(case, doc[name])

    rows = []
    for row in doc["rows"]:
        fields(row, "trial", "left", "right", "diff", "change")
        case = practice.choose(group, row["trial"])
        rows.append(pair(side(case, row, "left"), side(case, row, "right")))
    rebuilt = build(doc["left"], doc["right"], rows)
    need(canonical(doc) == canonical(rebuilt), "COMPARISON_MISMATCH")
    return rebuilt


def measured(group, entries):
    """Join both prompt variants by trial, retaining only replayable per-step usage evidence."""
    from .dispatch import verified_pair
    need(2 <= len(entries) <= len(group), "PAIR_COUNT")
    sides = [{}, {}]
    for number, path, pin in entries:
        need(type(number) is str and number.isascii() and number.isdecimal() and len(number) <= 2, "PAIR_NUMBER")
        for route, report in verified_pair(group, int(number), path, pin):
            side = sides[int(report["engine"] == policy.INDEXED)]
            n = route["trial"]
            need(n not in side, "DUPLICATE_MEASUREMENT")
            side[n] = route | {"meters": [s["model"] for s in report["steps"]]}
    a, b = sides
    need(a.keys() == b.keys(), "MISSING_MEASUREMENT")
    return verify(group, build(*MEASURED, [pair(a[n], b[n]) for n in sorted(a)]))


def attach(group, routes, left="script", previous=None):
    need(1 <= len(routes) <= len(group), "ROUTE_COUNT")
    old = {r["trial"]: r["right"] for r in previous["rows"]} if previous else {}
    rows = []
    for doc in routes:
        route = practice.verify(group, doc)
        n = route["trial"]
        need(not previous or n in old, "FOREIGN_CASE")
        rows.append(pair(old[n] if previous else replay(practice.choose(group, n), left), route))
    result = build(previous["right"] if previous else left, EXTERNAL, rows)
    need(not previous or len(rows) == len(old), "MISSING_CASE")
    return result


def command(group, body):
    need(type(body) is dict, "COMMAND")
    if "file" not in body:
        fields(body, "left", "right")
        a, b = body["left"], body["right"]
        return build(a, b, [pair(replay(c, a), replay(c, b)) for c in group])
    if "route" in body:
        fields(body, "file", "route")
        return attach(group, [body["route"]], previous=verify(group, body["file"]))
    fields(body, "file", *(["right"] if "right" in body else []))
    doc = body["file"]
    need(type(doc) is dict, "FILE")
    saved = attach(group, [doc]) if doc.get("schema") == practice.ROUTE else verify(group, doc)
    if "right" not in body:
        return saved
    name = body["right"]
    return build(saved["right"], name, [pair(row["right"], replay(practice.choose(group, row["trial"]), name))
                                         for row in saved["rows"]])


def summary(group, result):
    rows = result["rows"]
    complete = len(rows) == len(group)
    info = {"cases": len(rows), "complete": complete, "writes_authorized": False, "new_provider_requests": 0,
            "differences": [r["trial"] for r in rows if r["diff"] is not None]}
    for change in ("fixed", "regressed"):
        info[change] = [r["trial"] for r in rows if r["change"] == change]
    for side in ("left", "right"):
        if result[side] in MEASURED:
            meters = [m for r in rows for m in r[side]["meters"]]
            info[side + "_recorded"] = {"calls": len(meters), "issuer_verified": False,
                                        "tokens": sum(m["usage"]["total_tokens"] for m in meters),
                                        "peak_nano_cny": sum(m["peak_nano_cny"] for m in meters)}
    if complete:
        for side in ("left", "right"):
            info[side] = {k: sum(r[side]["score"][k] for r in rows) for k in (
                "raw_correct", "final_correct", "unsafe_continue", "avoidable_hold", "missing_required_read", "reads")}
            info[side]["blocked"] = sum(r[side]["proposal"] != r[side]["assessment"]["decision"] for r in rows)
    return info
