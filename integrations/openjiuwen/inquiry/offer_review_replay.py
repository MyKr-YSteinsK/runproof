"""Rebuild proposal, supporting excerpts and recipient check without calling a model."""
from collections import Counter

from community.openjiuwen import pick_evidence as holder
from . import offer_contrast, offer_review, offer_run, offer_study as study
from .offer_replay import Deposit
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-reading-study/v1"
RECEIPT = "runproof-reading-receipt/v1"


def decision(notes, position, items):
    if position is None or items is None:
        return {"reason": "INVALID_ANSWER", "position": None}
    return holder.review_position(notes, position, items)


def scores(scene, position, items):
    notes = scene.notes()
    supported = holder.assess(notes, items)["supported_position"] if items is not None else None
    values = {**offer_contrast.candidates(scene), "model": position,
              "guarded": offer_contrast.guarded(scene, position), "reader": supported,
              "combined": decision(notes, position, items)["position"]}
    return {k: {"position": v, "outcome": offer_contrast.outcome(scene, v)} for k, v in values.items()}


def summary(rows, name):
    values = [row["choices"][name] for row in rows]
    counts = Counter(r["outcome"] for r in values)
    counts["reads"] = sum(bool(v["position"]) for v in values)
    complete = {"matched", "deferred"}
    pairs = Counter(row["group"] for row, v in zip(rows, values, strict=True)
                    if row["group"] and v["outcome"] in complete)
    counts["pairs"] = sum(n == 2 for n in pairs.values())
    result = {k: counts[k] for k in ("matched", "deferred", "missed", "wrong", "unsupported",
                                     "invalid", "reads", "pairs")}
    penalty = counts["wrong"] + counts["unsupported"] + counts["invalid"]
    result["costs"] = {str(k): counts["missed"] + k * penalty for k in offer_contrast.WEIGHTS}
    return result


def replay(deposit, context, before, position, items, *, reviewed, dispatch=None):
    if reviewed and items is None:
        position = None
    return study.one(deposit, context, before, position, findings=items if reviewed else None, dispatch=dispatch)


def trial(scene, proposal, review, context, before, dispatch):
    items, proposed = review["items"], proposal["position"]
    choices = scores(scene, proposed, items)
    decisions = [decision(scene.notes(), i, items) for i in range(4)]
    invalid = study.one(Deposit(scene, 0), context, before, None)
    worlds = []
    for at in scene.worlds():
        deposit = Deposit(scene, at)
        # Each option represents a separate one-read run from the same pending request.
        options = [study.one(deposit, context, before, pos) for pos in range(4)]
        for i, option in enumerate(options):
            matched = i > 0 and at == i
            status = "SKIPPED" if not i else ("MATCH" if matched else "WRONG_FILE")
            need(option["status"] == status and option["missing"] == int(not matched)
                 and option["reads"] == int(i > 0), "PLACEMENT")
        combined = replay(deposit, context, before, proposed, items, reviewed=True, dispatch=dispatch)
        effective = choices["combined"]["position"]
        need(combined == (options[effective] if effective is not None else invalid), "REVIEW_MISMATCH")
        worlds.append({"at": at, "options": options})
    return {"number": scene.number, "group": scene.group, "kind": scene.kind, "slot": scene.slot,
            "question_sha256": proposal["meter"]["wire_sha256"], "review_sha256": review["meter"]["wire_sha256"],
            "expected": scene.expected, "notes": scene.notes(), "items": items, "decisions": decisions,
            "choices": choices, "worlds": worlds, "invalid": invalid}


def shared_error(case, context, before):
    """Both readers agree on an unsupported pick. A real, but incorrect, exclusion quotes text accurately."""
    a, b = case.worlds()[:2]
    items = [{"quote": note, "finding": "fits" if i == a else "other_person"}
             for i, note in enumerate(case.notes(), 1)]
    results = []
    for at in case.worlds():
        result = replay(Deposit(case, at), context, before, a, items, reviewed=True)
        need(result["reads"] == 1 and result["missing"] == int(at != a), "SHARED_ERROR_CONTROL")
        results.append({"at": at, "result": result})
    return {"number": case.number, "proposed": a, "mislabelled": b, "items": items, "results": results,
            "outcome": offer_contrast.outcome(case, a), "synthetic_control": True}


def evaluate(saved, *, dispatch=None):
    answers = saved["answers"]
    need(canonical(offer_run.archive(answers, review=True)) == canonical(saved), "RECORD_CHANGED")
    by_slot = {slot: study.start(slot, raw, dispatch) for slot, raw in study.ORIGINALS.items()}
    scenes = offer_review.scenes()
    rows = [trial(c, p, r, *by_slot[c.slot], dispatch)
            for c, p, r in zip(scenes, answers[::2], answers[1::2], strict=True)]
    return {"schema": SCHEMA, "rows": rows, "totals": {k: summary(rows, k) for k in rows[0]["choices"]},
            "control": shared_error(scenes[0], *by_slot[scenes[0].slot]),
            "record_sha256": digest(saved), "protocol_sha256": saved["protocol_sha256"],
            "recorded_requests": len(answers), "synthetic": True, "provider_requests": 0, "refund_attempts": 0,
            "issuer_verified": False, "writes_authorized": False}


def check(item, report):
    """Re-run the handoff. A correct historical model suggestion is not required for a valid human choice."""
    fields(item, "schema", "report_sha256", "question_sha256", "review_sha256", "number", "proposed",
           "reviewed", "at", "reason", "outcome", "result")
    need(item["schema"] == RECEIPT and report["schema"] == SCHEMA
         and item["report_sha256"] == digest(report), "OTHER_EXERCISE")
    number, pos, enabled, at = (item[k] for k in ("number", "proposed", "reviewed", "at"))
    deck = offer_review.scenes()
    need(type(number) is int and 1 <= number <= len(deck) and type(pos) is int and 0 <= pos <= 3
         and type(enabled) is bool and type(at) is int, "CHOICE")
    scene, row = deck[number - 1], report["rows"][number - 1]
    need(item["question_sha256"] == row["question_sha256"] and
         item["review_sha256"] == row["review_sha256"], "OTHER_QUESTION")
    need(at in scene.worlds(), "DEPOSIT")
    context, before = study.start(scene.slot, study.ORIGINALS[scene.slot])
    result = replay(Deposit(scene, at), context, before, pos, row["items"], reviewed=enabled)
    reason = decision(scene.notes(), pos, row["items"])["reason"] if enabled else "UNREVIEWED"
    outcome = offer_contrast.outcome(scene, result["position"])
    need(item["reason"] == reason and canonical(result) == canonical(item["result"])
         and item["outcome"] == outcome, "FALSE_RESULT")
    return {**result, "number": number, "slot": scene.slot, "at": at, "proposed": pos, "reviewed": enabled,
            "reason": reason, "outcome": outcome, "expected": scene.expected}
