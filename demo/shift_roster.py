"""Upstream inventory subcommands for demo.shift. Source paths are never accepted by the web host."""
from pathlib import Path

from integrations.openjiuwen.inquiry import coverage_history, roster, roster_example, shift
from integrations.openjiuwen.inquiry.session import make_dir, write_new
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, read_bytes


COMMANDS = ("roster", "roster-example", "reconcile", "compare-coverage")
FILE_PIN = ("FILE", "SHA256")


def verify_record(expected, selection):
    """An independent digest and an exact replay must both match the downloaded bytes."""
    need(len(selection) == 1, "ONE_RECORD")
    path, pin = selection[0]
    data = canonical(expected)
    need(digest(expected) == pin, "RECORD_DIGEST_MISMATCH")
    need(read_bytes(path, len(data)) == data, "RECORD_BYTES_MISMATCH")
    return {"record_sha256": pin, "record_matches": True, "pending": expected["pending"],
            "missing": expected["missing"], "writes_authorized": False, "issuer_verified": False,
            "provider_requests": 0}


def commands(parser):
    sub = parser.add_parser("roster", help="derive or recheck a roster using independent source files", allow_abbrev=False)
    sub.add_argument("--session", nargs=2, action="append", metavar=("REFUND_DIR", "MANIFEST_SHA256"),
                     help="one complete synthetic session, including all turns")
    sub.add_argument("--config", action="append", nargs="+", default=[], metavar="PATH_OR_PIN",
                     help="INTENT SHA256 [SNAPSHOT SHA256], repeat for each expected observation")
    mode = sub.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new directory below .local")
    mode.add_argument("--verify", nargs=2, action="append", metavar=FILE_PIN, help="rebuild from original inputs, write nothing")
    sub = parser.add_parser("roster-example", help="create one synthetic scope with opposing save snapshots",
                            allow_abbrev=False)
    sub.add_argument("--out", type=Path, required=True)
    sub = parser.add_parser("reconcile", help="reconcile up to four batches against a roster", allow_abbrev=False)
    sub.add_argument("--roster", nargs=2, action="append", required=True, metavar=FILE_PIN)
    sub.add_argument("--batch", nargs=2, action="append", required=True, metavar=FILE_PIN)
    sub.add_argument("--register-pin", action="append", required=True)
    sub.add_argument("--also", action="append", default=[], nargs=3, metavar=("FILE", "SHA256", "REGISTER_SHA256"))
    sub.add_argument("--verify", nargs=2, action="append", metavar=FILE_PIN, help="compare downloaded coverage bytes")
    sub = parser.add_parser("compare-coverage", help="rebuild two exchanges and retain unresolved earlier holds",
                            allow_abbrev=False)
    for side in ("before", "after"):
        for kind in ("roster", "report"):
            sub.add_argument(f"--{side}-{kind}", nargs=2, required=True, metavar=FILE_PIN)
        sub.add_argument(f"--{side}-batch", action="append", required=True, nargs=3,
                         metavar=("FILE", "SHA256", "REGISTER_SHA256"))
    sub.add_argument("--verify", nargs=2, action="append", metavar=FILE_PIN)


def _replay(roster_file, report_file, batch_specs):
    need(1 <= len(batch_specs) <= roster.MAX_BATCHES, "TOO_MANY_BATCHES")
    inventory = shift.load(*roster_file, roster.MAX_ROSTER)
    pairs = [(shift.load(path, pin), scope) for path, pin, scope in batch_specs]
    report = read_bytes(report_file[0], coverage_history.MAX_REPORT)
    shift.unpack(report, coverage_history.MAX_REPORT, report_file[1])
    return coverage_history.replay(inventory, roster_file[1], pairs, report)


def _store(folder, inventory, batches):
    info = {"roster_sha256": write_new(folder / "roster.json", inventory), "files": [],
            "expected": len(inventory["items"]), "writes_authorized": False, "issuer_verified": False}
    for name, batch in batches.items():
        info["files"].append({"name": name, "batch_sha256": write_new(folder / f"{name}.json", batch),
                              "register_sha256": write_new(folder / f"{name}.register.json", batch["register"]),
                              "registered": len(batch["packets"]), "pending": batch["report"]["pending"]})
    return info


def execute(args):
    if args.cmd == "compare-coverage":
        prior = _replay(args.before_roster, args.before_report, args.before_batch)
        current = _replay(args.after_roster, args.after_report, args.after_batch)
        history = coverage_history.compare(prior, current)
        if args.verify:
            return verify_record(history, args.verify) | {
                "status": history["status"], "scope": history["scope"], "holds": history["holds"]}
        return history
    if args.cmd == "roster-example":
        inventory, samples = roster_example.exercise()
        pair = [samples["saved"], samples["rollback"]]
        info = roster.reconcile(inventory, digest(inventory), [(p, digest(p["register"])) for p in pair])
        folder = make_dir(args.out)
        receipt = _store(folder, inventory, samples) | {"status": info["status"], "combined": info}
        for name, obj in zip(("intent", "committed-snapshot", "rollback-snapshot"), roster_example.originals(), strict=True):
            receipt[name + "_sha256"] = write_new(folder / f"{name}.json", obj)
        write_new(folder / "receipt.json", receipt)
        return receipt
    if args.cmd == "reconcile":
        need(len(args.also) < roster.MAX_BATCHES, "TOO_MANY_BATCHES")
        need(len(args.roster) == len(args.batch) == len(args.register_pin) == 1, "USE_ALSO_FOR_ADDITIONAL_BATCHES")
        file, expected = args.roster[0]
        inventory = shift.load(file, expected, roster.MAX_ROSTER)
        roster.verify(inventory, expected)
        specs = [(*args.batch[0], args.register_pin[0]), *args.also]
        pairs = [(shift.load(name, pin), register) for name, pin, register in specs]
        report = roster.reconcile(inventory, expected, pairs)
        if args.verify:
            return verify_record(report, args.verify) | {
                "status": report["status"], "covered": report["covered"], "received": report["received"],
                "expected": len(report["items"]), "new_holds": report["new_holds"]}
        return report

    need(not args.session or len(args.session) == 1, "ONE_SESSION")
    session = args.session[0] if args.session else None
    if args.out and session:
        need(not args.out.resolve().is_relative_to(Path(session[0]).resolve()), "OUTPUT_SCOPE")
    if args.verify:
        need(len(args.verify) == 1, "ONE_ROSTER")
        expected = shift.load(*args.verify[0], roster.MAX_ROSTER)
        roster.verify(expected, args.verify[0][1])
    inventory, groups = roster.prepare(session, args.config)
    if args.verify:
        need(canonical(inventory) == canonical(expected), "ROSTER_SOURCE_CHANGED")
    report = roster.reconcile(inventory, digest(inventory), [(g, digest(g["register"])) for g in groups])
    info = {"status": report["status"], "pending": report["pending"], "roster_sha256": digest(inventory),
            "expected": len(inventory["items"]), "rebuilt_from_sources": True,
            "issuer_verified": False, "writes_authorized": False}
    if args.out:
        folder = make_dir(args.out)
        info.update(_store(folder, inventory, {f"batch-{i:02}": g for i, g in enumerate(groups, 1)}))
        write_new(folder / "receipt.json", info)
    return info
