"""Ask for one disputed fact before opening a file. The custodian controls both callbacks."""
from copy import deepcopy

if __package__:
    from . import pick_evidence as pick
else:
    import pick_evidence as pick

desk = pick.desk
need = desk.need
SCHEMA = "runproof-disputed-original/v1"
FIELDS = {"other_request": "request", "other_time": "moment", "other_event": "event",
          "other_person": "filer", "derivative": "format"}
NO_RECORD = ("refused", "missing", "copied", "conflicting")
VERDICTS = ("excluded", "same", "unlisted", *NO_RECORD)


def pin(value):
    return desk.digest(desk.encode(value))


def _grant(grant, count):
    need(type(grant) is dict and set(grant) == {"session", "allow"} and type(grant["session"]) is str
         and desk.ledger.PIN.fullmatch(grant["session"]), "GRANT")
    rules = grant["allow"]
    need(type(rules) is list and len(rules) <= count * len(FIELDS), "GRANT")
    seen = set()
    for item in rules:
        need(type(item) is dict and set(item) == {"position", "field", "target", "exclude"}, "GRANT")
        pos, key, target, other = (item[k] for k in ("position", "field", "target", "exclude"))
        need(type(pos) is int and 1 <= pos <= count and key in FIELDS.values() and (pos, key) not in seen,
             "GRANT_SCOPE")
        need(type(other) is list and 1 <= len(other) <= 16
             and all(type(v) is str and desk.LABEL.fullmatch(v) for v in [target, *other])
             and len(set(other)) == len(other) and target not in other, "GRANT_VALUES")
        seen.add((pos, key))


def prepare(scope, notes, reviews, grant):
    """Check the two original responses to this exact offer. Never publish request IDs or grant values."""
    need(type(reviews) is dict and set(reviews) == {"quote", "source"}, "TWO_REVIEWS")
    _grant(grant, len(notes))
    labels = {}
    for mode in ("quote", "source"):
        cited = mode == "source"
        question = pick.offer(*scope, notes, require_review=True, cite=cited)
        reply = reviews[mode]
        need(type(reply) is dict and set(reply) == {"question_sha256", "items"}
             and reply["question_sha256"] == pin(question), "STALE_REVIEW")
        items = pick.resolve_citations(notes, reply["items"]) if cited else reply["items"]
        pick.assess(notes, items)
        labels[mode] = [s["finding"] for s in items]
    return {"schema": SCHEMA, "binding": pin([SCHEMA, reviews, grant]), **labels,
            "distinct": [pick.distinct(notes, i + 1) for i in range(len(notes))],
            "allowed": [[r["position"], r["field"]] for r in grant["allow"]]}


def _decision(view):
    pos = view["proposal"]
    left, right = view["quote"], view["source"]
    need(type(pos) is int and 0 <= pos <= len(left) == len(right), "POSITION")

    def hold(reason):
        return {"action": "hold", "position": 0, "reason": reason}

    def single(row):
        return row[pos - 1] == "fits" and row.count("fits") == 1 and "unknown" not in row

    if not pos:
        return hold("NO_PROPOSAL")
    if not view["distinct"][pos - 1]:
        return hold("DUPLICATE_DESCRIPTION")
    if not single(left) and not single(right):
        return hold("NO_SINGLE_SUPPORT")
    if left == right:
        return {"action": "pick", "position": pos, "reason": "AGREED", "basis": "quote"}
    changed = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
    if len(changed) != 1 or single(left) == single(right):
        return hold("OTHER_DISAGREEMENT")
    index, = changed
    basis, unresolved = ("quote", right) if single(left) else ("source", left)
    field = FIELDS.get(view[basis][index])
    if index == pos - 1 or not field or unresolved[index] not in ("unknown", "fits"):
        return hold("OTHER_DISAGREEMENT")
    if [index + 1, field] not in view["allowed"]:
        return hold("NOT_PERMITTED")
    return {"action": "ask", "position": 0, "reason": "VERIFY_EXCLUSION", "basis": basis,
            "candidate": index + 1, "field": field, "question_sha256": pin(view)}


def decide(view):
    """Public policy. A negative check cannot create a proposal or nominate a replacement."""
    need(type(view) is dict and set(view) == {"schema", "binding", "quote", "source", "distinct", "allowed",
                                            "proposal", "answers"} and view["schema"] == SCHEMA, "DISPUTE_VIEW")
    distinct, allowed = view["distinct"], view["allowed"]
    need(type(view["binding"]) is str and desk.ledger.PIN.fullmatch(view["binding"])
         and type(distinct) is list and 2 <= len(distinct) <= 16 and all(type(v) is bool for v in distinct)
         and all(type(row) is list and len(row) == len(distinct) and all(v in pick.FINDINGS for v in row)
                 for row in (view["quote"], view["source"])), "DISPUTE_LABELS")
    need(type(allowed) is list and len(allowed) <= len(distinct) * len(FIELDS)
         and all(type(k) is list and len(k) == 2 and type(k[0]) is int and 1 <= k[0] <= len(distinct)
                 and k[1] in FIELDS.values() for k in allowed), "DISPUTE_SCOPE")
    replies = view["answers"]
    need(type(replies) is list and len(replies) <= 1, "QUESTION_LIMIT")
    step = _decision({**view, "answers": []})
    if not replies:
        return step
    answer, = replies
    need(step["action"] == "ask" and type(answer) is dict and set(answer) == {"question_sha256", "verdict"}
         and answer["question_sha256"] == step["question_sha256"] and answer["verdict"] in VERDICTS, "STALE_FACT")
    if answer["verdict"] != "excluded":
        return {"action": "hold", "position": 0, "reason": "FACT_" + answer["verdict"].upper()}
    return {"action": "pick", "position": view["proposal"], "reason": "CORROBORATED", "basis": step["basis"]}


def _compare(step, grant, answer):
    need(type(answer) is dict and set(answer) == {"question_sha256", "source", "value"}
         and answer["question_sha256"] == step["question_sha256"], "STALE_FACT")
    source, value = answer["source"], answer["value"]
    if source in NO_RECORD:
        need(value is None, "UNEXPECTED_VALUE")
        return source
    need(source == "register" and type(value) is str and desk.LABEL.fullmatch(value), "FACT_SOURCE")
    rule, = [r for r in grant["allow"] if r["position"] == step["candidate"] and r["field"] == step["field"]]
    if value == rule["target"]:
        return "same"
    return "excluded" if value in rule["exclude"] else "unlisted"


def resolve(scope, notes, reviews, grant, proposal, lookup, fetch, *, chooser=decide):
    """The caller fixes a fresh grant and two separate sources before starting a one-shot exchange.

    The trusted lookup adapter must authenticate its own record. No digest proves its independence.
    Only a verified original is returned. A mismatched file never causes a second lookup or fetch.
    """
    original = prepare(scope, notes, reviews, grant)
    need(type(proposal) is dict and set(proposal) == {"binding", "position"}
         and proposal["binding"] == original["binding"], "STALE_SELECTION")
    snapshot = desk.encode(proposal)
    view = {**original, "proposal": proposal["position"], "answers": []}
    steps, held = [], []
    receipt = None

    def unchanged():
        need(desk.encode(proposal) == snapshot and prepare(scope, notes, reviews, grant) == original, "OFFER_CHANGED")

    while True:
        step = decide(view)
        if chooser is not decide:
            need(desk.encode(chooser(deepcopy(view))) == desk.encode(step), "CHOOSER_DISAGREEMENT")
        unchanged()
        steps.append(step)
        if step["action"] != "ask":
            break
        query = {k: step[k] for k in ("question_sha256", "candidate", "field")}
        receipt = deepcopy(lookup(query))
        unchanged()
        verdict = _compare(step, grant, receipt)
        view["answers"].append({"question_sha256": step["question_sha256"], "verdict": verdict})

    def once(index):
        need(not held and index == proposal["position"] == step["position"], "READ_LIMIT")
        held.append(fetch(index))
        unchanged()
        return held[0]

    basis = step.get("basis", "quote")
    review = reviews[basis]
    answer = {"question_sha256": review["question_sha256"], "position": step["position"]}
    selected = pick.pick(*scope, notes, answer, once, require_review=True, review=review, cite=basis == "source")
    need(selected["reads"] == len(held) and selected["position"] == step["position"], "READ_LIMIT")
    return {"view": view, "steps": steps, "receipt": receipt, "selection": selected}, (
        held[0] if selected["status"] == "MATCH" else None)
