"""Ask about one synthetic refund. A disputed note is never an original reference."""
import json
from contextlib import nullcontext
from pathlib import Path
import re
import subprocess
import sys

from community.openjiuwen import review_refunds as io
from demo import verify_refunds
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import imports, question_study, refund_origin, refund_question as question, ticket
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, read_bytes, strict
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain


def arguments():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, detail in (
        ("export", "build a private directory for the local desk from a sealed synthetic session"),
        ("check-directory", "compare an exported directory with the original session"),
        ("ask", "ask for a missing reference or recover the original decision-time ticket"),
        ("verify", "rebuild the answer and replay any SDK trace using only the standard library"),
        ("study", "compare ways of selecting a target using fixed synthetic notes and replies"),
        ("check-study", "replay the entire comparison from its original session"),
        ("collect", "find a registered refund's ticket and event file among supplied originals"),
        ("check-collection", "rebuild a collection from the session and all supplied files"),
    ):
        p = modes.add_parser(mode, help=detail, allow_abbrev=False)
        source = p.add_mutually_exclusive_group(required=True)
        source.add_argument("--session", action=io.Once, type=Path)
        p.add_argument("--expect-manifest-sha256", action=io.Once)
        if mode in ("ask", "verify", "collect", "check-collection"):
            p.add_argument("--note", required=True, action=io.Once, help="synthetic handoff, up to 500 characters")
            p.add_argument("--original", action="append", metavar="REFERENCE",
                           help="initiator's R-… alias, events:SHA256 or ticket:SHA256. Up to three must agree.")
        if mode in ("ask", "verify"):
            source.add_argument("--practice", action="store_true", help="use the three illustrative web examples")
            p.add_argument("--ticket", nargs=2, action=io.Once, metavar=("FILE", "SHA256"),
                           help="also check the original ticket bytes against its separately retained digest")
            p.add_argument("--suggestion", action=io.Once, help="untrusted R-… suggestion, never used for selection")
        if mode in ("collect", "check-collection"):
            p.add_argument("--item", type=Path, action="append", default=[], help="one first-round file, repeat in order")
            p.add_argument("--prior", nargs=2, action=io.Once, metavar=("FOLDER", "SHA256"),
                           help="for one reply, also resupply the earlier --item and --original arguments")
            p.add_argument("--add", type=Path, action="append", default=[], help="a file in the reply")
            p.add_argument("--reply-original", action="append", default=[], help="answer a missing registration")
        if mode in ("ask", "study", "collect"):
            p.add_argument("--sdk-python", type=Path, action=io.Once, help="checked keyless SDK venv, requires --out")
        if mode == "check-study":
            p.add_argument("--page", type=Path, action=io.Once, help="also compare the complete offline page")
        if mode == "check-collection":
            p.add_argument("--folder", type=Path, required=True, action=io.Once)
            p.add_argument("--expect-collection-sha256", required=True, action=io.Once)
        elif mode in ("verify", "check-directory", "check-study"):
            p.add_argument("--file", type=Path, required=True, action=io.Once)
            p.add_argument("--expect-sha256", required=True, action=io.Once, help="independently retained file digest")
        else:
            p.add_argument("--out", type=Path, required=mode in ("export", "study", "collect"), action=io.Once,
                           help="fresh directory")
    return parser


def project(session, batch):
    rows = []
    for turn, (_, _, currency, _) in batch.requests.items():
        source, origin = imports.project_refund(session, batch.review, turn)
        closed = batch.by_turn.get(turn)
        rows.append({"source": source, "origin": origin, "currency": currency,
                     "closed_receipt": closed[0] if closed else None})
    return {"schema": question.SCHEMA, "manifest_sha256": batch.review["manifest_sha256"], "rows": rows}


def export(session, pin):
    return project(session, refund_origin.batch(session, pin))


def received(args):
    raw = read_bytes(_plain(args.file.absolute()), 512 * 1024 if args.mode == "check-study" else question.LIMIT)
    doc = strict(raw)
    need(canonical(doc) == raw and digest(doc) == args.expect_sha256, "WRONG_FILE")
    return doc


def output(args):
    if getattr(args, "out", None) is None:
        need(not getattr(args, "sdk_python", None), "SDK_OUTPUT_REQUIRED")
        return None
    folder = _plain(args.out.absolute())
    need(not folder.exists(), "OUTPUT_EXISTS")
    if args.session:
        need(not folder.resolve().is_relative_to(args.session.resolve()), "OUTPUT_INSIDE_INPUT")
    return folder


def run(args):
    folder = output(args)
    pin = args.expect_manifest_sha256
    need((args.session is None) == (pin is None), "SESSION_AND_PIN")
    practice = args.session is None
    batch = None if practice else refund_origin.batch(args.session, pin)
    doc = question.example() if practice else project(args.session, batch)
    directory = question.Directory(doc, practice=practice)

    def recheck():
        if not practice:
            verify_refunds.checked_files(args.session, pin)
        if getattr(args, "ticket", None):
            original, expected = args.ticket
            ticket.load(_plain(Path(original).absolute()), expected)

    if args.mode in ("collect", "check-collection"):
        from demo import refund_collection
        return refund_collection.run(args, directory, folder, recheck)

    if args.mode in ("study", "check-study"):
        from demo.refund_question_view import render
        matrix = list(question_study.groups(doc, batch.review["cases"]))
        if args.mode == "study":
            recheck()
            folder.mkdir(parents=True)
            context = native.session(args.sdk_python, folder / "framework") if args.sdk_python else nullcontext()
            with context as bridge:
                study = question_study.study(directory, matrix, dispatch=bridge.run if bridge else None)
        else:
            study = question_study.study(directory, matrix, replay=received(args))
        page = render(study, matrix)
        check_page = getattr(args, "page", None)
        if check_page:
            need(read_bytes(_plain(check_page.absolute()), 512 * 1024) == page, "PAGE_MISMATCH")
        recheck()
        if folder:
            io.write_new(folder / "index.html", page)
            io.write_new(folder / "study.json", canonical(study))
        return {"status": "COMPARED" if folder else "VERIFIED", "study_sha256": digest(study),
                "page_checked": check_page is not None,
                "sdk_trace": study["scripted_sdk"], "sdk_dispatched": bool(folder and study["scripted_sdk"]),
                "groups": {name: {k: v for k, v in values.items() if k != "trials"}
                           for name, values in study["groups"].items()}}
    if args.mode in ("export", "check-directory"):
        if args.mode == "check-directory":
            need(canonical(received(args)) == canonical(doc), "DIRECTORY_MISMATCH")
        recheck()
        if folder:
            folder.mkdir(parents=True)
            io.write_new(folder / "directory.json", canonical(doc))
        return {"status": "EXPORTED" if folder else "VERIFIED", "directory_sha256": directory.pin,
                "batch_size": len(directory.packets), "manifest_sha256": pin, "issuer_verified": False}

    originals = list(args.original or [])
    if args.ticket:
        recheck()
        originals.append("ticket:" + args.ticket[1])
    check, packet = directory.consult(args.note, originals, args.suggestion)
    proof = None
    if args.mode == "verify":
        proof = received(args)
        need(type(proof) is dict, "ANSWER")
        agent = proof.get("agent")
    elif args.sdk_python and packet is not None:
        recheck()
        folder.mkdir(parents=True)
        with native.session(args.sdk_python, folder / "framework") as bridge:
            agent = bridge.run(packet["entries"][0]["source"])
    else:
        agent = None
    result = question.answer(check, packet, agent)
    if proof is not None:
        need(canonical(proof) == canonical(result), "ANSWER_MISMATCH")
    recheck()
    if folder:
        if agent is None:
            folder.mkdir(parents=True)
        if packet:
            io.write_new(folder / "ticket.json", canonical(packet))
        io.write_new(folder / "answer.json", canonical(result))
    outcome = check | {"answer_sha256": digest(result), "recomputed": proof is not None,
                       "sdk_trace": agent is not None, "sdk_dispatched": proof is None and agent is not None}
    if check["repeated_claim_only"]:
        outcome["caution"] = "Confirm the source independently. The only reference repeats an untrusted claim."
    return outcome


def main(argv=None):
    args = arguments().parse_args(argv)
    try:
        result = run(args)
    except verify_refunds.BadTurn as exc:
        result = {"status": "INVALID", "reason": "SESSION_TURN", "turn": exc.turn}
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_]{2,60}", str(exc)) else "CHECK_INPUT_OR_RUN"
        result = {"status": "INVALID", "reason": code}
    utf8 = getattr(sys.stdout, "encoding", None) in ("utf-8", "utf8")
    print(json.dumps(result | {"writes_authorized": False, "provider_requests": 0},
                     ensure_ascii=not utf8, sort_keys=True))
    if result["status"] == "INVALID":
        return 3
    return 2 if result.get("review") else 0


if __name__ == "__main__":
    raise SystemExit(main())
