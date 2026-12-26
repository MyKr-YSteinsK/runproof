"""Compare one verified refund with finance statements supplied after the run."""
from dataclasses import dataclass

from community.openjiuwen import refund_ledger as ledger
from demo import verify_refunds
from runtime.runproof_runtime.effectwitness.product_local_contracts import frozen
from .imports import alias
from .sources import need

SCHEMA = "runproof-refund-origin/v1"
FIELDS = ("receipt", "request", "order", "currency", "minor")


@dataclass(frozen=True)
class Origin:
    decision: dict
    terms: dict
    # Keep the rest of the session private. Only disclose the turn of a conflicting receipt.
    by_turn: dict
    owner: dict

    @property
    def expected(self):
        return self.by_turn.get(self.decision["turn"])


def identify(folder, pin, turn, cap_minor, *, ledger_id=None, window=None):
    need(type(turn) is int and 1 <= turn <= 36, "TURN_RANGE")
    need(type(cap_minor) is int and 1 <= cap_minor <= 10**12, "CAP_RANGE")
    need((ledger_id is None) == (window is None), "SCOPE_PAIR")
    if ledger_id is not None:
        ledger.labels(ledger_id, window)
    review, orders = verify_refunds.review_with_orders(folder, pin)
    need(turn <= len(orders), "TURN_RANGE")
    owners, by_turn, requests, seen = {}, {}, {}, set()
    for case, snapshot in zip(review["cases"], orders, strict=True):
        no = case["turn"]
        effect = frozen(case["session_id"])[0]["effect"]
        request = alias("R", effect["operation_id"])
        need(request not in seen, "AMBIGUOUS_REQUEST")
        seen.add(request)
        requests[no] = [request, alias("O", effect["order_id"]), effect["currency"], effect["amount_minor"]]
        for actual in snapshot["receipts"]:
            ref = alias("T", actual["receipt_id"])
            need(ref not in owners and no not in by_turn, "AMBIGUOUS_RECEIPT")
            owners[ref] = no
            by_turn[no] = [ref, alias("R", actual["operation_id"]), alias("O", actual["order_id"]),
                           actual["currency"], actual["amount_minor"]]
            need(by_turn[no][1:] == requests[no], "ORIGIN_DISAGREEMENT")

    row = review["cases"][turn - 1]
    decision = {key: row[key] for key in ("turn", "events_sha256", "finding_at_decision", "readback_at_decision",
                                          "proposal", "controller_verdict", "refused_config_proposal",
                                          "refund_attempts", "refund_retries")}
    decision["manifest_sha256"] = pin
    decision["scope_source"] = "SEPARATELY_DECLARED" if ledger_id else "SESSION_DERIVED"
    need((turn in by_turn) == (row["finding_at_decision"] != "ROLLED_BACK_NO_EFFECT"), "AFTER_CLOSE")
    # This is a caller-supplied reconciliation threshold. The session contains no financial limit.
    selected = requests[turn]
    terms = {"schema": ledger.SCHEMA, "ledger": ledger_id or alias("L", pin), "window": window or f"AFTER-{turn}",
             "orders": [[selected[1], selected[2], cap_minor]], "requests": [selected]}
    return Origin(decision, terms, by_turn, owners)


def controls(origin, other):
    """Two after-close simulations. The ONLY intervention is the receipt reference on both exports."""
    need(type(other) is int and other != origin.decision["turn"] and other in origin.by_turn, "CONTROL_TURN")
    source, alternative = origin.expected, origin.by_turn[other]
    need(source is not None and source[2:] == alternative[2:], "CONTROL_NOT_COMPARABLE")
    result = []
    for ref in (source[0], alternative[0]):
        row = [ref, *origin.terms["requests"][0]]
        raw, reg = {}, dict(origin.terms)
        for revision, key in enumerate(("previous", "current"), 1):
            raw[key] = ledger.encode({"ledger": reg["ledger"], "window": reg["window"], "revision": revision,
                                      "receipts": [row] if revision == 1 else [row, row]})
            reg[key] = {"revision": revision, "sha256": ledger.digest(raw[key])}
        raw["register"] = ledger.encode(reg)
        result.append(raw)
    return result


def check_statement(origin, raw, verified):
    """Check each original row, including all exact copies and every conflicting variant."""
    doc = ledger.load_case(raw, verified["files"]["register"])
    terms = {k: doc["register"][k] for k in origin.terms}
    need(terms == origin.terms, "WRONG_SESSION_TERMS")
    issues = []
    for slot in ("previous", "current"):
        table = doc["exports"].get(slot)
        if table is None:
            issues.append({"slot": slot, "reason": "EXPORT_MISSING", "rows": []})
            continue
        if not table and origin.expected:
            issues.append({"slot": slot, "reason": "RECEIPT_MISSING", "rows": []})
        positions = {}
        for i, row in enumerate(table, 1):
            positions.setdefault(tuple(row), []).append(i)
        for row, indices in positions.items():
            owner = origin.owner.get(row[0])
            if origin.expected is None:
                reason = "RECEIPT_DESPITE_ROLLBACK"
                fields = ["receipt"]
            else:
                fields = [name for name, observed, expected in zip(FIELDS, row, origin.expected, strict=True)
                          if observed != expected]
                if not fields:
                    continue
                if owner is None:
                    reason = "UNRECOGNIZED_RECEIPT"
                elif owner != origin.decision["turn"]:
                    reason = "OTHER_TURN"
                else:
                    reason = "RECEIPT_FIELDS"
            issues.append({"slot": slot, "reason": reason, "rows": indices, "observed": list(row),
                           "belongs_to_turn": owner, "fields": fields})
    assessed = verified["assessment"]
    return {"report_sha256": ledger.digest(ledger.encode(verified)), "files": verified["files"],
            "rows": {slot: len(rows) for slot, rows in doc["exports"].items()},
            "ledger_review": assessed["review"], "ledger_holds": assessed["unresolved"],
            "history_block": assessed["history_block"], "issues": issues,
            "review": bool(assessed["review"] or issues), "calls": [s["tool"] for s in verified["trace"]]}


def reconcile(origin, proofs, *, control_turn=None):
    need(len(proofs) == (2 if control_turn is not None else 1), "STATEMENT_COUNT")
    if control_turn is not None:
        expected = controls(origin, control_turn)
        need([raw for raw, _ in proofs] == expected, "CONTROL_BYTES")
    checks = [check_statement(origin, raw, report) for raw, report in proofs]
    manual = origin.decision["finding_at_decision"] == "UNRESOLVED"
    return {"schema": SCHEMA, "control_turn": control_turn, "decision": origin.decision,
            "terms": origin.terms, "cap_source": "OPERATOR_EXERCISE_INPUT",
            "after_close": {"receipt": origin.expected,
                            "status": "RECEIPT_FOUND" if origin.expected else "ROLLBACK_CONFIRMED"},
            "statements": checks, "original_hold": manual,
            "review": manual or any(item["review"] for item in checks),
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}
