"""Check multiple original refund tickets against one sealed session. Never issue a refund."""
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

from community.openjiuwen import refund_ledger as ledger, review_refunds as finance
from demo import refund_origin as single, verify_refunds
from demo.refund_batch_view import render
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import imports, refund_origin as origin, roster, ticket
from integrations.openjiuwen.inquiry.sources import canonical, digest, need
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain as plain

FORMAT = "runproof-refund-batch/v1"
ERRORS = (*verify_refunds.ERRORS, subprocess.SubprocessError)


@dataclass
class Intake:
    position: int
    ticket: Path
    ticket_pin: str
    folder: Path
    raw: dict
    case: dict


class BadItem(ValueError):
    def __init__(self, position, error):
        super().__init__(str(error))
        self.position = position
        self.error = error


@contextmanager
def item(position):
    try:
        yield
    except ERRORS as exc:
        raise BadItem(position, exc) from exc


def arguments():
    parser = finance.Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, help_text in (
        ("sample", "prepare synthetic tickets and finance exports for two comparable turns"),
        ("inspect", "check every supplied pair and account for every turn in the original session"),
        ("verify", "rebuild the whole batch on a second machine, without the SDK"),
    ):
        p = modes.add_parser(mode, help=help_text, allow_abbrev=False)
        p.add_argument("--session", action=finance.Once, type=Path, required=True)
        p.add_argument("--expect-manifest-sha256", action=finance.Once, required=True)
        p.add_argument("--cap-minor", action=finance.Once, required=True, type=int,
                       help="independent per-order exercise cap in fen for each check")
        p.add_argument("--ledger", action=finance.Once)
        p.add_argument("--window", action=finance.Once)
        if mode == "verify":
            p.add_argument("--folder", type=Path, required=True, action=finance.Once)
            p.add_argument("--expect-batch-sha256", required=True, action=finance.Once)
            p.add_argument("--expected", nargs=3, action="append", required=True,
                           metavar=("TICKET_SHA256", "REGISTER_SHA256", "REPORT_SHA256"),
                           help="repeat the independently retained pins for every received item")
            continue
        p.add_argument("--out", type=Path, required=True, action=finance.Once)
        if mode == "sample":
            p.add_argument("--turns", nargs=2, type=int, action=finance.Once, metavar=("FIRST", "SECOND"))
            p.add_argument("--variant", choices=("wrong", "aligned", "missing"), action=finance.Once, required=True)
        else:
            p.add_argument("--item", nargs=4, action="append", required=True,
                           metavar=("TICKET", "TICKET_SHA256", "EXPORTS", "REGISTER_SHA256"),
                           help="repeat for each received request, in any order")
            engine = p.add_mutually_exclusive_group(required=True)
            engine.add_argument("--portable", action="count", default=0)
            engine.add_argument("--sdk-python", type=Path, action=finance.Once)
    return parser


def inventory(args):
    """The session determines the population. Finance can only supply records for those requests."""
    origin.check_scope(args.cap_minor, args.ledger, args.window)
    verified = origin.batch(args.session, args.expect_manifest_sha256)
    originals = [imports.project_refund(args.session, verified.review, n) for n in verified.requests]
    stock, _ = roster.assemble(originals)
    expected = {row["ticket"]: row["turn"] for row in stock["items"]}
    selected = {n: origin.from_batch(verified, n, args.cap_minor, args.ledger, args.window)
                for n in verified.requests}
    return originals, digest(stock), expected, selected


def check_originals(args, entries):
    verify_refunds.checked_files(args.session, args.expect_manifest_sha256)
    for entry in entries.values():
        with item(entry.position):
            need(ledger.digest(finance.read(plain(entry.ticket))) == entry.ticket_pin, "TICKET_CHANGED")
            need(finance.folder_bytes(single.finance_folder(entry.folder)) == entry.raw, "EXPORT_CHANGED")


def destination(args, entries):
    out = plain(args.out.absolute())
    need(not out.exists(), "OUTPUT_EXISTS")
    for source in [args.session, *(v.folder for v in entries.values())]:
        need(not out.resolve().is_relative_to(source.resolve()), "OUTPUT_INSIDE_INPUT")
    return out


def sample(args, originals, selected):
    first, second = args.turns or (1, 2)
    need(first in selected and second in selected and first != second, "TWO_TURNS")
    before = origin.controls(selected[first], second)[0]
    later = origin.controls(selected[second], first)[int(args.variant == "wrong")]
    if args.variant == "missing":
        later.pop("current")
    folder = destination(args, {})
    check_originals(args, {})
    folder.mkdir(parents=True)
    rows = []
    for turn, raw in ((first, before), (second, later)):
        source, ref = originals[turn - 1]
        packet = canonical(ticket.issue(source, origin=ref))
        base = folder / f"turn-{turn:02}"
        exports = base / "exports"
        exports.mkdir(parents=True)
        finance.write_new(base / "ticket.json", packet)
        for key, data in raw.items():
            finance.write_new(exports / (key + ".json"), data)
        rows.append({"ticket": str(base / "ticket.json"), "ticket_sha256": ledger.digest(packet),
                     "exports": str(exports), "register_sha256": ledger.digest(raw["register"])})
    return {"status": "SYNTHETIC_INPUTS_ONLY", "variant": args.variant, "items": rows}


def incoming(args, expected, selected):
    entries = {}
    for pos, (path, pin, folder, register) in enumerate(args.item, 1):
        with item(pos):
            need(pin in expected, "TICKET_OUTSIDE_SESSION")
            turn = expected[pin]
            need(turn not in entries, "REPEATED_REQUEST")
            path = plain(Path(path))
            ticket.load(path, pin)  # Expected bytes were computed from this session's original projection.
            folder = single.finance_folder(Path(folder))
            raw = finance.folder_bytes(folder)
            case = ledger.load_case(raw, register)
            origin.check_terms(selected[turn], case)
            entries[turn] = Intake(pos, path, pin, folder, raw, case)
    return entries


def row_for(turn, pin, subject, check):
    request, _, currency, minor = subject.terms["requests"][0]
    row = {"turn": turn, "ticket_sha256": pin, "request": request, "currency": currency, "minor": minor,
           "finding_at_decision": subject.decision["finding_at_decision"]}
    if check is None:
        return row | {"status": "NOT_RECEIVED"}
    statement, = check["statements"]
    issues = statement["issues"]
    return row | {
        "status": "REVIEW_REQUIRED" if check["review"] else "CHECKED",
        "register_sha256": statement["files"]["register"], "report_sha256": statement["report_sha256"],
        "link_sha256": ledger.digest(ledger.encode(check)), "calls": statement["calls"],
        "missing_exports": [v["slot"] for v in issues if v["reason"] == "EXPORT_MISSING"],
        "other_turns": sorted({v["belongs_to_turn"] for v in issues if v["reason"] == "OTHER_TURN"}),
        "origin_issues": len(issues), "ledger_holds": statement["ledger_holds"],
        "history_block": statement["history_block"],
    }


def summary(args, roster_pin, expected, selected, checked):
    rows = [row_for(n, pin, selected[n], checked.get(n)) for pin, n in expected.items()]
    counts = {"total": len(rows), "received": len(checked), "missing": len(rows) - len(checked),
              "review": sum(r["status"] == "REVIEW_REQUIRED" for r in rows),
              "clear": sum(r["status"] == "CHECKED" for r in rows)}
    return {"schema": FORMAT, "manifest_sha256": args.expect_manifest_sha256, "roster_sha256": roster_pin,
            "exercise_cap_minor": args.cap_minor, "counts": counts, "items": rows,
            "calls": sum(len(r.get("calls", [])) for r in rows), "review": counts["clear"] != len(rows),
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}


def inspect(args, roster_pin, expected, selected):
    entries = incoming(args, expected, selected)
    out = destination(args, entries)
    check_originals(args, entries)
    out.mkdir(parents=True)
    context = nullcontext() if args.portable else native.session(args.sdk_python, out / "framework")
    checked, proofs = {}, {}
    with context as bridge:
        invoke = None if args.portable else lambda case: native.run_session(bridge, case)
        for turn, entry in sorted(entries.items()):
            with item(entry.position):
                report = finance.evaluate(entry.raw, entry.case, invoke=invoke)
                proofs[turn] = [(entry.raw, report)]
                checked[turn] = origin.reconcile(selected[turn], proofs[turn])
    # Do not publish even the first case until the final SDK audit and all original checks succeed.
    check_originals(args, entries)
    doc = summary(args, roster_pin, expected, selected, checked)
    folder = out / "handoff"
    folder.mkdir()
    for turn, result in checked.items():
        single.save(folder / f"turn-{turn:02}", result, proofs[turn])
    finance.write_new(folder / "index.html", render(doc))
    finance.write_new(folder / "batch.json", ledger.encode(doc))
    return folder, doc


def snapshot(folder, checks):
    """Detect changes to earlier received files while a later report is being replayed."""
    names = {"index.html", "batch.json", *(f"turn-{n:02}" for n in checks)}
    need({p.name for p in single.finance_folder(folder).iterdir()} == names, "BATCH_CONTENTS")
    files = [folder / "index.html", folder / "batch.json"]
    for turn, (position, *_) in checks.items():
        with item(position):
            child = single.finance_folder(folder / f"turn-{turn:02}")
            need({p.name for p in child.iterdir()} == {"index.html", "link.json", "ledger-1"}, "HANDOFF_CONTENTS")
            records = single.finance_folder(child / "ledger-1")
            available = {p.name for p in records.iterdir()}
            required = {"index.html", "report.json", "register.json"}
            need(required <= available <= required | {"previous.json", "current.json"}, "FINANCE_CONTENTS")
            files.extend((child / "index.html", child / "link.json"))
            files.extend(records / name for name in available)
    return {p: ledger.digest(finance.read(plain(p), 1024 * 1024)) for p in files}


def verify(args, roster_pin, expected, selected):
    folder = single.finance_folder(args.folder)
    original = finance.read(plain(folder / "batch.json"))
    need(ledger.digest(original) == args.expect_batch_sha256, "WRONG_BATCH")
    doc = ledger.plugins.decode(original)
    need(doc.get("schema") == FORMAT and type(doc.get("items")) is list and
         len(doc["items"]) == len(expected), "BATCH_SCHEMA")
    checks = {}
    for position, (pin, register, report) in enumerate(args.expected, 1):
        with item(position):
            need(pin in expected, "TICKET_OUTSIDE_SESSION")
            turn = expected[pin]
            need(turn not in checks, "REPEATED_REQUEST")
            row = doc["items"][turn - 1]
            need(row.get("ticket_sha256") == pin and row.get("register_sha256") == register
                 and row.get("report_sha256") == report, "EXPECTED_INPUT")
            checks[turn] = (position, register, report, row["link_sha256"])
    before = snapshot(folder, checks)
    need(before[folder / "batch.json"] == args.expect_batch_sha256, "WRONG_BATCH")
    rebuilt = {}
    for turn, (position, register, report, link) in sorted(checks.items()):
        with item(position):
            case = single.verify(folder / f"turn-{turn:02}", link, selected[turn], report)
            need(case["statements"][0]["files"]["register"] == register, "REGISTER_CHANGED")
            rebuilt[turn] = case
    result = summary(args, roster_pin, expected, selected, rebuilt)
    need(ledger.encode(result) == original, "BATCH_CHANGED")
    need(render(result) == finance.read(plain(folder / "index.html")), "BATCH_PAGE")
    check_originals(args, {})
    need(snapshot(folder, checks) == before, "HANDOFF_CHANGED")
    return folder, result


def run(args):
    need(getattr(args, "portable", 0) <= 1, "REPEATED_PORTABLE")
    if args.mode != "sample":
        need(1 <= len(args.item if args.mode == "inspect" else args.expected) <= roster.MAX_TURNS, "INTAKE_SIZE")
    originals, roster_pin, expected, selected = inventory(args)
    if args.mode == "sample":
        return sample(args, originals, selected)
    operation = verify if args.mode == "verify" else inspect
    folder, doc = operation(args, roster_pin, expected, selected)
    engine = native.ENGINE if args.mode == "inspect" and not args.portable else finance.PORTABLE
    pins = [{k: row[k] for k in ("turn", "ticket_sha256", "register_sha256", "report_sha256", "link_sha256")}
            for row in doc["items"] if row["status"] != "NOT_RECEIVED"]
    return {"status": "REVIEW_REQUIRED" if doc["review"] else "CHECKED", "engine": engine,
            "folder": str(folder), "html": str(folder / "index.html"), "batch_sha256": ledger.digest(ledger.encode(doc)),
            "counts": doc["counts"], "calls": doc["calls"], "received": pins}


def main(argv=None):
    args = arguments().parse_args(argv)
    try:
        result = run(args)
        if args.mode != "verify":
            record = result | {"provider_requests": 0, "writes_authorized": False}
            finance.write_new(args.out / "run.json", ledger.encode(record))
    except ERRORS as error:
        exc = error.error if isinstance(error, BadItem) else error
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_]{2,60}", str(exc)) else "CHECK_INPUT_OR_RUN"
        result = {"status": "INVALID", "reason": reason}
        if isinstance(error, BadItem):
            result["input_number"] = error.position
        if isinstance(exc, verify_refunds.BadTurn):
            result["turn"] = exc.turn
    print(json.dumps(result | {"provider_requests": 0, "writes_authorized": False}, sort_keys=True))
    return {"SYNTHETIC_INPUTS_ONLY": 0, "CHECKED": 0, "REVIEW_REQUIRED": 2, "INVALID": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
