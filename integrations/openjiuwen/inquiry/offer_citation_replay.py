"""Compare two ways to cite a reason. The annotations score decisions; they never grant a read."""
from collections import Counter

from community.openjiuwen import pick_evidence as holder
from . import offer_citation, offer_contrast, offer_review_replay as reading, offer_run, offer_study as study
from .offer_replay import Deposit
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-citation-study/v1"
RECEIPT = "runproof-citation-receipt/v1"
METHODS = ("quote", "source")


def review(scene, method, items):
    """Use the notes and the answer only. Resolve the position on the custodian's side."""
    notes = scene.notes()
    if items is None:
        quotes, supported = None, None
    else:
        quotes = holder.resolve_citations(notes, items) if method == "source" else items
        supported = holder.assess(notes, quotes)["supported_position"]
    decisions = [reading.decision(notes, pos, quotes) for pos in range(4)]
    return {"items": items, "resolved": quotes, "supported": supported, "decisions": decisions}


def marks(scene, resolved):
    if resolved is None:
        return []
    return [{"label": row["finding"] == expected["finding"], "clue": expected["clue"] in row["quote"]}
            for row, expected in zip(resolved, scene.key(), strict=True)]


def attempt(deposit, context, before, pos, method, items, *, dispatch=None):
    """One person's proposal with either review or neither. A rejection cannot authorize a second try."""
    if method != "off" and items is None:
        pos = None
    return study.one(deposit, context, before, pos, findings=items, cite=method == "source" and items is not None,
                     dispatch=dispatch)


def trial(scene, pair, context, before, dispatch):
    policies = offer_contrast.candidates(scene)
    proposed = policies["overlap"]
    readings = {}
    for cite, answer in zip(scene.modes(), pair, strict=True):
        method = METHODS[cite]
        row = review(scene, method, answer["items"])
        policies[method] = row["supported"]
        policies["overlap_" + method] = row["decisions"][proposed]["position"]
        readings[method] = {**row, "rejection": answer["rejection"], "wire": answer["meter"]["wire_sha256"]}
    invalid = study.one(Deposit(scene, 0), context, before, None)
    worlds = []
    for at in scene.worlds():
        deposit = Deposit(scene, at)
        # Independent counterfactuals, each starting with one unused opportunity.
        options = [study.one(deposit, context, before, pos) for pos in range(4)]
        for pos, option in enumerate(options):
            match = pos > 0 and at == pos
            status = "SKIPPED" if not pos else "MATCH" if match else "WRONG_FILE"
            need(option["status"] == status and option["missing"] == int(not match)
                 and option["reads"] == int(pos > 0), "PLACEMENT")
        for method in METHODS:
            checked = attempt(deposit, context, before, proposed, method, readings[method]["items"], dispatch=dispatch)
            actual = policies["overlap_" + method]
            need(checked == (options[actual] if actual is not None else invalid), "REVIEW_MISMATCH")
        worlds.append({"at": at, "options": options})
    for row in readings.values():
        row["marks"] = marks(scene, row["resolved"])
    choices = {k: {"position": v, "outcome": offer_contrast.outcome(scene, v)} for k, v in policies.items()}
    return {"number": scene.number, "group": scene.group, "language": scene.language, "clear": scene.clear,
            "slot": scene.slot, "notes": scene.notes(), "expected": scene.expected, "key": scene.key(),
            "readings": readings, "choices": choices, "invalid": invalid, "worlds": worlds}


def grounding(rows, method):
    valid = [row["readings"][method]["marks"] for row in rows if row["readings"][method]["marks"]]
    marks_all = [item for three in valid for item in three]
    return {"parsed": len(valid), "notes": len(marks_all),
            "labels": sum(m["label"] for m in marks_all), "clues": sum(m["clue"] for m in marks_all),
            "both": sum(m["label"] and m["clue"] for m in marks_all),
            "complete": sum(all(m["label"] and m["clue"] for m in three) for three in valid),
            "rejections": dict(Counter(r["readings"][method]["rejection"] for r in rows
                                       if r["readings"][method]["rejection"]))}


def controls(scene, context, before):
    """A weak address and a misreading of the right words can each hurt a decision."""
    a, b = scene.worlds()[:2]
    items = [{"finding": key["finding"], "source": key["source"]} for key in scene.key()]
    items[b - 1]["finding"] = "other_time"
    cases = []
    for weak in (False, True):
        if weak:
            addr = items[b - 1]["source"]
            items[b - 1]["source"] = addr[0] + ("1" if addr[1] == "2" else "2")
        resolved = holder.resolve_citations(scene.notes(), items)
        result = attempt(Deposit(scene, b), context, before, a, "source", items)
        need(result["reads"] == result["missing"] == 1 and result["status"] == "WRONG_FILE", "CONTROL")
        cases.append({"source": items[b - 1]["source"], "quote": resolved[b - 1]["quote"],
                      "finding": items[b - 1]["finding"], "mark": marks(scene, resolved)[b - 1], "result": result})
    return {"number": scene.number, "proposed": a, "at": b, "cases": cases, "synthetic_control": True}


def evaluate(saved, *, dispatch=None):
    answers = saved["answers"]
    need(canonical(offer_run.archive(answers, cite=True)) == canonical(saved), "RECORD_CHANGED")
    by_slot = {slot: study.start(slot, raw, dispatch) for slot, raw in study.ORIGINALS.items()}
    deck = offer_citation.scenes()
    rows = [trial(scene, answers[i:i + 2], *by_slot[scene.slot], dispatch)
            for scene, i in zip(deck, range(0, len(answers), 2), strict=True)]
    return {"schema": SCHEMA, "rows": rows, "totals": {k: reading.summary(rows, k) for k in rows[0]["choices"]},
            "grounding": {k: grounding(rows, k) for k in METHODS},
            "control": controls(deck[0], *by_slot[deck[0].slot]),
            "record_sha256": digest(saved), "protocol_sha256": saved["protocol_sha256"],
            "recorded_requests": len(answers), "synthetic": True, "provider_requests": 0, "refund_attempts": 0,
            "issuer_verified": False, "writes_authorized": False}


def check(item, report):
    fields(item, "schema", "report_sha256", "number", "proposal", "method", "at", "reason",
           "outcome", "result", "marked_clue", "marks")
    need(item["schema"] == RECEIPT and report["schema"] == SCHEMA
         and item["report_sha256"] == digest(report), "OTHER_EXERCISE")
    number, proposal, method, at = (item[k] for k in ("number", "proposal", "method", "at"))
    deck = offer_citation.scenes()
    need(type(number) is int and 1 <= number <= len(deck) and method in (*METHODS, "off")
         and type(proposal) is str and type(at) is int, "CHOICE")
    scene, row = deck[number - 1], report["rows"][number - 1]
    options = ["hold", *(name for part in holder.passages(scene.notes()) for name in part)]
    need(proposal in options and at in scene.worlds(), "DEPOSIT")
    pos = (options.index(proposal) + 1) // 2
    context, before = study.start(scene.slot, study.ORIGINALS[scene.slot])
    review_row = row["readings"].get(method)
    items = review_row["items"] if review_row else None
    result = attempt(Deposit(scene, at), context, before, pos, method, items)
    reason = review_row["decisions"][pos]["reason"] if review_row else "UNREVIEWED"
    outcome = offer_contrast.outcome(scene, result["position"])
    marked = scene.key()[pos - 1]["source"] == proposal if pos else None
    graded = review_row["marks"] if review_row else []
    need(item["marked_clue"] is marked and canonical(item["marks"]) == canonical(graded)
         and item["reason"] == reason and canonical(item["result"]) == canonical(result)
         and item["outcome"] == outcome, "FALSE_RESULT")
    return {**result, "number": number, "slot": scene.slot, "at": at, "proposal": proposal, "method": method,
            "reason": reason, "outcome": outcome, "expected": scene.expected, "marks": graded, "marked_clue": marked}
