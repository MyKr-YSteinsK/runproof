"""Offline workflow review and incident regression. Exit 0 for success, 2 for findings, 3 for invalid data."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from demo import feedback_trial
from demo.inquiry_practice import ROOT, _fresh, _path, _read, error_code
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen.inquiry import bridge, change_agent, changes, regression, workflow
from integrations.openjiuwen.inquiry.session import Once, write_new
from integrations.openjiuwen.inquiry.sources import canonical, digest, fields, need, strict


def project_config(body):
    """Project only representable ConfigCenter outcomes after native multi-file verification."""
    from demo import native_review
    fields(body, "regression", "files", "review_sha256")
    files = body["files"]
    native = native_review.command({"native": "config", "files": files})
    pin = digest(native)
    need(body["regression"] == "config" and body["review_sha256"] == pin, "WRONG_REVIEW")
    final = native["reviews"][-1]
    need(final["reason"] in ("ORIGINAL_RECEIPT_MISSING", "ORIGINAL_RECEIPT_AND_HISTORY_MATCH")
         and all(check["ok"] is True or check["name"] == "receipt" and check["ok"] is None
                 for check in final["checks"]), "NATIVE_ONLY")
    intent = strict(files["intent"].encode())
    shot = strict(files.get("supplement", files["readback"]).encode())
    op, desired = intent["operation"], intent["desired"]
    target = digest([intent["target"], op["app"], op["env"], op["key"]])
    ref = {"target": target, "request": digest(op["number"]), "version": desired["version"]}
    # Only equality with the intent is needed. Do not export settings or their fingerprints.
    values = {"settingsMatch": True}
    case = {"id": pin, "system": "ConfigCenter", **ref, "expected": values,
            "proposal": "confirm" if final["proposal"] == "confirmed" else "hold",
            "receipt": ref if shot["receipt"] else None, "history": [ref | {"values": values}],
            "current": {"target": target, "version": shot["current"]["version"],
                        "values": {"settingsMatch": shot["current"]["settingsSha256"] == desired["settingsSha256"]}}}
    review = changes.evaluate(case)
    need(review["committed"] == final["attributed"] and review["current"] == final["current"], "NATIVE_ONLY")
    return {"schema": changes.INPUT, "cases": [case]}


def _input(path, pin):
    path = _path(path)
    require_received_directory(ROOT, path.parent, allow_local_root=True)
    raw = read_saved_file(path, changes.LIMIT)
    need(0 < len(raw) <= changes.LIMIT and sha256(raw).hexdigest() == pin, "WRONG_FILE")
    body = strict(raw)
    need(type(body) is dict and "schema" in body, "INPUT_REQUIRED")
    return body


def select(body, key):
    if body.get("schema") in (changes.INPUT, changes.REPORT):
        cases = changes.command(body)["input"]["cases"]
    elif body.get("schema") in (workflow.INPUT, workflow.CSV, workflow.REPORT):
        cases = [step["case"] for step in workflow.command(body)["input"]["steps"]]
    else:
        trial = feedback_trial.command({"trial": "feedback"})
        need(canonical(trial) == canonical(body), "UNKNOWN_SOURCE")
        cases = trial["input"]["cases"]
    for case in cases:
        if case["id"] == key:
            return case
    raise ValueError("UNKNOWN_CASE")


def _dispatch(python, folder, report):
    # Verify real SDK tool dispatch against the independent, deterministic report.
    from demo.refund_case_source import check_sdk
    check_sdk(python)
    calls = 0
    with bridge.worker(python, folder / "framework") as channel:
        for i, sample in enumerate(report["suite"]["cases"]):
            trace = change_agent.investigate(sample["case"], i + 1, channel=channel)
            lane = report["rows"][i]["right"]
            need(canonical(trace["steps"][:-1]) == canonical(lane["steps"])
                 and trace["proposal"] == lane["proposal"]
                 and trace["steps"][-1]["input_sha256"] == lane["proposal_input_sha256"], "SDK_DIVERGED")
            calls += len(trace["steps"])
    return {"engine": "openjiuwen/rules", "actions": calls, "report_sha256": digest(report)}


def execute(args):
    if args.op == "workflow":
        body = workflow.examples() if args.example else _input(*args.file)
        report = workflow.command(body)
        folder = _fresh(args.out)
        write_new(folder / "input.json", report["input"])
        pin = write_new(folder / "workflow.json", report)
        ok = report["status"] == "verified" and all(r["review"]["assessment"] == "supported" for r in report["rows"])
        return (0 if ok else 2), {"sha256": pin, "input_sha256": report["input_sha256"],
                                  "status": report["status"], "summary": report["summary"], "priority": report["priority"]}
    if args.op == "prepare":
        source = feedback_trial.command({"trial": "feedback"}) if args.trial else _input(*args.file)
        suite = regression.prepare(select(source, args.case))
        pin = write_new(_fresh(args.out) / "suite.json", suite)
        return 0, {"sha256": pin, "source_sha256": suite["source_sha256"],
                   "expectations": [[r["kind"], r["expected"], r["reason"]] for r in suite["cases"]]}
    if args.op == "run":
        suite = regression.validate_suite(_read(*args.suite))
        report = regression.compare(suite, args.left or "current", args.right or "evidence")
        need(not args.sdk_python or report["right"] == "evidence", "SDK_REQUIRES_EVIDENCE")
        folder = _fresh(args.out)
        if args.sdk_python:
            write_new(folder / "dispatch.json", _dispatch(args.sdk_python, folder, report))
        write_new(folder / "report.json", report)
    else:
        report = regression.verify(_read(*args.report))
        need(args.suite_sha256 == report["suite_sha256"], "WRONG_SUITE")
        need(args.candidate == report["right"], "WRONG_CANDIDATE")
    summary = {k: report[k] for k in ("suite_sha256", "left", "right", "summary", "passed")}
    return (0 if report["passed"] else 2), summary | {"sha256": digest(report)}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = cli.add_subparsers(dest="op", required=True)
    for name in ("workflow", "prepare", "run", "check"):
        cmd = commands.add_parser(name, allow_abbrev=False)
        if name != "check":
            cmd.add_argument("--out", action=Once, required=True, type=Path)
        if name in ("workflow", "prepare"):
            source = cmd.add_mutually_exclusive_group(required=True)
            source.add_argument("--file", action=Once, nargs=2, metavar=("FILE", "SHA256"))
            if name == "workflow":
                source.add_argument("--example", action="store_true")
            else:
                source.add_argument("--trial", action="store_true", help="use the pinned feedback trial input")
                cmd.add_argument("--case", required=True, action=Once)
        elif name == "run":
            cmd.add_argument("--suite", action=Once, nargs=2, required=True, metavar=("FILE", "ACCEPTED_SHA256"))
            cmd.add_argument("--left", choices=regression.POLICIES, action=Once)
            cmd.add_argument("--right", choices=regression.POLICIES, action=Once)
            cmd.add_argument("--sdk-python", type=Path, action=Once)
        else:
            cmd.add_argument("--report", action=Once, nargs=2, required=True, metavar=("FILE", "SHA256"))
            cmd.add_argument("--suite-sha256", action=Once, required=True)
            cmd.add_argument("--candidate", action=Once, choices=regression.POLICIES + regression.EXTERNAL, required=True)
    args = cli.parse_args(argv)
    try:
        code, info = execute(args)
    except (ValueError, TypeError, OSError, KeyError, RecursionError, OverflowError,
            RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": error_code(exc)}), file=sys.stderr)
        return 3
    print(json.dumps(info | {"writes_authorized": False, "new_provider_requests": 0}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
