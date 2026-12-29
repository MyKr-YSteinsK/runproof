"""Bind the public question exchange to a single private read. The custodian owns all callbacks."""
from copy import deepcopy

if __package__:
    from . import clarify, pick_evidence
else:
    import clarify
    import pick_evidence

desk = pick_evidence.desk


def _catalog(catalog):
    desk.need(type(catalog) is dict and set(catalog) == {"session", "fields", "rows", "limit"}, "CATALOG")
    public = {"schema": clarify.SCHEMA, **deepcopy(catalog), "answers": []}
    clarify.validate_shape(public)
    return public


def _project(table, selected, context, version, decision):
    desk.need(type(context) is str and len(context) == 64
              and all(c in "0123456789abcdef" for c in context), "QUESTION_CONTEXT")
    session = desk.digest(desk.encode([version, table, context, decision]))[:32]
    if not selected:
        return {"session": session, "limit": 0, "fields": ["withheld"], "rows": [[None] for _ in table["rows"]]}
    desk.need(table["limit"] and all(name in table["fields"] for name in selected), "UNAVAILABLE_FIELD")
    indices = [table["fields"].index(name) for name in selected]
    return {"session": session, "limit": 1, "fields": selected,
            "rows": [[row[i] for i in indices] for row in table["rows"]]}


def one_question(catalog, field, context_sha256):
    """One fixed field, or none. Preserve the session format used by existing handoffs."""
    selected = [] if field is None else [field]
    return _project(_catalog(catalog), selected, context_sha256, "single/v1", field)


def question_range(catalog, permitted, context_sha256):
    """The host has confirmed which columns may be used for at most one question.

    Keep catalogue order to resolve ties. Bind even the hidden columns to the review.
    A proposal from a worker or a language model cannot establish this permission.
    """
    table = _catalog(catalog)
    desk.need(type(permitted) is list and len(permitted) <= len(table["fields"])
              and all(type(f) is str for f in permitted), "UNAVAILABLE_FIELD")
    selected = [f for f in table["fields"] if f in permitted]
    desk.need(len(selected) == len(permitted), "UNAVAILABLE_FIELD")
    return _project(table, selected, context_sha256, "range/v1", selected)


def start(scope, notes, catalog):
    """Bind a public table to one verified request without reading a candidate."""
    offered = pick_evidence.offer(*scope, notes)
    public = _catalog(catalog)
    desk.need(len(public["rows"]) == len(notes), "CATALOG")
    snapshot = desk.encode(catalog)
    # Do not reveal a request digest to the worker, or accept a reply from another offer
    # even if the caller reused a nonce for two identical tables.
    public["session"] = desk.digest(desk.encode([clarify.SCHEMA, catalog["session"], offered]))[:32]
    return offered, public, snapshot


def resolve(scope, notes, catalog, respond, fetch, *, chooser=clarify.decide):
    """Take an immutable snapshot before asking. Return bytes to the custodian only after a verified match.

    scope = (checked Register, raw request, owner, independent reference)
    catalog = {session, fields, rows, limit}. Supply a new session for each frozen inventory.
    The host must keep the order and the index-to-file mapping private and fixed.
    """
    offered, public, snapshot = start(scope, notes, catalog)
    steps, held = [], []

    def unchanged():
        desk.need(desk.encode(catalog) == snapshot and pick_evidence.offer(*scope, notes) == offered,
                  "CATALOG_CHANGED")

    while True:
        step = clarify.decide(public)
        if chooser is not clarify.decide:
            # A detached worker can reproduce this policy, but cannot extend its permissions.
            actual = chooser(deepcopy(public))
            desk.need(desk.encode(actual) == desk.encode(step), "CHOOSER_DISAGREEMENT")
        unchanged()
        steps.append(step)
        if step["action"] != "ask":
            break
        public["answers"].append(deepcopy(respond(deepcopy(step))))
        unchanged()

    def once(index):
        desk.need(not held and index == step["position"], "READ_LIMIT")
        held.append(fetch(index))
        unchanged()
        return held[0]

    proposal = {"question_sha256": desk.digest(desk.encode(offered)), "position": step["position"]}
    result = pick_evidence.pick(*scope, notes, proposal, once)
    desk.need(result["reads"] == len(held), "READ_LIMIT")
    return {"public": public, "steps": steps, "selection": result}, held[0] if result["status"] == "MATCH" else None
