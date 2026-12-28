"""Public replay of a private, bounded host run. A digest does not establish provider identity."""
from . import offer_cases, offer_contrast, wire
from .sources import digest, fields, need


def catalogue(*, same_menu=False, contrast=False):
    need(type(same_menu) is type(contrast) is bool and not (same_menu and contrast), "UNKNOWN_PROTOCOL")
    if contrast:
        return offer_contrast.cases, offer_contrast.protocol
    if same_menu:
        return offer_cases.menu_cases, offer_cases.menu_protocol
    return offer_cases.cases, offer_cases.protocol


def question_set(*, same_menu=False, contrast=False):
    cases, spec = catalogue(same_menu=same_menu, contrast=contrast)
    deck = cases()
    version = digest(spec())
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


def archive(rows, *, same_menu=False, contrast=False):
    version, deck = question_set(same_menu=same_menu, contrast=contrast)
    need(type(rows) is list and len(rows) == len(deck), "INCOMPLETE_TRIAL")
    ids = set()
    for row, case in zip(rows, deck, strict=True):
        check_entry(row, case)
        identity = row["meter"]["response_id_sha256"]
        need(identity not in ids, "DUPLICATE_RESPONSE")
        ids.add(identity)
    return {"schema": "runproof-evidence-choices/v1", "model": wire.MODEL, "protocol_sha256": version,
            "answers": rows, "issuer_verified": False, "writes_authorized": False}
