"""Check why an earlier export lacked a refund. All inputs are local and read-only."""
import json
from pathlib import Path
import re
import subprocess
import sys

if __package__:
    from . import refund_cutoff as cutoff, review_refunds as original
    from .refund_cutoff_view import render
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refund_cutoff as cutoff
    import review_refunds as original
    from refund_cutoff_view import render

ledger = original.ledger
need = ledger.need


def investigate(raw, report, journal, journal_pin, *, invoke=None):
    case = ledger.load_case(raw, report["files"]["register"])
    need(type(journal_pin) is str and ledger.PIN.fullmatch(journal_pin), "JOURNAL_PIN")
    if journal is None:
        audit = cutoff.assemble(report, journal_pin)
        return audit, render(case, None, audit)
    source, files, projected = cutoff.journal_case(journal, journal_pin, case["register"])
    diff = cutoff.compare(case, source, projected)
    projection = original.evaluate(files, projected, invoke=invoke)
    audit = cutoff.assemble(report, journal_pin, diff, projection)
    return audit, render(case, source, audit)


def sample(through, approved):
    """A synthetic exercise. Dispatch and journal use separate literal inputs."""
    raw = ledger.example(5000, "same")
    reg = ledger.plugins.decode(raw["register"])
    old = ledger.plugins.decode(raw["previous"])
    raw["previous"] = ledger.encode(dict(old, receipts=old["receipts"][:1]))
    reg["previous"]["sha256"] = ledger.digest(raw["previous"])
    raw["register"] = ledger.encode(reg)
    document = {
        "schema": cutoff.JOURNAL, "ledger": "SHOP7", "window": "DAY1",
        "approval": {"reference": "APP7", "orders": [["ORDER7", "CNY", approved]],
                     "requests": [["Q1", "ORDER7", "CNY", 2500], ["Q2", "ORDER7", "CNY", 2500]]},
        "checkpoints": {"previous": {"revision": 1, "through": through}, "current": {"revision": 2, "through": 3}},
        "entries": [[1, "R1", "Q1", "ORDER7", "CNY", 2500], [2, "R2", "Q2", "ORDER7", "CNY", 2500],
                    [3, "R1", "Q1", "ORDER7", "CNY", 2500]],
    }
    return raw, ledger.encode(document)


def save(folder, raw, report, journal, audit, page):
    folder.mkdir()
    original.write_proof(folder / "registered", raw, report)
    if journal is not None:
        original.write_new(folder / "journal.json", journal)
    original.write_new(folder / "index.html", page)
    original.write_new(folder / "audit.json", ledger.encode(audit))


def verified_snapshot(folder, report_pin, journal_pin, audit_pin):
    original.check_folder(folder)
    names = {"audit.json", "index.html", "registered"}
    present = {path.name for path in folder.iterdir()}
    need(present == names or present == names | {"journal.json"}, "AUDIT_FILES")
    record = original.read(folder / "audit.json")
    need(ledger.digest(record) == audit_pin, "WRONG_AUDIT")
    raw, report = original.verified(folder / "registered", report_pin)
    journal = original.read(folder / "journal.json") if "journal.json" in present else None
    audit, page = investigate(raw, report, journal, journal_pin)
    need(ledger.encode(audit) == record, "AUDIT_MISMATCH")
    need(page == original.read(folder / "index.html", 1024 * 1024), "PAGE_MISMATCH")
    return raw, report, journal, audit, page


def verify(folder, report_pin, journal_pin, audit_pin):
    return verified_snapshot(folder, report_pin, journal_pin, audit_pin)[3]


def receipt(folder, audit, engine):
    trace = audit["projection"]["trace"] if audit["projection"] else []
    analysis = audit["comparison"]
    findings = {slot: [item for item in data["rows"] if item["flags"]]
                for slot, data in analysis["exports"].items()} if analysis else None
    return {"status": "REVIEW_REQUIRED" if audit["review"] else "CHECKED", "reasons": audit["reasons"],
            "findings": findings, "missing_exports": audit["original_assessment"]["missing"],
            "approval_differences": analysis["approval_differences"] if analysis else None,
            "journal_totals": audit["projection"]["assessment"]["totals"] if trace else None,
            "folder": str(folder), "html": str(folder / "index.html"), "report_sha256": audit["report_sha256"],
            "journal_sha256": audit["journal_sha256"], "audit_sha256": ledger.digest(ledger.encode(audit)),
            "projection_engine": engine if trace else None, "projection_calls": [s["tool"] for s in trace],
            "provider_requests": 0, "writes_authorized": False}


def execute(args, native=None):
    if args.mode in ("combine", "verify-combined", "split-example"):
        try:
            if __package__:
                from . import refund_combined
            else:
                import refund_combined
        except ImportError:
            raise ValueError("COMBINED_FILES_REQUIRED") from None
        return refund_combined.execute(args, native)
    if args.mode in ("practice", "resume", "verify-progress"):
        # The original ten-file receiver does not depend on the continuation modules.
        try:
            if __package__:
                from . import refund_progress
            else:
                import refund_progress
        except ImportError:
            raise ValueError("PROGRESS_FILES_REQUIRED") from None
        return refund_progress.execute(args, native)
    if args.mode == "verify":
        audit = verify(args.folder, args.expect_report_sha256, args.expect_journal_sha256, args.expect_audit_sha256)
        return receipt(args.folder, audit, original.PORTABLE)
    out = args.out
    need(not out.is_symlink() and not out.exists(), "OUTPUT_EXISTS")
    if args.mode == "example":
        need(0 < args.approved_minor <= 10**12, "MINOR_UNITS")
        raw, journal = sample(args.through, args.approved_minor)
        pin = ledger.digest(journal)
        case = ledger.load_case(raw, ledger.digest(raw["register"]))
        report = original.evaluate(raw, case)
    else:
        need(not out.resolve().is_relative_to(args.folder.resolve()), "OUTPUT_INSIDE_INPUT")
        pin = args.expect_journal_sha256
        journal = original.read(args.journal) if args.journal else None
        if journal is not None:
            need(ledger.digest(journal) == pin, "WRONG_JOURNAL")
        raw, report = original.verified(args.folder, args.expect_report_sha256)

    def run(projection):
        out.mkdir(parents=True)
        return native.run(args.sdk_python, out / "framework", projection)

    audit, page = investigate(raw, report, journal, pin, invoke=run if native else None)
    if not native or journal is None:
        out.mkdir(parents=True)
    folder = out / "audit"
    save(folder, raw, report, journal, audit, page)
    result = receipt(folder, audit, native.ENGINE if native else original.PORTABLE)
    original.write_new(out / "run.json", ledger.encode(result))
    return result


def arguments(with_agent):
    parser = original.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    example = modes.add_parser("example", allow_abbrev=False, help="change the previous cutoff or approved cap")
    example.add_argument("--through", type=int, choices=(1, 2), action=original.Once, required=True)
    example.add_argument("--approved-minor", type=int, action=original.Once, required=True, help="approved cap in fen")
    check = modes.add_parser("check", allow_abbrev=False, help="compare a verified review with the finance original")
    check.add_argument("--journal", type=Path, action=original.Once, help="omit only if awaiting the exact file")
    verify_cli = modes.add_parser("verify", allow_abbrev=False, help="rebuild the audit from both original sources")
    verify_cli.add_argument("--expect-audit-sha256", action=original.Once, required=True)
    for mode in (check, verify_cli):
        mode.add_argument("--folder", type=Path, action=original.Once, required=True,
                          help="original proof folder" if mode is check else "received audit folder")
        mode.add_argument("--expect-report-sha256", action=original.Once, required=True)
        mode.add_argument("--expect-journal-sha256", action=original.Once, required=True)
    practice = modes.add_parser("practice", allow_abbrev=False, help="create a register and three separate originals")
    practice.add_argument("--approved-minor", type=int, action=original.Once, required=True)
    practice.add_argument("--out", type=Path, action=original.Once, required=True)
    resume = modes.add_parser("resume", allow_abbrev=False, help="continue a pinned audit without changing the request")
    resume.add_argument("--original", type=Path, action="append", required=True, help="one new original, repeat up to three times")
    progress = modes.add_parser("verify-progress", allow_abbrev=False, help="replay each delivery from the original audit")
    for mode in (progress, resume):
        mode.add_argument("--folder", type=Path, action=original.Once, required=True)
        mode.add_argument("--expect-start-sha256", action=original.Once, required=True,
                          help="the independently retained initial audit digest")
        mode.add_argument("--expect-progress-sha256", action=original.Once, required=mode is progress,
                          help="required when reading a previous progress folder")
    split = modes.add_parser("split-example", allow_abbrev=False, help="compare two synthetic partial handoffs")
    split.add_argument("--scenario", choices=("same", "swapped"), action=original.Once, required=True)
    combine = modes.add_parser("combine", allow_abbrev=False, help="receive another verified handoff with the same start")
    verify_combined = modes.add_parser("verify-combined", allow_abbrev=False, help="rebuild both sources and their joint findings")
    for role in ("home", "partner"):
        combine.add_argument("--" + role, nargs=2, metavar=("FOLDER", "SHA256"), action=original.Once, required=True)
        verify_combined.add_argument("--expect-" + role + "-sha256", action=original.Once, required=True)
    for mode in (combine, verify_combined):
        mode.add_argument("--expect-start-sha256", action=original.Once, required=True)
    verify_combined.add_argument("--folder", type=Path, action=original.Once, required=True)
    verify_combined.add_argument("--expect-combined-sha256", action=original.Once, required=True)
    for mode in (example, check, resume, split, combine):
        mode.add_argument("--out", type=Path, action=original.Once, required=True)
        if with_agent:
            mode.add_argument("--sdk-python", type=Path, action=original.Once, required=True)
    return parser.parse_args()


def main(native=None):
    args = arguments(native is not None)
    try:
        result = execute(args, native)
    except (ValueError, OSError, RecursionError, OverflowError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_]{2,60}", str(exc)) else "CHECK_INPUT_OR_RUN"
        result = {"status": "INVALID", "reason": reason, "writes_authorized": False}
        if getattr(exc, "input_number", None):
            result["input_number"] = exc.input_number
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return {"INVALID": 3, "REVIEW_REQUIRED": 2, "CHECKED": 0}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
