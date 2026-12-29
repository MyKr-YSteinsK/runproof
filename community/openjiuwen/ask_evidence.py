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
    clarify.decide(public)
    return public


def one_question(catalog, field, context_sha256):
    """Restrict an existing offer to one answerable field. None means no question.

    Bind the whole original table and the caller's reviewed decision, even when two
    decisions project to identical rows. Only the projected table goes to the worker.
    """
    table = _catalog(catalog)
    desk.need(type(context_sha256) is str and len(context_sha256) == 64
              and all(c in "0123456789abcdef" for c in context_sha256), "QUESTION_CONTEXT")
    session = desk.digest(desk.encode(["single/v1", table, context_sha256, field]))[:32]
    if field is None:
        return {"session": session, "limit": 0, "fields": ["withheld"], "rows": [[None] for _ in table["rows"]]}
    desk.need(table["limit"] and field in table["fields"], "UNAVAILABLE_FIELD")
    index = table["fields"].index(field)
    return {"session": session, "limit": 1, "fields": [field], "rows": [[r[index]] for r in table["rows"]]}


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
