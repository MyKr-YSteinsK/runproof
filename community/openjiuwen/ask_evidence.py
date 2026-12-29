"""Bind the public question exchange to a single private read. The custodian owns all callbacks."""
from copy import deepcopy

if __package__:
    from . import clarify, pick_evidence
else:
    import clarify
    import pick_evidence

desk = pick_evidence.desk


def start(scope, notes, catalog):
    """Bind a public table to one verified request without reading a candidate."""
    offered = pick_evidence.offer(*scope, notes)
    desk.need(type(catalog) is dict and set(catalog) == {"session", "fields", "rows", "limit"}
              and type(catalog["rows"]) is list and len(catalog["rows"]) == len(notes), "CATALOG")
    public = {"schema": clarify.SCHEMA, **deepcopy(catalog), "answers": []}
    clarify.decide(public)  # Validate the original nonce and the bounded table before binding.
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
