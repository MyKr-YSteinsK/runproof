"""Match one original request against a custodian's explicit local scope. Never send files."""
import os
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import review_evidence as cli
else:
    from . import review_evidence as cli

desk, need, encode, digest = cli.desk, cli.need, cli.encode, cli.digest


def request_flags(cmd):
    cmd.add_argument("--register", required=True, type=Path, action=cli.Single)
    cmd.add_argument("--expect-register-sha256", required=True, action=cli.Single)
    cmd.add_argument("--owner", required=True, action=cli.Single, help="confirmed custodian, not inferred")
    cmd.add_argument("--allow-slot", required=True, action="append", help="independently permitted row")
    cmd.add_argument("--request", required=True, type=Path, action=cli.Single)
    cmd.add_argument("--reference", required=True, action=cli.Single, help="separately confirmed issued reference")


def parser():
    p = cli.Parser(description=__doc__, allow_abbrev=False)
    modes = p.add_subparsers(dest="mode", required=True)
    for mode in ("check", "prepare"):
        cmd = modes.add_parser(mode, allow_abbrev=False)
        request_flags(cmd)
        cmd.add_argument("--file", type=Path, default=[], action="append", help="approved local candidate to check")
        if mode == "prepare":
            cmd.add_argument("--expect-selection-sha256", required=True, action=cli.Single)
            cmd.add_argument("--out", required=True, type=Path, action=cli.Single, help="new local reply directory")
    return p


def select(book, requested, files):
    """Keep candidate positions local. Retain only the first match, in request order."""
    matches, copies, excluded = {}, [], []
    for i, pin in enumerate(files, 1):
        if pin not in requested:
            reason = "NOT_REQUESTED" if pin in book.wanted else "OTHER_SLOT" if pin in book.locations else "UNLISTED"
            excluded.append({"file": i, "reason": reason})
        elif pin in matches:
            copies.append({"file": i, "copy_of": matches[pin]})
        else:
            matches[pin] = i
    selected, missing = [], []
    for item, pin in enumerate(requested, 1):
        if pin in matches:
            selected.append({"item": item, "file": matches[pin], "rows": book.locations[pin]})
        else:
            missing.append({"item": item, "rows": book.locations[pin]})
    status = "NONE_AVAILABLE" if not selected else "PARTIAL" if missing else "READY"
    return {"status": status, "selected": selected, "missing": missing, "copies": copies, "excluded": excluded}


def check_destination(args):
    cli.plain(args.out.parent, directory=True)
    need(not os.path.lexists(args.out), "OUTPUT_EXISTS")
    parent = args.request.parent.resolve()
    if args.out.resolve().is_relative_to(parent):
        need(not os.path.lexists(parent / "report.json"), "INSIDE_PRIOR")


def write_reply(args, positions, payload):
    need(set(payload) == {desk.original_name(i) for i in positions}, "REPLY_POSITION")
    raw = desk.manifest(args.reference, positions)
    args.out.mkdir(mode=0o700)
    for name, data in payload.items():
        with (args.out / name).open("xb") as stream:
            stream.write(data)
    cli.check_output(args.out, payload, limit=16 * cli.MIB)
    # A failure before this point never leaves a complete manifest.
    with (args.out / "reply.json").open("xb") as stream:
        stream.write(raw)
    cli.check_output(args.out, {**payload, "reply.json": raw}, limit=16 * cli.MIB)
    return {"reply_sha256": digest(raw), "files": list(payload)}


def prepare(args, selection, pins, check_inputs):
    need(selection["selected"], "NO_MATCH")
    need(selection["selection_sha256"] == args.expect_selection_sha256, "SELECTION_CHANGED")
    check_destination(args)
    # Hold only the approved bytes. Never copy from a path supplied inside a request.
    payload = {}
    for match in selection["selected"]:
        i = match["file"] - 1
        data = cli.read(args.file[i], 16 * cli.MIB)
        need(digest(data) == pins[i], "INPUT_CHANGED")
        payload[desk.original_name(match["item"])] = data
    check_inputs()
    return write_reply(args, [item["item"] for item in selection["selected"]], payload)


def execute(args):
    book = desk.Register.load(cli.read(args.register), args.expect_register_sha256, args.allow_slot)
    request = cli.read(args.request, 4096)
    requested = desk.check_request(request, book, args.owner, args.reference)
    pins = cli.inventory(args.file)
    result = select(book, requested, pins)
    result["selection_sha256"] = digest(encode([args.reference, args.owner, book.selected, pins, result]))

    def recheck():
        need(digest(cli.read(args.register)) == book.sha256 and cli.read(args.request, 4096) == request
             and cli.inventory(args.file) == pins, "INPUT_CHANGED")

    if args.mode == "prepare":
        result.update(prepare(args, result, pins, recheck))
    else:
        recheck()
    return {**result, "operation": args.mode, "owner": args.owner, "sent": False, "issuer_verified": False,
            "provider_requests": 0, "writes_authorized": False}


def main():
    try:
        result = execute(parser().parse_args())
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        result = cli.invalid(exc)
    print(encode(result).decode("ascii"))
    return {"READY": 0, "PARTIAL": 2, "NONE_AVAILABLE": 2, "INVALID": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
