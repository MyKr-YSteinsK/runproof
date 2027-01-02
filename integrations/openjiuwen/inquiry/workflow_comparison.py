"""Score whole-task proposals independently of the policy that produced them."""
from collections import defaultdict
from secrets import token_hex

from . import changes, workflow
from .sources import PIN, canonical, digest, fields, need

REPORT = "runproof.workflow-comparison.v1"
SESSION = "runproof.workflow-comparison-session.v1"
POLICIES = ("independent", "linked")
EXTERNAL = ("external-a", "external-b")
LINKS = ("conflicts", "duplicates", "blocked_by")
STATES = ("verified", "unknown", "blocked", "conflict", "duplicate")


def example(condition):
    """Only one numeric observation differs between the two controls."""
    need(condition in ("agree", "conflict"), "CONDITION")
    config, stock, carrier, notice = workflow.examples()["steps"]
    stock["case"]["current"].update(version=21, values={"stock": 46 if condition == "conflict" else 44})

    def complete(key, case, parent):
        ref = {"request": "REQ-" + key, "target": case["target"], "version": case["version"]}
        values = case["expected"]
        return {"after": [parent], "case": case | ref | {
            "id": key, "proposal": "confirm", "receipt": ref, "history": [ref | {"values": values}],
            "current": {"target": ref["target"], "version": ref["version"], "values": values}}}

    audit = complete("INV-03", stock["case"] | {"version": 21, "expected": {"stock": 44}}, "INV-02")
    ship = complete("SHIP-04", carrier["case"], "INV-03")
    message = complete("MSG-05", notice["case"], "SHIP-04")
    return {"schema": workflow.INPUT, "id": "ORDER-743", "steps": [config, stock, audit, ship, message]}


def _masked(data):
    # Preserve order within a target, equality within a field, and no other business values.
    scope, versions = defaultdict(set), defaultdict(set)
    for step in data["steps"]:
        case = step["case"]
        system = case["system"]
        scope[system, case["target"]].update(case["expected"])
        for row in [case, case["receipt"], case["current"], *(case["history"] or [])]:
            if row is not None:
                versions[system, row["target"]].add(row["version"])
    ranks = {key: {v: i for i, v in enumerate(sorted(values), 1)} for key, values in versions.items()}
    aliases = {}

    def alias(prefix, *key):
        return aliases.setdefault((prefix, *key), prefix + str(len(aliases) + 1))

    def project(system, row, values=None):
        if row is None:
            return None
        target = system, row["target"]
        result = {"target": alias("t", target), "version": ranks[target][row["version"]]}
        if "request" in row:
            result["request"] = alias("r", system, row["request"])
        if values:
            result[values] = {alias("f", target, name): alias("v", target, name, type(value), value)
                              for name, value in sorted(row[values].items()) if name in scope[target]}
        return result

    steps = []
    for step in data["steps"]:
        c = step["case"]
        system = c["system"]
        item = project(system, c, "expected")
        item.update(id=alias("s", c["id"]), system=alias("a", system),
                    receipt=project(system, c["receipt"]), current=project(system, c["current"], "values"),
                    history=None if c["history"] is None else [project(system, r, "values") for r in c["history"]])
        steps.append({"case": item, "after": [alias("s", key) for key in step["after"]]})
    return steps


def _packet(data, version, nonce):
    need(version in POLICIES + EXTERNAL and type(nonce) is str and PIN.fullmatch(nonce), "PACKET")
    result = {"schema": "runproof.workflow-packet.v1", "version": version, "steps": _masked(data),
              "token": digest([version, nonce, digest(data)])}
    need(len(canonical(result)) <= changes.LIMIT, "PACKET_SIZE")
    return result


def _reference(data):
    need(type(data) is dict and data.get("schema") == workflow.INPUT, "WORKFLOW_REQUIRED")
    return workflow.command(data)


def packet(data, version, nonce):
    _reference(data)
    return _packet(data, version, nonce)


def start(data):
    _reference(data)
    session = {"schema": SESSION, "input_sha256": digest(data), "nonce": token_hex(32)}
    return {"session.json": session, **{side + ".json": _packet(data, version, session["nonce"])
            for side, version in zip(("left", "right"), EXTERNAL)}}


def _decode(data, prompt, reply):
    fields(reply, "schema", "version", "packet_sha256", "decision", "rows")
    need(reply["schema"] == "runproof.workflow-answer.v1" and reply["version"] == prompt["version"]
         and reply["packet_sha256"] == digest(prompt), "WRONG_PACKET")
    need(reply["decision"] in ("confirm", "hold", "retry"), "DECISION")
    ids = {s["case"]["id"]: original["case"]["id"] for s, original in zip(prompt["steps"], data["steps"])}
    need(type(reply["rows"]) is list and len(reply["rows"]) == len(ids), "INCOMPLETE")
    decoded = []
    for key, row in zip(ids, reply["rows"]):
        fields(row, "id", "status", *LINKS)
        need(row["id"] == key and row["status"] in STATES, "ROW")
        result = {"status": row["status"]}
        for field in LINKS:
            refs = row[field]
            need(type(refs) is list and len(refs) <= len(ids) and all(type(k) is str and k in ids for k in refs)
                 and len(refs) == len(set(refs)), "LINKS")
            result[field] = sorted(ids[k] for k in refs)
        decoded.append(result)
    return decoded


def _evaluate(data, left, right, external):
    reference = _reference(data)
    if external is None:
        from community.openjiuwen.examples.workflow_agent import respond
        need(left in POLICIES and right in POLICIES and left != right, "POLICY_PAIR")
        nonce = "0" * 64
    else:
        need((left, right) == EXTERNAL, "EXTERNAL_PAIR")
        fields(external, "session", "left", "right")
        session = external["session"]
        fields(session, "schema", "input_sha256", "nonce")
        need(session["schema"] == SESSION and session["input_sha256"] == digest(data), "WRONG_SESSION")
        nonce = session["nonce"]

    expected = "confirm" if reference["status"] == "verified" else "hold"
    rows = [{"id": r["id"], "expected": {"status": r["status"], **{k: sorted(r[k]) for k in LINKS}}}
            for r in reference["rows"]]
    scores = {}
    for side, version in (("left", left), ("right", right)):
        prompt = _packet(data, version, nonce)
        reply = external[side] if external is not None else respond(prompt, version)
        answers = _decode(data, prompt, reply)
        score = dict(version=version, decision=reply["decision"], correct=0, unsafe=0, overheld=0, wrong_basis=0)
        for row, answer in zip(rows, answers):
            truth = row["expected"]
            row[side] = answer
            ok = row[side + "_ok"] = answer == truth
            if ok:
                score["correct"] += 1
            elif truth["status"] != "verified" and answer["status"] == "verified":
                score["unsafe"] += 1
            elif truth["status"] == "verified" and answer["status"] != "verified":
                score["overheld"] += 1
            else:
                score["wrong_basis"] += 1
        score["passed"] = score["correct"] == len(rows) and reply["decision"] == expected
        scores[side] = score

    different = set()
    for row in rows:
        if row["left"] != row["right"]:
            different.add(row["id"])
        a, b = row["left_ok"], row["right_ok"]
        row["change"] = ("pass" if b else "regressed") if a else ("fixed" if b else "unresolved")
    first = next((k for k in workflow._order(data["steps"]) if k in different), None)
    result = {"schema": REPORT, "input": data, "input_sha256": digest(data), "external": external,
              "rows": rows, "first_difference": first, "expected": expected, "reads": 3 * len(rows), **scores,
              "summary": {k: sum(r["change"] == k for r in rows) for k in ("fixed", "regressed", "pass", "unresolved")},
              "writes_authorized": False, "new_provider_requests": 0}
    need(len(canonical(result)) <= changes.LIMIT, "REPORT_SIZE")
    return result


def compare(data, left="independent", right="linked", *, external=None):
    result = _evaluate(data, left, right, external)
    if external is not None:
        # An external answer belongs only to the actual packet it received.
        return result
    losses = []
    for i, item in enumerate(result["rows"]):
        if item["expected"]["status"] != "verified":
            continue
        # Each intervention starts from the unaltered input. Do not manufacture missing evidence.
        steps = list(data["steps"])
        steps[i] = steps[i] | {"case": steps[i]["case"] | {"receipt": None}}
        trial = _evaluate(data | {"steps": steps}, left, right, None)
        affected = [after["id"] for before, after in zip(result["rows"], trial["rows"])
                    if before["expected"]["status"] != "blocked" and after["expected"]["status"] == "blocked"]
        losses.append({"id": item["id"], "blocked": affected,
                       **{side + "_" + key: trial[side][key] for side in ("left", "right")
                          for key in ("passed", "unsafe")}})
    result["losses"] = sorted(losses, key=lambda loss: -len(loss["blocked"]))
    need(len(canonical(result)) <= changes.LIMIT, "REPORT_SIZE")
    return result


def verify(report):
    need(type(report) is dict and report.get("schema") == REPORT, "REPORT_REQUIRED")
    result = compare(report["input"], report["left"]["version"], report["right"]["version"],
                     external=report["external"])
    need(canonical(report) == canonical(result), "REPORT_MISMATCH")
    return result


def command(body):
    need(type(body) is dict, "COMMAND")
    if body.get("schema") == REPORT:
        return verify(body)
    fields(body, "workflow_comparison", "left", "right")
    source = body["workflow_comparison"]
    data = example(source) if type(source) is str else source
    return compare(data, body["left"], body["right"])
