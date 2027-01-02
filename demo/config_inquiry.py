"""Investigate one ConfigCenter save, exposing only the requested facts to the selector."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from uuid import uuid4

from community.openjiuwen.review_refunds import Once, Parser
from demo import config_save_case as case, config_save_fixture as fixture
from integrations.config_center import inquiry_facts as facts, save_evidence as evidence
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry.sources import canonical, fields, need, strict


SCHEMA = "runproof-config-facts/v1"
DISPATCH = ("original-request.json", "dispatch-claim.json", "delivery.json")


def parser():
    cli = Parser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="one in-memory SQLite save and lost reply", allow_abbrev=False)
    start.add_argument("--after", choices=tuple(fixture.LATER), action=Once, help="later edit (default restore)")
    start.add_argument("--receipt", choices=fixture.RECEIPTS, action=Once,
                       help="missing keeps the custodian's copy separate (default present)")
    review = commands.add_parser("review", help="read pinned originals only", allow_abbrev=False)
    for name in ("intent", "snapshot", "supplement"):
        review.add_argument("--" + name, action=Once, nargs=2, required=name == "intent", metavar=("FILE", "SHA256"))
    for cmd in (start, review):
        cmd.add_argument("--out", type=Path, action=Once, help="new directory under .local")
        cmd.add_argument("--sdk-python", type=Path, action=Once, help="trusted locked openJiuwen interpreter")
    verify = commands.add_parser("verify", help="replay recorded actions offline", allow_abbrev=False)
    verify.add_argument("folder", type=Path)
    verify.add_argument("report_sha256")
    recover = commands.add_parser("recover", help="replay a pinned Agent stop with at most one extra read",
                                  allow_abbrev=False)
    for name in ("intent", "snapshot", "report"):
        recover.add_argument("--" + name, nargs=2, action=Once, required=True, metavar=("FILE", "SHA256"))
    recover.add_argument("--extra-reads", choices=("0", "1"), action=Once, help="default 0")
    recover.add_argument("--unavailable", choices=facts.READS, action=Once)
    output = recover.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, action=Once, help="new directory under .local")
    output.add_argument("--check", nargs=2, action=Once, metavar=("RECOVERY", "SHA256"))
    return cli


def pinned(path, pin):
    need(type(pin) is str, "INVALID_FILE_SHA256")
    path = Path(os.path.abspath(path))
    require_received_directory(case.ROOT, path.parent, allow_local_root=True)
    return evidence._pinned_bytes(path, pin.lower(), read_bytes=read_saved_file)


def material(files, controller):
    intent = evidence._intent(strict(files["intent.json"]))
    shot = evidence._snapshot(strict(files["snapshot.json"])) if "snapshot.json" in files else None
    previous = None
    if controller is not None:
        need(shot is not None and "previous.json" not in files, "INVALID_FIXTURE")
        original, body = fixture.inputs(intent["target"]["id"])
        need(files["intent.json"] == canonical(original) and files["original-request.json"] == canonical(body),
             "ORIGINAL_INPUT_MISMATCH")
        case.check_dispatch(files, intent, body, controller)
        need(shot["target"] == intent["target"] and shot["operation"] == intent["operation"]
             and shot["originalHistory"] == intent["desired"] and shot["historyCount"] == 2
             and shot["namespaceRevision"] == 3 and "rollback" not in shot
             and shot["current"] in [fixture.state(3, *pair) for pair in fixture.LATER.values()]
             and shot["receipt"] in (None, {"status": "MATCHING_RECEIPT", "result": intent["desired"]}),
             "CAPTURE_MISMATCH")
    if "previous.json" in files:
        need(shot is not None, "SUPPLEMENT_REQUIRED")
        previous = evidence._snapshot(strict(files["previous.json"]))
        # A supplement cannot erase a contradiction, change the target or move time backwards.
        checks = evidence.ReadbackChecks()
        for index, item in enumerate((previous, shot)):
            need(all(item[k] == intent[k] for k in ("target", "operation")), "WRONG_SUPPLEMENT_SOURCE")
            result = evidence.inspect_save(intent, item)
            if index == 0:
                need(result["reason"] == "ORIGINAL_RECEIPT_MISSING", "NOT_A_MISSING_RECEIPT")
            checks.observe(index, result, item)
        need(not checks.issues, "CONFLICTING_SUPPLEMENT")
    return intent, shot, previous


def check_output(path):
    if path:
        out = Path(os.path.abspath(path))
        local = case.ROOT / ".local"
        need(out.is_relative_to(local) and out != local, "OUTPUT_SCOPE")
        if out.parent != local:
            require_received_directory(case.ROOT, out.parent)
        for parent in out.parents:
            if parent == local:
                break
            need(not any(os.path.lexists(parent / name) for name in
                         ("intent.json", "facts.json", "case.json", "report.json", "private.json", "recovery.json")),
                 "INSIDE_EVIDENCE")


def recover(args):
    from integrations.config_center import inquiry_recovery
    check_output(args.out)
    raw = {k: pinned(*getattr(args, k)) for k in ("intent", "snapshot", "report")}
    intent, snapshot, report = (strict(raw[k]) for k in ("intent", "snapshot", "report"))
    pins = {k: sha256(v).hexdigest() for k, v in raw.items()}
    need(canonical(report) == raw["report"], "NON_CANONICAL_REPORT")
    result = inquiry_recovery.recover(intent, snapshot, report, report_sha256=pins["report"],
                                      extra_reads=int(args.extra_reads or 0),
                                      unavailable=[args.unavailable] if args.unavailable else [])
    packet = canonical({"files": pins, "recovery": result})
    need(len(packet) <= evidence.MAX_ARTIFACT_BYTES, "RECOVERY_SIZE")
    if args.check:
        need(pinned(*args.check) == packet, "RECOVERY_MISMATCH")
    if args.out:
        folder = case.new_target(args.out, "recovery", None)
        fixture.write(folder / "recovery.json", packet)
    return {key: result[key] for key in ("read", "reason", "finding", "decision", "writes_authorized")} | {
        "original_proposal": report["proposal"], "original_decision": report["decision"],
        "recovery_sha256": sha256(packet).hexdigest(), "rechecked": bool(args.check),
        "issuer_verified": False, "provider_requests": 0}


def record(args):
    files, controller, extra = {}, None, {}
    check_output(args.out)
    if args.command == "review":
        need(not args.supplement or args.snapshot, "ORIGINAL_SNAPSHOT_REQUIRED")
        files["intent.json"] = pinned(*args.intent)
        if args.snapshot:
            files["snapshot.json"] = pinned(*args.snapshot)
        if args.supplement:
            files["previous.json"] = files["snapshot.json"]
            files["snapshot.json"] = pinned(*args.supplement)
        intent, shot, _ = material(files, controller)
    identity = uuid4().hex
    folder = case.new_target(args.out, "inquiry-" + identity, args.sdk_python)
    if args.command == "start":
        def custodian(snapshot):
            path = folder / "custodian" / "snapshot.json"
            path.parent.mkdir()
            extra["supplement"] = [str(path), fixture.write(path, canonical(snapshot))]

        # Close the database before investigation. Never consume the controller's computed finding.
        controller = fixture.exercise(folder, identity, args.after or "restore", args.receipt or "present",
                                      lambda *_: None, custodian=custodian if args.receipt == "missing" else None)
        files = {name: read_saved_file(folder / name, evidence.MAX_ARTIFACT_BYTES)
                 for name in ("intent.json", "snapshot.json", *DISPATCH)}
        intent, shot, _ = material(files, controller)
    else:
        for name, raw in files.items():
            fixture.write(folder / name, raw)

    if args.sdk_python:
        from integrations.openjiuwen.inquiry.dispatch import config_investigation
        report = config_investigation(lambda select: facts.run_case(intent, shot, select=select),
                                      sdk_python=args.sdk_python, output=folder)
        case.check_worker(folder / "framework")
    else:
        report = facts.run_case(intent, shot)
    packet = {"schema": SCHEMA, "engine": "openjiuwen/rules" if args.sdk_python else "rules",
              "files": {name: sha256(raw).hexdigest() for name, raw in files.items()},
              "controller": controller, "report": report}
    pin = fixture.write(folder / "facts.json", canonical(packet))
    return verify(folder, pin) | extra


def verify(folder, pin):
    folder = require_received_directory(case.ROOT, folder)
    raw = pinned(folder / "facts.json", pin)
    packet = strict(raw)
    fields(packet, "schema", "engine", "files", "controller", "report")
    need(packet["schema"] == SCHEMA and packet["engine"] in ("rules", "openjiuwen/rules")
         and canonical(packet) == raw, "FACTS_FORMAT")
    expected, controller = packet["files"], packet["controller"]
    need(type(expected) is dict and "intent.json" in expected, "FACTS_MANIFEST")
    names = {"intent.json", "snapshot.json"}
    if controller is not None:
        need(expected.keys() == names.union(DISPATCH), "FIXTURE_MANIFEST")
    else:
        need(expected.keys() <= names.union({"previous.json"}), "RECORD_MANIFEST")
    files = {name: pinned(folder / name, value) for name, value in expected.items()}
    intent, shot, previous = material(files, controller)
    report = facts.recheck(intent, shot, packet["report"], policy=facts.choose)
    return {"folder": str(folder), "report_sha256": pin.lower(), "files": expected,
            "source": "SQLite" if controller is not None else "pinned-files",
            "supplement_checked": previous is not None, "recorded_engine": packet["engine"],
            "controller": controller, "issuer_verified": False, "provider_requests": 0, **report}


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "recover":
            result = recover(args)
        elif args.command == "verify":
            result = verify(args.folder, args.report_sha256)
        else:
            result = record(args)
        code = 2 if result["decision"] == "hold" else 0
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RuntimeError, sqlite3.Error,
            subprocess.SubprocessError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).isidentifier() else "CHECK_FAILED"
        result, code = {"status": "REJECTED", "reason": reason, "writes_authorized": False}, 3
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
