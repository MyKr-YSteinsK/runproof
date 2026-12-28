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


def offer(book, request, owner, reference, descriptions, *, require_unique=False):
    """The trusted caller fixes the allowed positions and keeps the request, register and sources."""
    wanted = desk.check_request(request, book, owner, reference)
    desk.need(len(wanted) == 1 and len(book.selected) == 1, "ONE_ITEM_REQUIRED")
    desk.need(type(descriptions) is list and 1 <= len(descriptions) <= 16, "CANDIDATES")
    desk.need(all(type(s) is str and 1 <= len(s.strip()) <= len(s) <= 240 and s.isprintable()
                  for s in descriptions), "DESCRIPTION")
    desk.need(type(require_unique) is bool, "CHOICE_POLICY")
    question = {"schema": "runproof-evidence-choice/v1", "slot": book.selected[0]["slot"],
                "candidates": descriptions.copy(), "binding": desk.digest(desk.encode([reference, descriptions]))}
    if require_unique:
        question["require_unique_description"] = True
    return question


def pick(book, request, owner, reference, descriptions, answer, fetch, *, require_unique=False):
    """An external answer may point at one position (1-based) or decline (0). Never try another."""
    scope = book, request, owner, reference, descriptions
    topic = offer(*scope, require_unique=require_unique)
    desk.need(type(answer) is dict and set(answer) == {"question_sha256", "position"}
              and answer["question_sha256"] == desk.digest(desk.encode(topic)), "STALE_SELECTION")
    index = answer["position"]
    desk.need(type(index) is int and 0 <= index <= len(descriptions), "POSITION")
    result = {"question_sha256": answer["question_sha256"], "position": index, "reads": int(index > 0),
              "status": "SKIPPED", "matched_sha256": None, "writes_authorized": False}
    if require_unique:
        result.update(require_unique_description=True, proposed_position=index)
        if not distinct(descriptions, index):
            return {**result, "position": 0, "reads": 0, "reason": "DUPLICATE_DESCRIPTION"}
    if index == 0:
        return result
    content = fetch(index)
    desk.need(type(content) is bytes and 0 < len(content) <= LIMIT, "ORIGINAL_SIZE")
    desk.need(offer(*scope, require_unique=require_unique) == topic, "CANDIDATES_CHANGED")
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
        if name == "pick":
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
    question = offer(*scope, require_unique=args.require_unique_description)
    # Bind the local order without touching any candidates. Only the question goes to the chooser.
    paths = [Path(name).absolute() for _, name in args.candidate]
    binding = desk.digest(desk.encode([question, [str(path) for path in paths]]))
    result = {"offer_sha256": binding, "writes_authorized": False, "issuer_verified": False,
              "sent": False, "provider_requests": 0}
    if args.mode == "offer":
        return {**result, "status": "OFFERED", "question": question, "reads": 0}
    desk.need(binding == args.expect_offer_sha256, "STALE_OFFER")
    desk.need((args.out is None) == (args.expect_original_sha256 is None), "REPLY_OPTIONS")
    if args.out is not None:
        expected, = desk.check_request(request, book, args.owner, args.reference)
        desk.need(expected == args.expect_original_sha256, "WRONG_ORIGINAL")
        reply.check_destination(args)
    held = []

    def fetch(index):
        desk.need(not held, "READ_LIMIT")
        held.append(cli.read(paths[index - 1], LIMIT))
        return held[0]

    answer = {"position": args.position, "question_sha256": desk.digest(desk.encode(question))}
    result.update(pick(*scope, answer, fetch, require_unique=args.require_unique_description))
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
