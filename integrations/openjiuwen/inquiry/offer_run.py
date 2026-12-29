"""Public replay of a private, bounded host run. A digest does not establish provider identity."""
from . import one_question, offer_cases, offer_citation, offer_contrast, offer_policy, offer_review, wire
from .sources import digest, fields, need


def catalogue(*, same_menu=False, contrast=False, review=False, cite=False, one=False):
    modes = same_menu, contrast, review, cite, one
    need(all(type(v) is bool for v in modes) and sum(modes) <= 1, "UNKNOWN_PROTOCOL")
    if one:
        return one_question.tasks, one_question.protocol
    if cite:
        return offer_citation.tasks, offer_citation.protocol
    if review:
        return offer_review.tasks, offer_review.protocol
    if contrast:
        return offer_contrast.cases, offer_contrast.protocol
    if same_menu:
        return offer_cases.menu_cases, offer_cases.menu_protocol
    return offer_cases.cases, offer_cases.protocol


def question_set(*, same_menu=False, contrast=False, review=False, cite=False, one=False):
    cases, spec = catalogue(same_menu=same_menu, contrast=contrast, review=review, cite=cite, one=one)
    deck = cases()
    version = digest(spec())
    need(len({digest(c.payload()) for c in deck}) == len(deck), "REPEATED_QUESTION")
    return version, deck


def entry(number, position, meter, *, reviewing=False):
    return {"number": number, "items" if reviewing else "position": position, "meter": meter}


def rejection_codes(case):
    return ("TOOL_REPLY", "REVIEW_KEYS", "REVIEW_FINDING", "REVIEW_SOURCE" if case.cite else "REVIEW_QUOTE")


def invalid_reason(task, raw):
    """A coarse diagnostic for a rejected tool reply. Never persist prose or tool arguments."""
    args = offer_policy.arguments(raw, "review_notes" if task.reviewing else "pick")
    if args is None:
        return "TOOL_REPLY"
    if not task.reviewing:
        return "POSITION"
    if set(args) != set("ABC"):
        return "REVIEW_KEYS"
    try:
        task.validate([args[k] for k in "ABC"])
    except ValueError as exc:
        if str(exc) in rejection_codes(task):
            return str(exc)
    return "INVALID_ANSWER"


def check_entry(item, case):
    if isinstance(case, one_question.Task):
        return case.check(item)
    reviewing = isinstance(case, offer_review.Task) and case.reviewing
    key = "items" if reviewing else "position"
    if reviewing and isinstance(case.scene, offer_citation.Scene):
        fields(item, "number", key, "meter", "rejection")
        need(item["rejection"] in rejection_codes(case) if item[key] is None else item["rejection"] is None,
             "REJECTION_CODE")
    else:
        fields(item, "number", key, "meter")
    need(type(item["number"]) is int and item["number"] == case.number, "EXAMPLE_ORDER")
    value = item[key]
    if reviewing:
        if value is not None:
            case.validate(value)
    else:
        need(value is None or type(value) is int and 0 <= value <= 3, "BAD_POSITION")
    wire.check_usage(item["meter"], digest(case.payload()))


def archive(rows, *, same_menu=False, contrast=False, review=False, cite=False, one=False):
    version, deck = question_set(same_menu=same_menu, contrast=contrast, review=review, cite=cite, one=one)
    need(type(rows) is list and len(rows) == len(deck), "INCOMPLETE_TRIAL")
    ids = set()
    for row, case in zip(rows, deck, strict=True):
        check_entry(row, case)
        identity = row["meter"]["response_id_sha256"]
        need(identity not in ids, "DUPLICATE_RESPONSE")
        ids.add(identity)
    schema = "runproof-reviewed-choices/v1" if review else "runproof-evidence-choices/v1"
    if cite:
        schema = "runproof-cited-choices/v1"
    if one:
        schema = one_question.SCHEMA
    return {"schema": schema, "model": wire.MODEL, "protocol_sha256": version,
            "answers": rows, "issuer_verified": False, "writes_authorized": False}
