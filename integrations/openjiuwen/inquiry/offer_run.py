"""Public replay of a private, bounded host run. A digest does not establish provider identity."""
from community.openjiuwen import pick_evidence
from . import offer_cases, offer_contrast, offer_policy, offer_review, wire
from .sources import digest, fields, need


def catalogue(*, same_menu=False, contrast=False, review=False):
    need(type(same_menu) is type(contrast) is type(review) is bool and
         sum((same_menu, contrast, review)) <= 1, "UNKNOWN_PROTOCOL")
    if review:
        return offer_review.tasks, offer_review.protocol
    if contrast:
        return offer_contrast.cases, offer_contrast.protocol
    if same_menu:
        return offer_cases.menu_cases, offer_cases.menu_protocol
    return offer_cases.cases, offer_cases.protocol


def question_set(*, same_menu=False, contrast=False, review=False):
    cases, spec = catalogue(same_menu=same_menu, contrast=contrast, review=review)
    deck = cases()
    version = digest(spec())
    need(len({digest(c.payload()) for c in deck}) == len(deck), "REPEATED_QUESTION")
    return version, deck


def entry(number, position, meter, *, reviewing=False):
    return {"number": number, "items" if reviewing else "position": position, "meter": meter}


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
        pick_evidence.assess(task.scene.notes(), [args[k] for k in "ABC"])
    except ValueError as exc:
        if str(exc) in {"REVIEW_COUNT", "REVIEW_FINDING", "REVIEW_QUOTE"}:
            return str(exc)
    return "INVALID_ANSWER"


def check_entry(item, case):
    reviewing = isinstance(case, offer_review.Task) and case.reviewing
    key = "items" if reviewing else "position"
    fields(item, "number", key, "meter")
    need(type(item["number"]) is int and item["number"] == case.number, "EXAMPLE_ORDER")
    value = item[key]
    if reviewing:
        if value is not None:
            pick_evidence.assess(case.scene.notes(), value)
    else:
        need(value is None or type(value) is int and 0 <= value <= 3, "BAD_POSITION")
    wire.check_usage(item["meter"], digest(case.payload()))


def archive(rows, *, same_menu=False, contrast=False, review=False):
    version, deck = question_set(same_menu=same_menu, contrast=contrast, review=review)
    need(type(rows) is list and len(rows) == len(deck), "INCOMPLETE_TRIAL")
    ids = set()
    for row, case in zip(rows, deck, strict=True):
        check_entry(row, case)
        identity = row["meter"]["response_id_sha256"]
        need(identity not in ids, "DUPLICATE_RESPONSE")
        ids.add(identity)
    schema = "runproof-reviewed-choices/v1" if review else "runproof-evidence-choices/v1"
    return {"schema": schema, "model": wire.MODEL, "protocol_sha256": version,
            "answers": rows, "issuer_verified": False, "writes_authorized": False}
