"""Pick one original at a time. Only the explicit live command may contact DeepSeek."""
from pathlib import Path
import re
import sys

from community.openjiuwen import review_refunds as io
from demo import evidence_practice, refund_case, refund_relay_files as files, refund_trial
from integrations.jiuwenswarm.saved_files import PreparationError
from integrations.openjiuwen.inquiry import budget, offer_run
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need


def arguments():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="command", required=True)
    practice = modes.add_parser("practice", help="open a new offline exercise", allow_abbrev=False)
    practice.add_argument("--out", type=Path, action=io.Once)
    kind = practice.add_mutually_exclusive_group()
    kind.add_argument("--contrast", action="store_true", help="one decisive clue, two conflicting claims")
    kind.add_argument("--review", action="store_true", help="compare a first choice with a separate reading")
    kind.add_argument("--cite", action="store_true", help="compare exact quotes with passage references")
    practice.add_argument("--sdk-python", type=Path, action=io.Once, help="verified local SDK, offline")
    practice.add_argument("--record", nargs=2, action=io.Once, metavar=("ARCHIVE", "SHA256"),
                          help="copy the answer file under .local and supply its independent digest")
    check = modes.add_parser("check", help="rebuild the exercise offline", allow_abbrev=False)
    check.add_argument("folder", type=Path)
    check.add_argument("pin")
    check.add_argument("--choice", nargs=2, action=io.Once, metavar=("FILE", "SHA256"),
                       help="verify one downloaded decision against this exercise")
    receipt = modes.add_parser("verify-choice", help="replay one download with the bundled answers", allow_abbrev=False)
    receipt.add_argument("choice", nargs=2, metavar="FILE_OR_SHA256", help="receipt file followed by its SHA-256")
    for mode in (practice, check, receipt):
        refund_case.display_options(mode)
    protocol = modes.add_parser("protocol", help="inspect all synthetic prompts and the protocol digest",
                                allow_abbrev=False)
    live = modes.add_parser("live", help="paid, synthetic catalogue only, no automatic retry", allow_abbrev=False)
    live.add_argument("--budget-pin", required=True, action=io.Once)
    live.add_argument("--protocol-sha256", required=True, action=io.Once)
    live.add_argument("--first", type=int, required=True, action=io.Once)
    live.add_argument("--max-requests", type=int, required=True, action=io.Once)
    live.add_argument("--out", type=Path, required=True, action=io.Once)
    pack = modes.add_parser("combine", help="combine each recorded choice once, offline", allow_abbrev=False)
    pack.add_argument("--batch", type=Path, action="append", required=True)
    pack.add_argument("--out", type=Path, action=io.Once, required=True)
    for mode in (protocol, live, pack):
        group = mode.add_mutually_exclusive_group()
        group.add_argument("--same-menu", action="store_true", help="hold three descriptions fixed, change the request")
        group.add_argument("--contrast", action="store_true", help="distinguish near-identical claims or defer")
        group.add_argument("--review", action="store_true", help="pair each choice with a separate review of every note")
        group.add_argument("--cite", action="store_true", help="same notes, literal and location reviews")
        group.add_argument("--one-question", dest="one", action="store_true", help="one available filing detail")
        group.add_argument("--question-range", dest="ranges", action="store_true",
                           help="identify possible topics, without choosing a question or supplying an answer")
    return parser


def menu(args):
    return {"same_menu": args.same_menu, "contrast": args.contrast, "review": args.review, "cite": args.cite,
            "one": args.one, "ranges": args.ranges}


def sample(args, progress):
    version, deck = offer_run.question_set(**menu(args))
    first, count = args.first, args.max_requests
    need(version == args.protocol_sha256 and PIN.fullmatch(args.budget_pin), "WRONG_PIN")
    need(1 <= first and 1 <= count <= 8 and first + count - 1 <= len(deck), "BATCH_RANGE")
    questions = deck[first - 1:first - 1 + count]
    target = evidence_practice.destination(args.out)
    target.mkdir()
    progress.update(folder=str(target), saved=0)
    with budget.batch(args.budget_pin, count) as batch:
        need(not any(digest(c.payload()) in batch.wires for c in questions), "ALREADY_ASKED")
        for case in questions:
            progress["question"] = case.number
            answer, meter = batch.pick(case.number, **menu(args))
            note = args.one or args.ranges
            if (args.review or args.cite or note) and answer is None:
                progress["rejections"] = batch.rejections.copy()
            if note:
                row = {"number": case.number, "advice": answer, "meter": meter}
            else:
                row = offer_run.entry(case.number, answer, meter, reviewing=args.cite or (args.review and case.reviewing))
            if args.cite or note:
                row["rejection"] = batch.rejections[-1]["reason"] if answer is None else None
            offer_run.check_entry(row, case)
            io.write_new(target / f"{case.number:02}.json", canonical(row))
            progress["saved"] += 1
    return {"status": "SAMPLED", **progress, "requests": batch.count,
            "peak_nano_cny": batch.spent, "protocol_sha256": version}


def combine(args):
    rows = {}
    _, deck = offer_run.question_set(**menu(args))
    need(1 <= len(args.batch) <= len(deck), "BATCH_COUNT")
    for directory in args.batch:
        for path in files.directory(directory).iterdir():
            need(re.fullmatch(r"[0-9]{2}\.json", path.name), "UNEXPECTED_FILE")
            index = int(path.stem)
            need(1 <= index <= len(deck) and index not in rows, "DUPLICATE_EXAMPLE")
            rows[index] = refund_trial.read_json(files.read(path, 8192))
    saved = offer_run.archive([rows[n] for n in sorted(rows)], **menu(args))
    target = files.destination(args.out, args.batch)
    io.write_new(target, canonical(saved))
    need(files.read(target, 1 << 20) == canonical(saved), "RECORD_CHANGED")
    return {"status": "RECORDED", "file": str(target), "sha256": digest(saved), "provider_requests": 0}


def execute(args, progress):
    if args.command == "protocol":
        pin, deck = offer_run.question_set(**menu(args))
        _, spec = offer_run.catalogue(**menu(args))
        protocol = spec()
        return {"status": "PROTOCOL", "protocol_sha256": pin, "protocol": protocol,
                "prompts": [c.payload() for c in deck], "provider_requests": 0}
    if args.command == "live":
        return sample(args, progress)
    if args.command == "combine":
        return combine(args)
    return evidence_practice.run(args, progress)


def main(argv=None):
    args = arguments().parse_args(argv)
    progress = {"writes_authorized": False, "issuer_verified": False, "synthetic": True}
    try:
        result = execute(args, progress)
    except Exception as exc:
        # Network, SDK and filesystem exceptions must not leak a path, key or response.
        why = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z0-9_]{2,64}", str(exc)) else "CHECK_INPUT"
        if (type(exc) is PreparationError and args.command in ("practice", "check", "verify-choice")
                and str(exc) in ("RECEIVED_DIRECTORY_SCOPE", "RECEIVED_DIRECTORY_INVALID")):
            why = str(exc)
            progress["hint"] = ("Use a regular file or folder under .local in this project. Keep the original digest."
                                if args.en else "请把文件或目录的普通副本放在本项目的 .local 下，沿用独立取得的指纹。")
        print(canonical({**progress, "status": "STOPPED", "reason": why}).decode(), file=sys.stderr)
        return 3
    if args.command not in ("practice", "check", "verify-choice") or args.json:
        print(canonical({**progress, **result}).decode())
    else:
        evidence_practice.describe(result, args.en)
    return 2 if result["status"] in ("PRACTICE_SAVED", "PRACTICE_CHECKED", "CHOICE_CHECKED") else 0


if __name__ == "__main__":
    raise SystemExit(main())
