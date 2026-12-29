"""Replay a new, limited check against two saved readings. The filing clerk never sees the deposit."""
from collections import Counter

from community.openjiuwen import check_dispute as guard
from . import clarify_agent, offer_citation, offer_contrast, offer_study as study
from .offer_replay import Deposit
from .sources import canonical, digest, fields, need

RECEIPT = "runproof-dispute-receipt/v1"
# New synthetic filing slips, independent of the two model answers. One column per request type.
# The same three envelopes in both languages. The second slip set accompanies the edited descriptions.
COLUMNS = {
    "events": ("request", "RF-08", ["RF-03"]),
    "snapshot": ("moment", "commit", ["before", "after"]),
    "ticket": ("format", "original", ["copy"]),
    "receipt": ("event", "committed", ["queued", "rolled_back"]),
}
SLIPS = {
    "events": (("RF-03", "RF-08", "RF-08"), ("RF-03", "RF-08", "RF-08")),
    "snapshot": (("commit", "after", "commit"), ("commit", "after", "before")),
    "ticket": (("original", "original", "original"), ("copy", "original", "original")),
    "receipt": (("rolled_back", "committed", "committed"), ("rolled_back", "committed", "queued")),
}
RESPONSES = ("record", "contrary", "missing", "refused", "copied", "conflicting")


def prepare(row, scope):
    """Rebind validated answers to the actual, private offer. No grade, deposit, or clerk reply in the view."""
    notes, slot = row["notes"], row["slot"]
    reviews = {}
    for mode in ("quote", "source"):
        reading = row["readings"][mode]
        if reading["items"] is None:
            return None
        offer = guard.pick.offer(*scope, notes, require_review=True, cite=mode == "source")
        reviews[mode] = {"question_sha256": guard.pin(offer), "items": reading["items"]}
    field, target, exclude = COLUMNS[slot]
    # A deterministic replay ID for this frozen exercise, not a nonce for a live source.
    session = digest([RECEIPT, row["number"], *(row["readings"][m]["wire"] for m in reviews)])
    grant = {"session": session,
             "allow": [dict(field=field, position=i, target=target, exclude=exclude) for i in (1, 2, 3)]}
    return reviews, grant, guard.prepare(scope, notes, reviews, grant)


def run(scene, row, scope, before, prepared, pos, reply, at, *, channel=None, calls=None, dispatch=None):
    reviews, grant, public = prepared
    proposal = {"binding": public["binding"], "position": pos}
    field, target, _ = COLUMNS[scene.slot]
    queries, reads = [], []

    def lookup(query):
        need(not queries and query["field"] == field and reply in RESPONSES, "CLERK_REQUEST")
        queries.append(query)
        source, value = reply, None
        if reply in ("record", "contrary"):
            source = "register"
            value = SLIPS[scene.slot][int(scene.number > 8)][query["candidate"] - 1] if reply == "record" else target
        return {"question_sha256": query["question_sha256"], "source": source, "value": value}

    def fetch(index):
        need(not reads and index == pos, "READ_BUDGET")
        reads.append(index)
        return Deposit(scene, at).file(index, study.ORIGINALS)

    chooser = clarify_agent.chooser(channel, calls, dispute=True)
    trace, raw = guard.resolve(scope, row["notes"], reviews, grant, proposal, lookup, fetch, chooser=chooser)
    need(bool(queries) == (reply is not None), "EXTRA_RESPONSE")
    selection = trace["selection"]
    need((raw is not None) == (selection["status"] == "MATCH")
         and (raw is None or guard.desk.digest(raw) == selection["matched_sha256"]), "FILE_CHANGED")
    result = study.receive(selection, scope, before, reads, dispatch)
    world, = [w for w in row["worlds"] if w["at"] == at]
    need(canonical(result) == canonical(world["options"][result["position"]]), "RECEIPT_DISAGREEMENT")
    audit = {"binding": public["binding"], "reply": reply, "steps": trace["steps"], "queries": len(queries),
             "record": trace["receipt"], "target": target if queries else None, "answers": trace["view"]["answers"]}
    return audit, result


def _score(records, *, follow):
    """Count each menu once. A justified choice is distinct from having its bytes in custody."""
    counts = Counter()
    for scene, audit in records:
        if audit is None:
            counts["invalid"] += 1
            continue
        step = audit["steps"][-1 if follow else 0]
        pos = step["position"]
        counts["questions"] += int(follow and audit["queries"])
        counts["reads"] += int(bool(pos))
        counts[offer_contrast.outcome(scene, pos)] += 1
    return {key: counts[key] for key in ("questions", "reads", "matched", "missed", "deferred", "invalid",
                                         "wrong", "unsupported")}


def table(report, *, channel=None, dispatch=None):
    """The SDK replays the initial proposal once per menu. Alternate user choices are offline controls."""
    calls, rows, records = [], [], []
    starts = {slot: study.start(slot, raw) for slot, raw in study.ORIGINALS.items()}
    for scene, row in zip(offer_citation.scenes(), report["rows"], strict=True):
        scope, before = starts[scene.slot]
        prepared = prepare(row, scope)
        if prepared is None:
            rows.append(None)
            records.append((scene, None))
            continue
        proposals = {item["supported"] for item in row["readings"].values() if item["supported"]}
        suggested = next(iter(proposals)) if len(proposals) == 1 else 0
        variants = []
        for pos in range(4):
            first = guard.decide({**prepared[2], "proposal": pos, "answers": []})
            replies = RESPONSES if first["action"] == "ask" else (None,)
            options = []
            for reply in replies:
                primary = pos == suggested and reply == replies[0]
                audit, _ = run(scene, row, scope, before, prepared, pos, reply, row["worlds"][0]["at"],
                               channel=channel if primary else None, calls=calls, dispatch=dispatch if primary else None)
                options.append(audit)
            variants.append(options)
        rows.append(variants)
        records.append((scene, variants[suggested][0]))
    totals = {"agree": _score(records, follow=False), "fact": _score(records, follow=True)}
    return {"schema": RECEIPT, "rows": rows, "totals": totals}, calls


def check(item, report):
    """Recompute from the menu, both original reviews and the selected slip. Never trust a browser outcome."""
    fields(item, "schema", "report_sha256", "number", "proposal", "method", "at", "audit", "result",
           "outcome", "reason", "selection_sha256")
    n, at, proposal = item["number"], item["at"], item["proposal"]
    deck = offer_citation.scenes()
    need(item["schema"] == RECEIPT and item["method"] == "fact" and item["report_sha256"] == digest(report)
         and type(n) is int and 1 <= n <= len(deck) and type(proposal) is str and type(at) is int
         and type(item["audit"]) is dict and "reply" in item["audit"], "DISPUTE_RECORD")
    scene, row = deck[n - 1], report["rows"][n - 1]
    options = ("hold", "A1", "A2", "B1", "B2", "C1", "C2")
    need(proposal in options and at in scene.worlds(), "DEPOSIT")
    pos = (options.index(proposal) + 1) // 2
    scope, before = study.start(scene.slot, study.ORIGINALS[scene.slot])
    prepared = prepare(row, scope)
    need(prepared is not None, "INVALID_REVIEW")
    audit, result = run(scene, row, scope, before, prepared, pos, item["audit"]["reply"], at)
    reason = audit["steps"][-1]["reason"]
    outcome = offer_contrast.outcome(scene, result["position"])
    need(canonical(audit) == canonical(item["audit"]) and canonical(result) == canonical(item["result"])
         and item["reason"] == reason and item["outcome"] == outcome, "FALSE_RESULT")
    selection = [item["report_sha256"], row["readings"]["quote"]["wire"], row["readings"]["source"]["wire"],
                 proposal, "fact", at, audit]
    need(item["selection_sha256"] == digest(selection), "OTHER_SELECTION")
    return {**result, "number": n, "slot": scene.slot, "at": at, "proposal": proposal, "method": "fact",
            "reason": reason, "outcome": outcome, "audit": audit, "selection_sha256": item["selection_sha256"],
            "issuer_verified": False, "writes_authorized": False}
