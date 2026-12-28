"""Public replay of a private, bounded host run. A digest does not establish provider identity."""
from . import offer_cases, wire
from .sources import digest, fields, need


def question_set(*, same_menu=False):
    need(type(same_menu) is bool, "UNKNOWN_PROTOCOL")
    deck = offer_cases.menu_cases() if same_menu else offer_cases.cases()
    version = digest(offer_cases.menu_protocol() if same_menu else offer_cases.protocol())
    need(len({digest(c.payload()) for c in deck}) == len(deck), "REPEATED_QUESTION")
    return version, deck


def entry(number, position, meter):
    return {"number": number, "position": position, "meter": meter}


def check_entry(item, case):
    fields(item, "number", "position", "meter")
    need(type(item["number"]) is int and item["number"] == case.number, "EXAMPLE_ORDER")
    value = item["position"]
    need(value is None or type(value) is int and 0 <= value <= 3, "BAD_POSITION")
    wire.check_usage(item["meter"], digest(case.payload()))


def archive(rows, *, same_menu=False):
    version, deck = question_set(same_menu=same_menu)
    need(type(rows) is list and len(rows) == len(deck), "INCOMPLETE_TRIAL")
    ids = set()
    for row, case in zip(rows, deck, strict=True):
        check_entry(row, case)
        identity = row["meter"]["response_id_sha256"]
        need(identity not in ids, "DUPLICATE_RESPONSE")
        ids.add(identity)
    return {"schema": "runproof-evidence-choices/v1", "model": wire.MODEL, "protocol_sha256": version,
            "answers": rows, "issuer_verified": False, "writes_authorized": False}
