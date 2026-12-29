"""Bind one synthetic applicant conversation to one outstanding request for one original."""
from copy import deepcopy

from community.openjiuwen import ask_evidence, clarify, evidence
from . import clarification, clarify_agent, desk_question as single, desk_range as ranges, refund_consult as consult
from .sources import canonical, digest, need

VERSION = "runproof-refund-desk/v2"


def request(case, saved):
    waiting = saved["waiting"]
    owner = waiting["to"]
    origin, _ = case.pair(case.row(saved["route"]["turn"])["cell"])
    register = origin.register()
    book = evidence.Register.load(register, evidence.digest(register), [consult.ROLES[owner]])
    query = evidence.encode({"schema": evidence.REQUEST, "to": owner,
                             "sha256": [waiting["expected"]], "writes_authorized": False})
    return book, query, owner, waiting["reference"]


def pending(doc):
    entries = doc.get("clues")
    if entries and entries[-1]["after"] == len(doc["deliveries"]):
        return entries[-1]
    return None


def memory(doc):
    """Only confirmed answers from the other holder in this same investigation are eligible."""
    if not doc["waiting"] or pending(doc):
        return None
    for entry in doc.get("clues", []):
        if entry.get("one", {}).get("share") is False:
            continue
        if (entry["to"] != doc["waiting"]["to"] and entry["selection"]["status"] == "MATCH"
                and all(a["kind"] == "value" for a in entry["public"]["answers"])):
            return entry
    return None


def table(count, owner):
    # Each custodian keeps a different, fixed simulation. Never send the private order to the SDK.
    rotation = count // 2 if owner == "operator" else count - 1
    return clarification.layout(count, "available", rotation)


def applicant(case, doc):
    """A cue card for the person answering in this synthetic exercise. Never part of the public table."""
    rows, order = table(len(case.rows), doc["waiting"]["to"])
    return dict(zip(clarification.COLUMNS, rows[order.index(doc["route"]["turn"] - 1)], strict=True))


def choices(public, step):
    col = public["fields"].index(step["field"])
    return list(dict.fromkeys(public["rows"][i-1][col] for i in step["remaining"]))


def reply(public, step, kind, value):
    need(step["action"] == "ask" and (kind != "value" or value in [*choices(public, step), "other"]),
         "CLUE_VALUE")
    return clarify.reply(step, kind, value)


def summary(doc):
    """A compact, replayable explanation for the command line and multi-file review."""
    rows = []
    for entry in doc.get("clues", []):
        step = entry["steps"][-1]
        selection = entry["selection"]
        rows.append({"after": entry["after"], "to": entry["to"], "reuse": entry["reuse"],
                     "answers": entry["public"]["answers"], "field": step["field"],
                     "waiting_sha256": None if selection else step["question_sha256"],
                     "remaining": step["remaining"], "position": step["position"],
                     "questions": 0 if entry["reuse"] else sum(s["action"] == "ask" for s in entry["steps"]),
                     "reads": selection["reads"] if selection else 0,
                     "status": selection["status"] if selection else "ASKING", "reason": step["reason"]})
        if "one" in entry:
            rows[-1]["one"] = deepcopy(entry["one"])
    return rows


def original(case, doc, number):
    """Read one position in the checked snapshot. Constructing the case itself is a separate operation."""
    selected = case.row(number)
    if doc["waiting"]["to"] == "initiator":
        origin, _ = case.pair(case.row(doc["route"]["turn"])["cell"])
        return canonical(origin.directory.packets[number])
    raw = case.events[selected["cell"]]
    need(evidence.digest(raw) == selected["events_sha256"], "EVENT_CHANGED")
    return raw


def options(case, doc):
    """Compare the same table before contact. Never examine the private target."""
    rows, _ = table(len(case.rows), doc["waiting"]["to"])
    return {"cards": single.menu(), **ranges.menu(rows)}


def exchange(case, before, answers, engines, reuse, channel=None, *, one=None):
    """Recompute all prefixes, execute only the new decision, and withhold mismatching bytes."""
    need(before["waiting"] and not pending(before), "NO_CLUE_REQUEST")
    scope = request(case, before)
    owner, reference = scope[2:]
    count = len(case.rows)
    rows, order = table(count, owner)
    pin = digest(before)
    catalog = {"fields": list(clarification.COLUMNS), "rows": rows, "limit": 2,
               "session": digest([VERSION, pin, reference])[:32]}
    previous = before.get("clues", [])
    source = memory(before) if reuse else None
    if one is not None:
        need(not previous and not reuse, "ONE_QUESTION_ONLY")
    elif previous and "one" in previous[0]:
        need(source and "one" in source, "ONE_QUESTION_ONLY")
        one = source["one"]
    if type(one) is dict and one.get("use") == "range":
        origin = table(count, source["to"])[0] if source else rows
        one = ranges.check(origin, one)
        # A second holder may get the verified answer, never a second choice of questions.
        permitted = [one["field"]] if source else one["allowed"]
        catalog = ask_evidence.question_range(catalog, permitted, digest(one))
    elif one is not None:
        one = single.check(one)
        field = None if one["field"] == "none" else one["field"]
        catalog = ask_evidence.one_question(catalog, field, digest(one))
    notes = ["export.json"] * count
    _, public, _ = ask_evidence.start(scope, notes, catalog)

    need(type(reuse) is bool and type(answers) is list and len(answers) <= catalog["limit"], "CLUE_INPUT")
    need(type(engines) is list and len(engines) == (1 if reuse else len(answers) + 1)
         and all(e in ("python", "openjiuwen") for e in engines), "CLUE_ENGINES")
    if reuse:
        need(source and not answers, "NO_CLUE_MEMORY")
        known = {a["field"]: a["value"] for a in source["public"]["answers"]}

    steps, calls = [], []
    while True:
        step = clarify.decide(public)
        steps.append(step)
        index = len(public["answers"])
        if reuse and step["action"] == "ask":
            need(step["field"] in known, "INCOMPLETE_MEMORY")
            public["answers"].append(reply(public, step, "value", known[step["field"]]))
            continue
        frame = clarify_agent.frame(public, step)
        if engines[len(calls)] == "openjiuwen":
            calls.append(frame["tools"])
        else:
            calls.append([])
        if reuse or index == len(answers):
            break
        answer = answers[index]
        bound = reply(public, step, answer["kind"], answer["value"])
        need(canonical(answer) == canonical(bound), "STALE_CLUE")
        public["answers"].append(bound)
    if one and one["use"] == "range" and not reuse:
        need((steps[0]["field"] or "none") == one["field"] and steps[0]["reason"] == one["reason"],
             "QUESTION_CHANGED")
    if channel:
        need(engines[-1] == "openjiuwen", "CLUE_ENGINE")
        channel.send({"op": "clarification_step", "catalog": deepcopy(public)})
        need(canonical(channel.get()) == canonical(frame), "CLUE_AGENT")

    selection, raw = None, None
    if step["action"] != "ask":
        # Reuse the independent one-file tool. It binds the original request again before opening.
        responses = iter(public["answers"])

        def fetch(position):
            need(position == step["position"], "CLUE_POSITION")
            return original(case, before, order[position-1] + 1)

        result, raw = ask_evidence.resolve(scope, notes, catalog, lambda _: next(responses), fetch)
        need(canonical([public, steps]) == canonical([result["public"], result["steps"]]), "CLUE_TABLE")
        selection = result["selection"]
        need((raw is not None) == (selection["status"] == "MATCH"), "CLUE_SELECTION")
        if raw is not None:
            need(evidence.digest(raw) == selection["matched_sha256"] == before["waiting"]["expected"],
                 "WRONG_ORIGINAL")
    entry = {"after": len(before["deliveries"]), "before_sha256": pin, "to": owner, "reference": reference,
             "reuse": reuse, "source_sha256": digest(source) if source else None,
             "public": public, "steps": steps, "engines": engines, "dispatches": calls, "selection": selection}
    if one:
        entry["one"] = one
    return entry, raw
