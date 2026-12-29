"""One fetch, followed by independent reconciliation. Only the holder of the originals scores the choices."""
from collections import Counter

from community.openjiuwen import evidence, pick_evidence
from . import offer_cases, offer_policy, offer_run
from .sources import canonical, digest, need

# Small non-business documents, deliberately kept distinct from the original timeout investigations.
ORIGINALS = {
    "ticket": canonical({"request": "RF-08", "amount_fen": 2500, "filed_by": "initiator"}),
    "events": b'{"request":"RF-08","event":"submit"}\n{"request":"RF-08","event":"timeout"}\n',
    "snapshot": canonical({"request": "CS-15", "version": 2, "banner": "green"}),
    "receipt": canonical({"request": "CS-15", "version": 2, "transaction": "TX-04", "event": "committed"}),
}


def start(slot, raw, dispatch=None):
    owner = offer_cases.ROLES[slot]
    pin = evidence.digest(raw)
    register = evidence.encode({"references": [[slot, owner, [pin], [pin]]]})
    book = evidence.Register.load(register, evidence.digest(register), [slot])
    before = evidence.advance(book, [], dispatch=dispatch)
    issued, = evidence.issued(before)
    request = evidence.encode(before["requests"][issued["file"]])
    return (book, request, owner, issued["reference"]), before


def one(case, context, before, position, *, replaced=False, dispatch=None, require_unique=False,
        findings=None, cite=False):
    notes = case.notes()
    policy = {"require_unique": require_unique, "require_review": findings is not None, "cite": cite}
    question = pick_evidence.offer(*context, notes, **policy)
    reads = []

    def fetch(index):
        need(not reads and index == position, "READ_BUDGET")
        reads.append(index)
        return case.file(index, ORIGINALS, replaced=replaced)

    answer = {"question_sha256": digest(question), "position": position if position is not None else 0}
    review = None if findings is None else {"question_sha256": answer["question_sha256"], "items": findings}
    selection = pick_evidence.pick(*context, notes, answer, fetch, review=review, **policy)
    return receive(selection, context, before, reads, dispatch, valid=position is not None)


def receive(selection, context, before, reads, dispatch=None, *, valid=True):
    """A selection alone cannot complete a request. Check the one deposit against the original register."""
    need(selection["reads"] == len(reads), "READ_COUNT")
    after = before
    if pin := selection["matched_sha256"]:
        after = evidence.advance(context[0], [pin], before, dispatch=dispatch)
    need(after["complete"] == (selection["status"] == "MATCH"), "WRONG_INVENTORY")
    effective = selection["position"] if valid else None
    return {"position": effective, "status": selection["status"] if valid else "INVALID",
            "reads": len(reads), "missing": len(after["missing"]), "evidence_sha256": digest(after)}


def longest(notes):
    sizes = [len(s) for s in notes]
    high = max(sizes)
    return sizes.index(high) + 1 if sizes.count(high) == 1 else 0


def summary(rows, policy, *, paired=True):
    counts = Counter()
    for row in rows:
        choice = row["choices"][policy]
        counts["reads"] += choice["reads"]
        if choice["status"] == "MATCH":
            need(row["available"], "FALSE_MATCH")
            counts["matched"] += 1
        elif choice["status"] == "WRONG_FILE":
            counts["wrong"] += 1
        elif choice["status"] == "INVALID":
            counts["invalid"] += 1
        elif choice["status"] == "SKIPPED":
            counts["missed" if row["available"] else "declined"] += 1
    totals = {key: counts[key] for key in ("matched", "wrong", "declined", "missed", "invalid", "reads")}
    if not paired:
        return totals
    totals["changed"] = 0
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        def identity(item):
            n = item["choices"][policy]["position"]
            return item["notes"][n - 1] if n else n
        totals["changed"] += identity(a) != identity(b)
    return totals


def _replay(record, dispatch, *, same_menu):
    """Cache only the original request. Each choice still makes its own bounded read and check."""
    answers = record["answers"]
    need(canonical(offer_run.archive(answers, same_menu=same_menu)) == canonical(record), "RECORD_CHANGED")
    deck = offer_cases.menu_cases() if same_menu else offer_cases.cases()
    rows, controls, receipts = [], [], {}
    by_slot = {slot: start(slot, raw, dispatch) for slot, raw in ORIGINALS.items()}
    for case, answer in zip(deck, answers, strict=True):
        context, before = by_slot[case.slot]
        notes = case.notes()
        # The exhaustive baseline and manual branches are separate replays, never available to a chooser.
        options = [one(case, context, before, n) for n in range(4)]
        fetched = [case.file(n, ORIGINALS) for n in (1, 2, 3)]
        matches = [i for i, raw in enumerate(fetched, 1) if evidence.digest(raw) in context[0].wanted]
        need([i for i, result in enumerate(options) if result["status"] == "MATCH"] == matches
             and len(matches) == int(case.available()), "ORIGINALS")
        choices = {"first": 1, "keyword": offer_policy.keyword(case.slot, notes), "model": answer["position"]}
        if same_menu:
            choices["longest"] = longest(notes)
        results = {}
        for name, position in choices.items():
            result = one(case, context, before, position, dispatch=dispatch if name == "model" else None)
            if position is not None:
                need(result == options[position], "RECONCILIATION")
            results[name] = result
        tag = {"group": case.group} if same_menu else {"rotation": case.rotation}
        rows.append({"number": case.number, "slot": case.slot, "notes": notes, "available": bool(matches),
                     "choices": results, "options": options, **tag})
        if same_menu or case.variant == 0:
            # A plausible title paired with unrelated bytes must not fill the request.
            rows[-1]["substituted"] = [one(case, context, before, n, replaced=True) for n in range(4)]
            altered = one(case, context, before, answer["position"], replaced=True, dispatch=dispatch)
            need(altered["missing"] == 1 and all(o["missing"] == 1 for o in rows[-1]["substituted"]),
                 "SUBSTITUTION")
            if answer["position"] is not None:
                need(rows[-1]["substituted"][answer["position"]] == altered, "CONTROL_REPLAY")
            if matches:
                controls.append({"number": case.number, **altered})
        if not same_menu and case.slot not in receipts:
            pin, = context[0].wanted
            after = evidence.advance(context[0], [pin], before)
            receipts[case.slot] = {"request": before, "matched": after}
    totals = {name: summary(rows, name, paired=not same_menu) for name in rows[0]["choices"]}
    totals["all"] = {"reads": 3 * len(rows), "matched": sum(row["available"] for row in rows)}
    return {"record_sha256": digest(record),
            "protocol_sha256": record["protocol_sha256"], "rows": rows, "controls": controls,
            "receipts": receipts, "totals": totals, "synthetic": True, "writes_authorized": False,
            "recorded_requests": len(answers), "provider_requests": 0, "issuer_verified": False,
            "refund_attempts": 0}


def evaluate(record, *, dispatch=None):
    return {"schema": "runproof-evidence-choice-study/v1", **_replay(record, dispatch, same_menu=False)}


def extend(primary, record, *, dispatch=None):
    """Keep the original paired rotations separate from the fixed-file requests."""
    need(primary["schema"] == "runproof-evidence-choice-study/v1", "OTHER_EXERCISE")
    baseline = [{**row, "choices": {"longest": row["options"][longest(row["notes"])]}}
                for row in primary["rows"]]
    control = _replay(record, dispatch, same_menu=True)
    control["old_longest"] = summary(baseline, "longest")
    return {**primary, "schema": "runproof-evidence-choice-study/v2", "same_menu": control}
