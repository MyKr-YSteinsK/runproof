"""Locate one permitted copy from a separately pinned, private deposit index before touching any file."""
from pathlib import Path
import re
import sys

if __package__:
    from . import pick_evidence as pick
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import pick_evidence as pick

reply, desk = pick.reply, pick.desk
cli, need = reply.cli, desk.need
SCHEMA = "runproof-evidence-index/v1"
LIMIT = 16 * 1024
KEY = re.compile("[A-Za-z0-9][A-Za-z0-9_-]{0,39}")


def _keys(keys):
    need(type(keys) is list and 1 <= len(keys) <= 16
         and all(type(key) is str and KEY.fullmatch(key) for key in keys)
         and len({key.lower() for key in keys}) == len(keys), "LOCATION_KEYS")


def _inventory(raw, expected):
    need(type(raw) is bytes and 0 < len(raw) <= LIMIT and desk.digest(raw) == expected, "INDEX_PIN")
    value = desk.ledger.plugins.decode(raw)
    need(set(value) == {"schema", "entries"} and value["schema"] == SCHEMA, "INDEX_FIELDS")
    rows = value["entries"]
    need(type(rows) is list and 1 <= len(rows) <= 16 and all(
        type(row) is list and len(row) == 2 and type(row[1]) is str and desk.ledger.PIN.fullmatch(row[1])
        for row in rows), "INDEX_ROWS")
    _keys([row[0] for row in rows])
    return dict(rows)


def _requested(scope):
    book, request, owner, reference = scope
    wanted = desk.check_request(request, book, owner, reference)
    need(len(wanted) == len(book.selected) == 1, "ONE_ITEM_REQUIRED")
    return wanted[0]


def locate(scope, raw, pin, allowed, *, binding=None):
    """Use only deposit metadata. Positions refer to the host's grant, never to file order in the index.

    The host authenticates the request, index and grant separately. It must freeze its local mapping
    for this attempt and change binding whenever that mapping changes.
    """
    target = _requested(scope)
    _keys(allowed)
    need(binding is None or type(binding) is str and desk.ledger.PIN.fullmatch(binding), "LOCAL_BINDING")
    inventory = _inventory(raw, pin)
    candidates = [i for i, key in enumerate(allowed, 1) if inventory.get(key) == target]
    if any(key not in inventory for key in allowed):
        reason = "INCOMPLETE_INDEX"
    elif not candidates:
        reason = "OUTSIDE_GRANT" if target in inventory.values() else "NO_ENTRY"
    elif len(candidates) > 1:
        reason = "MULTIPLE_COPIES"
    else:
        reason = "ONE_ENTRY"
    pos = candidates[0] if reason == "ONE_ENTRY" else 0
    book, _, owner, reference = scope
    token = desk.digest(desk.encode([SCHEMA, reference, book.selected, owner, pin, allowed, binding, pos, reason]))
    return {"position": pos, "reason": reason, "selection_sha256": token, "reads": 0,
            "status": "LOCATED" if pos else "SKIPPED", "writes_authorized": False}


def collect(scope, raw, pin, allowed, expected, fetch, *, binding=None):
    """Require the same preview. A hit permits no fallback, even if the bytes were replaced."""
    preview = locate(scope, raw, pin, allowed, binding=binding)
    need(preview["selection_sha256"] == expected, "STALE_SELECTION")
    if not preview["position"]:
        return preview, None
    offer = pick.offer(*scope, allowed)
    proposal = {"position": preview["position"], "question_sha256": desk.digest(desk.encode(offer))}
    held = []

    def once(position):
        need(not held and position == preview["position"], "READ_LIMIT")
        held.append(fetch(position))
        return held[0]

    outcome = pick.pick(*scope, allowed, proposal, once)
    need(outcome["reads"] == len(held) == 1 and locate(scope, raw, pin, allowed, binding=binding) == preview,
         "INPUT_CHANGED")
    match = outcome["status"] == "MATCH"
    return {**preview, "reads": 1, "status": outcome["status"],
            "reason": "ONE_ENTRY" if match else "WRONG_FILE"}, held[0] if match else None


def parser():
    root = cli.Parser(description=__doc__, allow_abbrev=False)
    modes = root.add_subparsers(dest="mode", required=True)
    for mode in ("locate", "collect"):
        cmd = modes.add_parser(mode, allow_abbrev=False)
        reply.request_flags(cmd)
        cmd.add_argument("--index", type=Path, action=cli.Single, required=True, help="trusted deposit metadata only")
        cmd.add_argument("--expect-index-sha256", action=cli.Single, required=True)
        cmd.add_argument("--candidate", nargs=2, metavar=("KEY", "FILE"), action="append", required=True,
                         help="one explicitly allowed local location")
        if mode == "collect":
            cmd.add_argument("--expect-selection-sha256", action=cli.Single, required=True)
            cmd.add_argument("--out", type=Path, action=cli.Single, help="new directory for a matching reply only")
            cmd.add_argument("--expect-original-sha256", action=cli.Single, help="required with --out")
    return root


def _stamp(path):
    cli.plain(path)
    info = path.lstat()
    need(info.st_nlink == 1, "LINK")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def execute(args):
    allowed = [key for key, _ in args.candidate]
    _keys(allowed)
    # Binding is lexical. Even stat() is reserved for the selected candidate.
    paths = [Path(p).absolute() for _, p in args.candidate]
    metadata = [p.absolute() for p in (args.register, args.request, args.index)]
    need(len(set(paths + metadata)) == len(paths) + 3
         and all(".." not in p.parts for p in paths + metadata), "LOCATION_PATHS")
    binding = desk.digest(desk.encode([str(p) for p in paths]))
    register = cli.read(args.register)
    book = desk.Register.load(register, args.expect_register_sha256, args.allow_slot)
    request = cli.read(args.request, 4096)
    scope = book, request, args.owner, args.reference
    target = _requested(scope)
    index = cli.read(args.index, LIMIT)
    query = scope, index, args.expect_index_sha256, allowed
    opened = {}

    def fetch(i):
        path = paths[i-1]
        opened[path] = _stamp(path)
        return cli.read(path, pick.LIMIT)

    def unchanged():
        need(cli.read(args.register) == register and cli.read(args.request, 4096) == request
             and cli.read(args.index, LIMIT) == index, "INPUT_CHANGED")
        need(all(_stamp(p) == stamp for p, stamp in opened.items()), "CANDIDATE_CHANGED")

    if args.mode == "locate":
        result = locate(*query, binding=binding)
        unchanged()
    else:
        need((args.out is None) == (args.expect_original_sha256 is None), "REPLY_OPTIONS")
        if args.out is not None:
            need(args.expect_original_sha256 == target, "WRONG_ORIGINAL")
            reply.check_destination(args)
        unchanged()
        result, content = collect(*query, args.expect_selection_sha256, fetch, binding=binding)
        unchanged()
        if content is not None and args.out is not None:
            result.update(reply.write_reply(args, [1], {desk.original_name(1): content}))
    return {**result, "issuer_verified": False, "provider_requests": 0, "sent": False}


def main(argv=None):
    try:
        result = execute(parser().parse_args(argv))
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        result = cli.invalid(exc)
    print(desk.encode(result).decode("ascii"))
    return {"LOCATED": 0, "MATCH": 0, "SKIPPED": 2, "WRONG_FILE": 2, "INVALID": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
