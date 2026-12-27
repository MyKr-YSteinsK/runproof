"""Link a checked pair of finance exports to the original turn of a sealed refund session."""
from contextlib import nullcontext
from pathlib import Path
import json
import re
import subprocess
import sys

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
        ("locate", "check a clue or request an independent reference before choosing a refund"),
        ("terms", "show the expected finance scope and request without revealing the later receipt"),
        ("compare", "try the correct and the wrong receipt on the same request"),
        ("inspect", "check raw finance exports against the original request before running the tools"),
        ("receive", "compare a separately received finance proof with a verified turn"),
        ("verify", "rebuild a received handoff from both sets of originals without the SDK"),
        ("trace-example", "compare a match, a shared receipt error and a one-fen approval gap"),
        ("trace", "check a complete joint handoff against its original request"),
        ("verify-trace", "rebuild a trace from the session and both finance histories"),
    ):
        p = modes.add_parser(mode, help=label, allow_abbrev=False)
        p.add_argument("--session", action=finance.Once, type=Path, required=True)
        p.add_argument("--expect-manifest-sha256", action=finance.Once, required=True)
        selector = p.add_mutually_exclusive_group(required=mode != "locate")
        selector.add_argument("--request-id", action=finance.Once, help="request alias from the initiator")
        selector.add_argument("--events-sha256", action=finance.Once, help="independent digest of the original turn events")
        selector.add_argument("--ticket", action=finance.Once, nargs=2, metavar=("FILE", "SHA256"),
                              help="original decision-time refund ticket and its independently kept digest")
        if mode == "locate":
            p.add_argument("--amount-minor", type=int, action=finance.Once)
            p.add_argument("--currency", action=finance.Once)
            p.add_argument("--order", action=finance.Once)
            continue
        selector.add_argument("--turn", action=finance.Once, type=int, help="known 1-based session position")
        p.add_argument("--cap-minor", action=finance.Once, type=int, required=True,
                       help="independently chosen exercise threshold in fen")
        p.add_argument("--ledger", action=finance.Once, help="separately registered ledger, requires --window")
        p.add_argument("--window", action=finance.Once, help="separately registered period, requires --ledger")
        if mode in ("compare", "inspect", "receive", "trace-example", "trace"):
            p.add_argument("--out", action=finance.Once, type=Path, required=True)
        if mode in ("compare", "trace-example", "verify-trace"):
            p.add_argument("--other-turn", action=finance.Once, type=int, required=mode != "verify-trace",
                           help="for an exercise only, the independent turn used as a control")
        if mode == "trace":
            p.add_argument("--joint", action=finance.Once, type=Path, required=True, help="the complete combined/ folder")
        if mode in ("trace", "verify-trace"):
            for key in ("start", "home", "partner", "combined"):
                p.add_argument(f"--expect-{key}-sha256", action=finance.Once, required=mode == "trace",
                               help="required for a received joint handoff, never for an exercise")
        if mode == "verify-trace":
            p.add_argument("--folder", action=finance.Once, type=Path, required=True)
            p.add_argument("--expect-trace-sha256", action=finance.Once, required=True)
        if mode == "inspect":
            p.add_argument("--source", action=finance.Once, type=Path, required=True)
            p.add_argument("--expect-register-sha256", action=finance.Once, required=True)
        if mode in ("compare", "inspect", "trace-example"):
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


def finance_folder(folder):
    finance.check_folder(_plain(folder))
    for entry in folder.iterdir():
        _plain(entry)
    return folder


def read_proof(folder, pin):
    finance_folder(folder)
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


def check_originals(args):
    verify_refunds.checked_files(args.session, args.expect_manifest_sha256)
    if args.ticket:
        path, expected = args.ticket
        need(ledger.digest(read(_plain(Path(path)))) == expected, "TICKET_CHANGED")


def create(args, selected):
    sources = [args.session]
    if args.mode == "receive":
        sources.append(args.proof)
    elif args.mode == "inspect":
        sources.append(args.source)
    target = _plain(args.out.absolute())
    need(not target.exists(), "OUTPUT_EXISTS")
    need(not any(target.resolve().is_relative_to(src.resolve()) for src in sources), "OUTPUT_INSIDE_INPUT")
    sdk = False
    if args.mode == "receive":
        proofs = [read_proof(args.proof, args.expect_report_sha256)]
        check = origin.reconcile(selected, proofs)
        target.mkdir(parents=True)
    else:
        if args.mode == "inspect":
            raw = finance.folder_bytes(finance_folder(args.source))
            case = ledger.load_case(raw, args.expect_register_sha256)
            # Bind the independent business request before starting the SDK or disclosing any rows.
            origin.check_terms(selected, case)
            inputs = [(raw, case)]
        else:
            inputs = [(raw, ledger.load_case(raw, ledger.digest(raw["register"])))
                      for raw in origin.controls(selected, args.other_turn)]
        target.mkdir(parents=True)
        sdk = not args.portable
        context = native.session(args.sdk_python, target / "framework") if sdk else nullcontext()
        proofs = []
        with context as bridge:
            invoke = (lambda case: native.run_session(bridge, case)) if sdk else None
            for raw, case in inputs:
                proofs.append((raw, finance.evaluate(raw, case, invoke=invoke)))
        check = origin.reconcile(selected, proofs, control_turn=getattr(args, "other_turn", None))
        if args.mode == "inspect":
            need(finance.folder_bytes(finance_folder(args.source)) == proofs[0][0], "EXPORT_CHANGED")
    folder = target / "handoff"
    # The SDK can take time to start. Refuse to hand off if an original changed in the meantime.
    check_originals(args)
    save(folder, check, proofs)
    return folder, check, native.ENGINE if sdk else finance.PORTABLE


def run(args):
    need(getattr(args, "portable", 0) <= 1, "REPEATED_PORTABLE")
    reference = {"request_id": args.request_id, "events_sha256": args.events_sha256}
    if args.ticket:
        reference["original_ticket"] = (_plain(Path(args.ticket[0])), args.ticket[1])
    if args.mode == "locate":
        result = origin.locate(args.session, args.expect_manifest_sha256, amount_minor=args.amount_minor,
                               currency=args.currency, order=args.order, **reference)
        check_originals(args)
        return result | {"provider_requests": 0, "writes_authorized": False}
    selected = origin.identify(args.session, args.expect_manifest_sha256, args.turn, args.cap_minor,
                               ledger_id=args.ledger, window=args.window, **reference)
    if args.mode in ("trace-example", "trace", "verify-trace"):
        from demo import refund_trace
        return refund_trace.run(args, selected, check_originals)
    if args.mode == "terms":
        check_originals(args)
        return {"status": "TERMS_ONLY", "terms": selected.terms, "provider_requests": 0,
                "cap_source": "OPERATOR_EXERCISE_INPUT", "writes_authorized": False}
    if args.mode == "verify":
        folder, engine = args.folder, finance.PORTABLE
        check = verify(folder, args.expect_link_sha256, selected, args.expect_report_sha256)
        check_originals(args)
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
    if args.ticket:
        result["ticket_sha256"] = args.ticket[1]
    if args.mode == "inspect":
        result["calls"] = check["statements"][0]["calls"]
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
    unicode_question = "question" in result and getattr(sys.stdout, "encoding", None) in (None, "utf-8", "utf8")
    print(json.dumps(result, sort_keys=True, ensure_ascii=not unicode_question))
    return {"INVALID": 3, "REVIEW_REQUIRED": 2, "REFERENCE_REQUIRED": 2,
            "CHECKED": 0, "TERMS_ONLY": 0, "LOCATED": 0}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
