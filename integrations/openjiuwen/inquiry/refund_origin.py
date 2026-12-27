"""Compare one verified refund with finance statements supplied after the run."""
from dataclasses import dataclass

from community.openjiuwen import refund_ledger as ledger
from demo import verify_refunds
from runtime.runproof_runtime.effectwitness.product_local_contracts import frozen
from . import ticket
from .imports import alias, project_refund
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


@dataclass(frozen=True)
class Batch:
    """Host-only data. Subject selection never uses the disputed receipt or a decision."""
    review: dict
    requests: dict
    by_turn: dict
    owners: dict

    def select(self, folder, *, turn=None, request_id=None, events_sha256=None, original_ticket=None):
        need(sum(x is not None for x in (turn, request_id, events_sha256, original_ticket)) == 1, "ONE_REFERENCE")
        if original_ticket is not None:
            # A correctly hashed ticket can still claim a different turn or a different snapshot.
            packet = ticket.load(*original_ticket)
            ref = packet["entries"][-1]["origin"]
            need(ref and ref["kind"] == "refund", "REFUND_TICKET_REQUIRED")
            need(ref["manifest_sha256"] == self.review["manifest_sha256"], "TICKET_SESSION")
            turn = ref["turn"]
            source, identity = project_refund(folder, self.review, turn)
            need(packet == ticket.issue(source, origin=identity), "TICKET_ORIGINAL")
        if turn is not None:
            need(type(turn) is int and turn in self.requests, "TURN_RANGE")
            return turn
        if request_id is not None:
            hits = [no for no, row in self.requests.items() if row[0] == request_id]
        else:
            hits = [row["turn"] for row in self.review["cases"] if row["events_sha256"] == events_sha256]
        need(len(hits) == 1, "REFERENCE_NOT_FOUND")
        return hits[0]


def batch(folder, pin):
    return from_review(*verify_refunds.review_with_orders(folder, pin))


def from_review(review, orders):
    """Build one ownership index after the native verifier has checked the whole run."""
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
        need((no in by_turn) == (case["finding_at_decision"] != "ROLLED_BACK_NO_EFFECT"), "AFTER_CLOSE")
    return Batch(review, requests, by_turn, owners)


def locate(folder, pin, *, amount_minor=None, currency=None, order=None, **reference):
    """Return a count or the independently identified turn, never a list of plausible answers."""
    exact = any(x is not None for x in reference.values())
    need(exact or order is not None or amount_minor is not None, "SEARCH_TERMS")
    need((amount_minor is None) == (currency is None), "AMOUNT_AND_CURRENCY")
    if amount_minor is not None:
        need(type(amount_minor) is int and 1 <= amount_minor <= 10**12, "AMOUNT_RANGE")
        need(type(currency) is str and len(currency) == 3 and currency.isascii()
             and currency.isalpha() and currency.isupper(), "CURRENCY")
    if order is not None:
        ledger.labels(order)
    verified = batch(folder, pin)
    matches = {no for no, (_, target, ccy, amount) in verified.requests.items()
               if (order is None or order == target)
               and (amount_minor is None or (currency, amount_minor) == (ccy, amount))}
    if exact:
        turn = verified.select(folder, **reference)
        need(turn in matches, "REFERENCE_CONFLICT")
        return {"status": "LOCATED", "turn": turn}
    # Even one matching amount is not an independent request identity.
    return {"status": "REFERENCE_REQUIRED", "candidate_count": len(matches),
            "next": "ASK_FOR_ORIGINAL" if matches else "RECHECK_SCOPE",
            "question": ("请提供发起方保留的原工单和指纹、请求代号或事件指纹。不要按回执号选单。"
                         if matches else "请先向发起方核对批次、订单、币种和分为单位的金额。")}


def identify(folder, pin, turn, cap_minor, *, ledger_id=None, window=None, **reference):
    if turn is not None:
        need(type(turn) is int and 1 <= turn <= 36, "TURN_RANGE")
    check_scope(cap_minor, ledger_id, window)
    verified = batch(folder, pin)
    turn = verified.select(folder, turn=turn, **reference)
    return from_batch(verified, turn, cap_minor, ledger_id, window)


def check_scope(cap_minor, ledger_id, window):
    need(type(cap_minor) is int and 1 <= cap_minor <= 10**12, "CAP_RANGE")
    need((ledger_id is None) == (window is None), "SCOPE_PAIR")
    if ledger_id is not None:
        ledger.labels(ledger_id, window)


def from_batch(verified, turn, cap_minor, ledger_id=None, window=None):
    """Use a verified session without reopening the evidence for every finance submission."""
    check_scope(cap_minor, ledger_id, window)
    need(type(turn) is int and turn in verified.requests, "TURN_RANGE")
    pin = verified.review["manifest_sha256"]
    row = verified.review["cases"][turn - 1]
    decision = {key: row[key] for key in ("turn", "events_sha256", "finding_at_decision", "readback_at_decision",
                                          "proposal", "controller_verdict", "refused_config_proposal",
                                          "refund_attempts", "refund_retries")}
    decision["manifest_sha256"] = pin
    decision["scope_source"] = "SEPARATELY_DECLARED" if ledger_id else "SESSION_DERIVED"
    # This is a caller-supplied reconciliation threshold. The session contains no financial limit.
    selected = verified.requests[turn]
    terms = {"schema": ledger.SCHEMA, "ledger": ledger_id or alias("L", pin), "window": window or f"AFTER-{turn}",
             "orders": [[selected[1], selected[2], cap_minor]], "requests": [selected]}
    return Origin(decision, terms, verified.by_turn, verified.owners)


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


def check_terms(origin, doc):
    terms = {k: doc["register"][k] for k in origin.terms}
    need(terms == origin.terms, "WRONG_SESSION_TERMS")


def check_rows(origin, slot, table):
    """Check each original row, including all exact copies and every conflicting variant."""
    if not table and origin.expected:
        return [{"slot": slot, "reason": "RECEIPT_MISSING", "rows": []}]
    positions = {}
    for i, row in enumerate(table, 1):
        positions.setdefault(tuple(row), []).append(i)
    issues = []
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
    return issues


def check_statement(origin, raw, verified):
    doc = ledger.load_case(raw, verified["files"]["register"])
    check_terms(origin, doc)
    issues = []
    for slot in ("previous", "current"):
        table = doc["exports"].get(slot)
        if table is None:
            issues.append({"slot": slot, "reason": "EXPORT_MISSING", "rows": []})
            continue
        issues.extend(check_rows(origin, slot, table))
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
