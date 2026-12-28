"""Keep the quality of a decision separate from what a one-file read happens to find."""
from collections import Counter
from dataclasses import dataclass

from . import offer_contrast as claims, offer_run, offer_study as study
from .sources import canonical, digest, fields, need

SCHEMA = "runproof-claim-replay/v1"
RECEIPT = "runproof-claim-pick/v1"
REFERENCE = "cb57ccf9a58a8aaabe9c9ff93dfe0aa39a1827d61bbba27e288b410febd38524"


@dataclass(frozen=True)
class Deposit:
    """Private to the custodian. Zero means the original is absent from all three locations."""
    case: claims.Contrast
    at: int

    def notes(self):
        return self.case.notes()

    def file(self, pos, originals, *, replaced=False):
        need(not replaced and self.at in self.case.worlds() and 1 <= pos <= 3, "DEPOSIT")
        raw = originals[self.case.slot]
        if pos == self.at:
            return raw
        # The other envelopes belong to a different attempt. Leave their contents with the custodian.
        return raw.replace(b"RF-08", f"RF-0{pos}".encode()).replace(b"CS-15", f"CS-1{pos}".encode())


def summary(rows, policy):
    """Count one decision per question, regardless of how many deposits it was replayed against."""
    counts = Counter()
    by_group = {}
    for row in rows:
        pick = row["choices"][policy]
        counts["reads"] += int(bool(pick["position"]))
        counts[pick["outcome"]] += 1
        by_group.setdefault(row["group"], {})[row["side"]] = pick["outcome"]
    result = {key: counts[key] for key in (
        "matched", "deferred", "wrong", "unsupported", "missed", "invalid", "reads")}
    result["follows_both"] = result["complete_groups"] = 0
    for sides in by_group.values():
        follows = sides[1] == sides[2] == "matched"
        result["follows_both"] += follows
        result["complete_groups"] += follows and sides[0] == "deferred"
    penalties = counts["unsupported"] + counts["wrong"] + counts["invalid"]
    result["costs"] = {str(k): counts["missed"] + penalties * k for k in claims.WEIGHTS}
    return result


def locations(case, position, context, before, dispatch):
    """Rehearse each available path independently. Never fetch a second item on a failed path."""
    worlds = []
    for at in case.worlds():
        desk = Deposit(case, at)
        options = [study.one(desk, context, before, i) for i in range(4)]
        for i, item in enumerate(options):
            match = i == at and i > 0
            status = "SKIPPED" if not i else ("MATCH" if match else "WRONG_FILE")
            need(item["position"] == i and item["status"] == status and item["reads"] == int(i > 0)
                 and item["missing"] == int(not match), "DEPOSIT_MISMATCH")
            checked = study.one(desk, context, before, i, require_unique=True)
            need(checked == options[claims.guarded(case, i)], "CHOICE_POLICY")
        # The optional registered tool only gets to review the protected path, never the answer key.
        taken = study.one(desk, context, before, position, require_unique=True, dispatch=dispatch)
        effective = claims.guarded(case, position)
        if effective is None:
            need(taken["status"] == "INVALID" and taken["reads"] == 0 and taken["missing"] == 1, "INVALID_READ")
        else:
            need(taken == options[effective], "RECONCILIATION")
        worlds.append({"at": at, "options": options})
    return worlds


def evaluate(saved, *, dispatch=None):
    answers = saved["answers"]
    need(canonical(offer_run.archive(answers, contrast=True)) == canonical(saved), "RECORD_CHANGED")
    by_slot = {slot: study.start(slot, raw, dispatch) for slot, raw in study.ORIGINALS.items()}
    rows = []
    for case, answer in zip(claims.cases(), answers, strict=True):
        proposed = answer["position"]
        positions = {**claims.candidates(case), "model": proposed, "guarded": claims.guarded(case, proposed)}
        choices = {name: {"position": pos, "outcome": claims.outcome(case, pos)} for name, pos in positions.items()}
        worlds = locations(case, proposed, *by_slot[case.slot], dispatch)
        rows.append({"number": case.number, "group": case.group, "side": case.side, "slot": case.slot,
                     "question_sha256": digest(case.payload()), "notes": case.notes(), "expected": case.expected,
                     "guard": [claims.guarded(case, i) for i in range(4)], "choices": choices, "worlds": worlds})
    return {"schema": SCHEMA, "rows": rows, "totals": {name: summary(rows, name) for name in rows[0]["choices"]},
            "record_sha256": digest(saved), "protocol_sha256": saved["protocol_sha256"], "synthetic": True,
            "recorded_requests": len(rows), "provider_requests": 0, "refund_attempts": 0,
            "issuer_verified": False, "writes_authorized": False}


def check(item, report):
    """Rebuild the submitted path from source bytes. Neither the browser nor its score is authoritative."""
    fields(item, "schema", "report_sha256", "question_sha256", "number", "proposed", "guarded", "at",
           "outcome", "result")
    need(item["schema"] == RECEIPT and report["schema"] == SCHEMA
         and item["report_sha256"] == digest(report), "OTHER_EXERCISE")
    number, pos, guard, at = (item[k] for k in ("number", "proposed", "guarded", "at"))
    deck = claims.cases()
    need(type(number) is int and 1 <= number <= len(deck) and type(pos) is int and 0 <= pos <= 3
         and type(guard) is bool and type(at) is int, "CHOICE")
    case = deck[number - 1]
    need(item["question_sha256"] == digest(case.payload()), "OTHER_QUESTION")
    need(at in case.worlds(), "DEPOSIT")
    context, before = study.start(case.slot, study.ORIGINALS[case.slot])
    result = study.one(Deposit(case, at), context, before, pos, require_unique=guard)
    decision = claims.outcome(case, result["position"])
    need(canonical(result) == canonical(item["result"]) and item["outcome"] == decision, "FALSE_RESULT")
    return {**result, "number": number, "slot": case.slot, "at": at, "proposed": pos, "guarded": guard,
            "outcome": decision, "expected": case.expected}
