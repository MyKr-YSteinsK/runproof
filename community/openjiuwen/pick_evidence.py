"""Read at most one authorized candidate for a checked request. Never transmit a file."""
from pathlib import Path
import sys
import unicodedata

if __package__:
    from . import evidence as desk, reply_evidence as reply
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import evidence as desk
    import reply_evidence as reply

LIMIT = 4 * 1024 * 1024


def distinct(descriptions, position):
    """Compare only the selected note. A different note still needs a byte check."""
    desk.need(type(position) is int and 0 <= position <= len(descriptions), "POSITION")
    if position == 0:
        return True
    keys = [" ".join(unicodedata.normalize("NFKC", s).casefold().split()) for s in descriptions]
    return keys.count(keys[position - 1]) == 1


# The second reader gets the same descriptions, without the first reader's choice.
REVIEW = "runproof-evidence-review/v1"
FINDINGS = ("fits", "unknown", "other_request", "other_time", "other_person",
            "other_event", "derivative", "unrelated")


CITATIONS = "runproof-evidence-citations/v1"


def passages(notes):
    """The custodian marks one boundary per note. Never guess sentence breaks or edit the original."""
    desk.need(type(notes) is list and 2 <= len(notes) <= 16, "REVIEW_COUNT")
    rows = []
    for name, note in zip("ABCDEFGHIJKLMNOP", notes):
        desk.need(type(note) is str and note.isprintable() and note.count("|") == 1, "REVIEW_PARTS")
        parts = note.split(" | ")
        desk.need(len(parts) == 2 and all(1 <= len(s) <= 64 and s == s.strip() and any(c.isalnum() for c in s)
                                         for s in parts), "REVIEW_PARTS")
        rows.append({name + "1": parts[0], name + "2": parts[1]})
    return rows


def resolve_citations(notes, items):
    """Look up each address in its own note, then apply the same checks as for a literal review."""
    rows = passages(notes)
    desk.need(type(items) is list and len(items) == len(rows), "REVIEW_COUNT")
    resolved = []
    for row, item in zip(rows, items, strict=True):
        desk.need(type(item) is dict and set(item) == {"finding", "source"}
                  and item["finding"] in FINDINGS, "REVIEW_FINDING")
        key = item["source"]
        desk.need(type(key) is str and key in row, "REVIEW_SOURCE")
        resolved.append({"finding": item["finding"], "quote": row[key]})
    return resolved


def assess(notes, items):
    """Validate coverage and literal excerpts. The meaning of an excerpt is still a judgement."""
    desk.need(type(items) is list and 2 <= len(notes) == len(items) <= 16, "REVIEW_COUNT")
    fits, uncertain = [], []
    for pos, (note, item) in enumerate(zip(notes, items, strict=True), 1):
        desk.need(type(item) is dict and set(item) == {"finding", "quote"}
                  and item["finding"] in FINDINGS, "REVIEW_FINDING")
        quote = item["quote"]
        desk.need(type(quote) is str and 1 <= len(quote) <= 64 and any(c.isalnum() for c in quote)
                  and quote in note, "REVIEW_QUOTE")
        if item["finding"] == "fits":
            fits.append(pos)
        elif item["finding"] == "unknown":
            uncertain.append(pos)
    if uncertain:
        reason = "UNRESOLVED"
    elif len(fits) > 1:
        reason = "COMPETING_CLAIMS"
    elif not fits:
        reason = "NO_SUPPORT"
    elif not distinct(notes, fits[0]):
        reason = "DUPLICATE_DESCRIPTION"
    else:
        reason = "ONE_SUPPORTED"
    return {"fits": fits, "uncertain": uncertain, "reason": reason,
            "supported_position": fits[0] if reason == "ONE_SUPPORTED" else 0}


def review_position(notes, position, items):
    """An extra check can withhold a proposal. It must never substitute its own choice."""
    desk.need(type(position) is int and 0 <= position <= len(notes), "POSITION")
    decision = assess(notes, items)
    if not position:
        reason = "NO_PROPOSAL"
    elif not distinct(notes, position):
        reason = "DUPLICATE_DESCRIPTION"
    elif decision["supported_position"] and decision["supported_position"] != position:
        reason = "DISAGREEMENT"
    else:
        reason = decision["reason"]
    return {**decision, "reason": reason, "position": position if reason == "ONE_SUPPORTED" else 0}


def offer(book, request, owner, reference, descriptions, *, require_unique=False, require_review=False, cite=False):
    """The trusted caller fixes the allowed positions and keeps the request, register and sources."""
    wanted = desk.check_request(request, book, owner, reference)
    desk.need(len(wanted) == 1 and len(book.selected) == 1, "ONE_ITEM_REQUIRED")
    desk.need(type(descriptions) is list and 1 <= len(descriptions) <= 16, "CANDIDATES")
    desk.need(all(type(s) is str and 1 <= len(s.strip()) <= len(s) <= 240 and s.isprintable()
                  for s in descriptions), "DESCRIPTION")
    desk.need(type(require_unique) is type(require_review) is type(cite) is bool and (not cite or require_review),
              "CHOICE_POLICY")
    question = {"schema": "runproof-evidence-choice/v1", "slot": book.selected[0]["slot"],
                "candidates": descriptions.copy(), "binding": desk.digest(desk.encode([reference, descriptions]))}
    if require_unique or require_review:
        question["require_unique_description"] = True
    if require_review:
        desk.need(len(descriptions) >= 2, "REVIEW_COUNT")
        question["review_rule"] = CITATIONS if cite else REVIEW
        if cite:
            question["passages"] = passages(descriptions)
    return question


def pick(book, request, owner, reference, descriptions, answer, fetch, *, require_unique=False,
         require_review=False, review=None, cite=False):
    """An external answer may point at one position (1-based) or decline (0). Never try another."""
    scope = book, request, owner, reference, descriptions
    policy = {"require_unique": require_unique, "require_review": require_review, "cite": cite}
    topic = offer(*scope, **policy)
    desk.need(require_review == (review is not None), "REVIEW_REQUIRED")
    desk.need(type(answer) is dict and set(answer) == {"question_sha256", "position"}
              and answer["question_sha256"] == desk.digest(desk.encode(topic)), "STALE_SELECTION")
    index = answer["position"]
    desk.need(type(index) is int and 0 <= index <= len(descriptions), "POSITION")
    result = {"question_sha256": answer["question_sha256"], "position": index, "reads": int(index > 0),
              "status": "SKIPPED", "matched_sha256": None, "writes_authorized": False}
    if require_unique or require_review:
        result.update(require_unique_description=True, proposed_position=index)
    if require_review:
        desk.need(type(review) is dict and set(review) == {"question_sha256", "items"}
                  and review["question_sha256"] == result["question_sha256"], "STALE_REVIEW")
        items = review["items"]
        if cite:
            items = resolve_citations(descriptions, items)
            result["citations"] = [dict(row, source=item["source"]) for row, item in
                                   zip(items, review["items"], strict=True)]
        decision = review_position(descriptions, index, items)
        result.update(review=decision, review_sha256=desk.digest(desk.encode(review)))
        if not decision["position"]:
            return {**result, "position": 0, "reads": 0, "reason": decision["reason"]}
    elif require_unique and not distinct(descriptions, index):
        return {**result, "position": 0, "reads": 0, "reason": "DUPLICATE_DESCRIPTION"}
    if index == 0:
        return result
    content = fetch(index)
    desk.need(type(content) is bytes and 0 < len(content) <= LIMIT, "ORIGINAL_SIZE")
    desk.need(offer(*scope, **policy) == topic, "CANDIDATES_CHANGED")
    if require_review:
        desk.need(desk.digest(desk.encode(review)) == result["review_sha256"], "REVIEW_CHANGED")
    wanted = desk.check_request(request, book, owner, reference)
    pin = desk.digest(content)
    if reply.select(book, wanted, [pin])["status"] == "READY":
        return {**result, "status": "MATCH", "matched_sha256": pin}
    # Keep unrelated contents and their fingerprints on the custodian's side.
    return {**result, "status": "WRONG_FILE"}


def parser():
    cli = reply.cli
    root = cli.Parser(description=__doc__, allow_abbrev=False)
    commands = root.add_subparsers(dest="mode", required=True)
    for name in ("offer", "pick"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        reply.request_flags(cmd)
        cmd.add_argument("--candidate", nargs=2, metavar=("DESCRIPTION", "FILE"), action="append", required=True)
        cmd.add_argument("--require-unique-description", action="store_true",
                         help="skip a position with a repeated description without opening any file")
        cmd.add_argument("--require-review", action="store_true",
                         help="require the separate reader to account for every note, including alternatives")
        cmd.add_argument("--cite", action="store_true",
                         help="with --require-review, cite one of two passages per note, separated by ' | '")
        if name == "pick":
            cmd.add_argument("--review-stdin", action=cli.Single, metavar="SHA256",
                             help="independent digest of the exact review JSON on stdin (with --require-review)")
            cmd.add_argument("--expect-offer-sha256", action=cli.Single, required=True)
            cmd.add_argument("--position", type=int, action=cli.Single, required=True, help="1-based, 0 to pass")
            cmd.add_argument("--out", type=Path, action=cli.Single, help="new local reply directory on match only")
            cmd.add_argument("--expect-original-sha256", action=cli.Single, help="required when preparing a reply")
    return root


def execute(args):
    cli = reply.cli
    book = desk.Register.load(cli.read(args.register), args.expect_register_sha256, args.allow_slot)
    request = cli.read(args.request, 4096)
    notes = [text for text, _ in args.candidate]
    scope = book, request, args.owner, args.reference, notes
    policy = {"require_unique": args.require_unique_description, "require_review": args.require_review,
              "cite": args.cite}
    question = offer(*scope, **policy)
    # Bind the local order without touching any candidates. Only the question goes to the chooser.
    paths = [Path(name).absolute() for _, name in args.candidate]
    binding = desk.digest(desk.encode([question, [str(path) for path in paths]]))
    result = {"offer_sha256": binding, "writes_authorized": False, "issuer_verified": False,
              "sent": False, "provider_requests": 0}
    if args.require_review:
        result["question_sha256"] = desk.digest(desk.encode(question))
    if args.mode == "offer":
        return {**result, "status": "OFFERED", "question": question, "reads": 0}
    desk.need(binding == args.expect_offer_sha256, "STALE_OFFER")
    desk.need((args.out is None) == (args.expect_original_sha256 is None), "REPLY_OPTIONS")
    if args.out is not None:
        expected, = desk.check_request(request, book, args.owner, args.reference)
        desk.need(expected == args.expect_original_sha256, "WRONG_ORIGINAL")
        reply.check_destination(args)
    desk.need(args.require_review == (args.review_stdin is not None), "REVIEW_REQUIRED")
    review = None
    if args.require_review:
        # A reader cannot supply a filename for us to open instead of a candidate.
        raw = sys.stdin.buffer.read(32769)
        desk.need(len(raw) <= 32768 and desk.digest(raw) == args.review_stdin, "WRONG_REVIEW")
        review = desk.ledger.plugins.decode(raw)
        desk.need(type(review) is dict, "REVIEW_REQUIRED")
    held = []

    def fetch(index):
        desk.need(not held, "READ_LIMIT")
        held.append(cli.read(paths[index - 1], LIMIT))
        return held[0]

    answer = {"position": args.position, "question_sha256": desk.digest(desk.encode(question))}
    result.update(pick(*scope, answer, fetch, review=review, **policy))
    desk.need(cli.read(args.request, 4096) == request and desk.digest(cli.read(args.register)) == book.sha256,
              "INPUT_CHANGED")
    if args.out is not None and result["status"] == "MATCH":
        # The single requested item is always item 1, regardless of its position in the offer.
        result.update(reply.write_reply(args, [1], {desk.original_name(1): held[0]}))
    return result


def main():
    try:
        result = execute(parser().parse_args())
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        result = reply.cli.invalid(exc)
    print(desk.encode(result).decode("ascii"))
    return {"OFFERED": 0, "MATCH": 0, "SKIPPED": 2, "WRONG_FILE": 2, "INVALID": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
