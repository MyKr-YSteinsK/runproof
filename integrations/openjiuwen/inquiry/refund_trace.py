"""Jointly check exports, journal and original booking. None is a write authority."""
from community.openjiuwen import refund_cutoff as cutoff, refund_ledger as ledger, refund_progress as flow
from . import refund_origin as origin

need = ledger.need
SCHEMA = "runproof-refund-trace/v1"
ANCHORS = ("start", "home", "partner", "combined")
EXERCISE = ("matched", "substituted", "short")


def examples(selected, other_turn):
    """Three synthetic records for the same verified request, with one change at a time."""
    own, other = origin.controls(selected, other_turn)
    terms = selected.terms
    _, order, currency, amount = terms["requests"][0]
    need(terms["orders"] == [[order, currency, amount]] and amount > 1, "CAP_MUST_EQUAL_REQUEST")

    def journal(receipt, limit):
        # Derive the synthetic notifications from the original turn, not from the exports.
        row = [receipt, *terms["requests"][0]]
        return ledger.encode({
            "schema": cutoff.JOURNAL, "ledger": terms["ledger"], "window": terms["window"],
            "approval": {"reference": "EXERCISE", "orders": [[order, currency, limit]],
                         "requests": terms["requests"]},
            "checkpoints": {"previous": {"revision": 1, "through": 1}, "current": {"revision": 2, "through": 2}},
            "entries": [[1, *row], [2, *row]],
        })

    return {"matched": (own, journal(selected.expected[0], amount)),
            "substituted": (other, journal(selected.by_turn[other_turn][0], amount)),
            "short": (own, journal(selected.expected[0], amount - 1))}


def check_example(packet, raw, journal):
    """The exercise must actually have handed the two tables to A and just the journal to B."""
    left, right = packet.home, packet.partner
    need(len(left.states) == len(right.states) == 2 and not left.states[0].originals(), "EXERCISE_HISTORY")
    need(left.current.raw == raw and left.current.journal is None
         and right.current.originals() == {"journal": journal}, "EXERCISE_ORIGINALS")


def check(selected, packet):
    state = packet.result.current
    case = ledger.load_case(state.raw, state.report["files"]["register"])
    origin.check_terms(selected, case)
    tables = {slot: case["exports"][slot] for slot in ("previous", "current") if slot in case["exports"]}
    if state.journal is not None:
        # journal_case already checked continuous numbering. Preserve every physical notification.
        tables["journal"] = [entry[1:] for entry in ledger.plugins.decode(state.journal)["entries"]]
    disputes = [item for slot, table in tables.items() for item in origin.check_rows(selected, slot, table)]
    report = packet.report
    finance = report["after"]
    need(set(tables) == set(flow.SLOTS) - finance["missing"].keys(), "TRACE_INVENTORY")
    return {"anchors": {"start": report["start_sha256"], "home": packet.home.pin, "partner": packet.partner.pin,
                        "combined": flow.fingerprint(report)},
            "last_step": len(packet.result.record["steps"]), "finance": finance,
            "rows": {slot: len(table) for slot, table in tables.items()},
            "disputes": disputes, "disputed_rows": sum(len(item["rows"]) for item in disputes),
            "disputed_ids": sorted({item["observed"][0] for item in disputes if item["rows"]}),
            "review": bool(finance["review"] or disputes)}


def reconcile(selected, packets, other_turn=None):
    if other_turn is None:
        need(set(packets) == {"received"}, "SINGLE_HANDOFF")
    else:
        controls = examples(selected, other_turn)
        need(set(packets) == set(controls), "EXERCISE_SET")
        for name, (raw, journal) in controls.items():
            check_example(packets[name], raw, journal)
    records = {name: check(selected, packet) for name, packet in packets.items()}
    held = selected.decision["finding_at_decision"] == "UNRESOLVED"
    return {"schema": SCHEMA, "decision": selected.decision, "terms": selected.terms, "control_turn": other_turn,
            "cap_source": "OPERATOR_EXERCISE_INPUT", "after_close": selected.expected, "original_hold": held,
            "records": records, "review": held or any(record["review"] for record in records.values()),
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}
