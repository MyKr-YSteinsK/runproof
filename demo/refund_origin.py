"""Link a checked pair of finance exports to the original turn of a sealed refund session."""
from contextlib import nullcontext
from pathlib import Path
import json
import re
import subprocess

from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from demo import verify_refunds
from demo.refund_origin_view import render
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import refund_origin as origin
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

need = ledger.need
read = finance.read


def arguments():
    parser = finance.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, label in (
        ("terms", "show the expected finance scope and request without revealing the later receipt"),
        ("compare", "try the correct and the wrong receipt on the same request"),
        ("receive", "compare a separately received finance proof with a verified turn"),
        ("verify", "rebuild a received handoff from both sets of originals without the SDK"),
    ):
        p = modes.add_parser(mode, help=label, allow_abbrev=False)
        p.add_argument("--session", action=finance.Once, type=Path, required=True)
        p.add_argument("--expect-manifest-sha256", action=finance.Once, required=True)
        p.add_argument("--turn", action=finance.Once, type=int, required=True, help="1-based session position")
        p.add_argument("--cap-minor", action=finance.Once, type=int, required=True,
                       help="independently chosen exercise threshold in fen")
        p.add_argument("--ledger", action=finance.Once, help="separately registered ledger, requires --window")
        p.add_argument("--window", action=finance.Once, help="separately registered period, requires --ledger")
        if mode in ("compare", "receive"):
            p.add_argument("--out", action=finance.Once, type=Path, required=True)
        if mode == "compare":
            p.add_argument("--other-turn", action=finance.Once, type=int, required=True)
            engine = p.add_mutually_exclusive_group(required=True)
            engine.add_argument("--sdk-python", type=Path, action=finance.Once)
            engine.add_argument("--portable", action="count", default=0, help="use only standalone plugin commands")
        if mode == "receive":
            p.add_argument("--proof", action=finance.Once, type=Path, required=True)
        if mode in ("receive", "verify"):
            p.add_argument("--expect-report-sha256", action=finance.Once, required=mode == "receive",
                           help="independent finance report hash, required for a single supplied proof")
        if mode == "verify":
            p.add_argument("--folder", action=finance.Once, type=Path, required=True)
            p.add_argument("--expect-link-sha256", action=finance.Once, required=True)
    return parser


def read_proof(folder, pin):
    finance.check_folder(_plain(folder))
    for entry in folder.iterdir():
        _plain(entry)
    return finance.verified(folder, pin)


def verify(folder, expected, selected, statement_pin):
    finance.check_folder(_plain(folder))
    raw = read(_plain(folder / "link.json"))
    need(ledger.digest(raw) == expected, "WRONG_LINK")
    doc = ledger.plugins.decode(raw)
    need(doc.get("schema") == origin.SCHEMA and "control_turn" in doc, "LINK_SCHEMA")
    other = doc["control_turn"]
    slots = ["ledger-1"] if other is None else ["ledger-1", "ledger-2"]
    need({p.name for p in folder.iterdir()} == {"link.json", "index.html", *slots}, "HANDOFF_CONTENTS")
    statements = doc.get("statements")
    need(type(statements) is list and len(statements) == len(slots) and
         all(type(s) is dict and type(s.get("report_sha256")) is str for s in statements), "STATEMENTS")
    if other is None:
        need(statement_pin is not None and statements[0]["report_sha256"] == statement_pin, "FINANCE_PIN")
    else:
        need(statement_pin is None, "UNEXPECTED_FINANCE_PIN")
    proofs = [read_proof(folder / slot, item["report_sha256"]) for slot, item in zip(slots, statements, strict=True)]
    rebuilt = origin.reconcile(selected, proofs, control_turn=other)
    need(ledger.encode(rebuilt) == raw, "LINK_MISMATCH")
    need(render(rebuilt) == read(_plain(folder / "index.html")), "LINK_PAGE")
    return rebuilt


def save(folder, check, proofs):
    page = render(check)
    folder.mkdir()
    for pos, (files, report) in enumerate(proofs, 1):
        finance.write_proof(folder / f"ledger-{pos}", files, report)
    finance.write_new(folder / "index.html", page)
    finance.write_new(folder / "link.json", ledger.encode(check))


def create(args, selected):
    sources = [args.session]
    if args.mode == "receive":
        sources.append(args.proof)
    target = _plain(args.out.absolute())
    need(not target.exists(), "OUTPUT_EXISTS")
    need(not any(target.resolve().is_relative_to(src.resolve()) for src in sources), "OUTPUT_INSIDE_INPUT")
    sdk = False
    if args.mode == "receive":
        proofs = [read_proof(args.proof, args.expect_report_sha256)]
        check = origin.reconcile(selected, proofs)
        target.mkdir(parents=True)
    else:
        inputs = origin.controls(selected, args.other_turn)
        target.mkdir(parents=True)
        sdk = not args.portable
        context = native.session(args.sdk_python, target / "framework") if sdk else nullcontext()
        proofs = []
        with context as bridge:
            invoke = (lambda case: native.run_session(bridge, case)) if sdk else None
            for raw in inputs:
                case = ledger.load_case(raw, ledger.digest(raw["register"]))
                proofs.append((raw, finance.evaluate(raw, case, invoke=invoke)))
        check = origin.reconcile(selected, proofs, control_turn=args.other_turn)
    folder = target / "handoff"
    # The SDK can take time to start. Refuse to hand off if an original changed in the meantime.
    verify_refunds.checked_files(args.session, args.expect_manifest_sha256)
    save(folder, check, proofs)
    return folder, check, native.ENGINE if sdk else finance.PORTABLE


def run(args):
    need(getattr(args, "portable", 0) <= 1, "REPEATED_PORTABLE")
    selected = origin.identify(args.session, args.expect_manifest_sha256, args.turn, args.cap_minor,
                               ledger_id=args.ledger, window=args.window)
    if args.mode == "terms":
        return {"status": "TERMS_ONLY", "terms": selected.terms, "provider_requests": 0,
                "cap_source": "OPERATOR_EXERCISE_INPUT", "writes_authorized": False}
    if args.mode == "verify":
        folder, engine = args.folder, finance.PORTABLE
        check = verify(folder, args.expect_link_sha256, selected, args.expect_report_sha256)
        verify_refunds.checked_files(args.session, args.expect_manifest_sha256)
    else:
        folder, check, engine = create(args, selected)
    result = {"status": "REVIEW_REQUIRED" if check["review"] else "CHECKED", "engine": engine,
              "folder": str(folder), "html": str(folder / "index.html"), "link_sha256": ledger.digest(ledger.encode(check)),
              "turn": check["decision"]["turn"], "finding_at_decision": check["decision"]["finding_at_decision"],
              "original_hold": check["original_hold"], "after_close": check["after_close"]["status"],
              "statements": [{"report_sha256": s["report_sha256"], "ledger_review": s["ledger_review"],
                              "ledger_holds": s["ledger_holds"], "history_block": s["history_block"],
                              "review": s["review"], "issues": s["issues"]} for s in check["statements"]],
              "provider_requests": 0, "writes_authorized": False}
    if args.mode != "verify":
        finance.write_new(args.out / "run.json", ledger.encode(result))
    return result


def main(argv=None):
    args = arguments().parse_args(argv)
    try:
        result = run(args)
    except verify_refunds.BadTurn as exc:
        result = {"status": "INVALID", "reason": "SESSION_TURN", "turn": exc.turn, "writes_authorized": False}
    except (*verify_refunds.ERRORS, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_]{2,60}", str(exc)) else "CHECK_INPUT_OR_RUN"
        result = {"status": "INVALID", "reason": reason, "writes_authorized": False}
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return {"INVALID": 3, "REVIEW_REQUIRED": 2, "CHECKED": 0, "TERMS_ONLY": 0}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
