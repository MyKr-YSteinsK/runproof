"""Independently recheck one sealed interactive refund session using only the standard library."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import stat

from demo import openjiuwen_session as session
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment, timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _read, _scoped
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION, canonical, digest, strict

TASK_SCHEMA = "runproof-refund-questions/v1"
FILES = {"events.jsonl", "order.sqlite", "ops.sqlite"}
ERRORS = (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError, OSError, sqlite3.Error)


class BadTurn(ValueError):
    def __init__(self, number, reason):
        super().__init__(reason)
        self.turn = number


def _reason(error):
    if isinstance(error, ValueError) and re.fullmatch(r"[A-Z][A-Z_0-9]+", str(error)):
        return str(error)
    return "UNREADABLE_EVIDENCE"


def _regular(path):
    experiment.require(stat.S_ISREG(_plain(path).stat().st_mode), "EXPECTED_FILE")
    return _read(path)


def _manifest(root, pin):
    path = root / "manifest.json"
    experiment.require(re.fullmatch("[0-9a-f]{64}", pin), "MANIFEST_DIGEST_FORMAT")
    experiment.require(_plain(path).is_file(), "SESSION_INCOMPLETE")
    raw = _regular(path)
    experiment.require(sha256(raw).hexdigest() == pin, "MANIFEST_DIGEST_MISMATCH")
    doc = strict(raw)
    fields = {"schema", "engine", "sdk", "run_id", "source", "turns", "audit"}
    experiment.require(canonical(doc) == raw and set(doc) == fields and doc["schema"] == session.SCHEMA
                       and doc["engine"] == "openjiuwen" and SESSION.fullmatch(doc["run_id"]), "SESSION_MANIFEST")
    experiment.require(doc["source"] == experiment.runtime_source(), "SESSION_SOURCE_MISMATCH")
    timeout_jiuwen.verify_environment(doc["sdk"], "openjiuwen")
    audit = root / "framework" / "audit.json"
    experiment.require(_regular(audit) == canonical(doc["audit"]) == canonical(session.read_audit(root)),
                       "FRAMEWORK_OFFLINE_AUDIT")
    turns = doc["turns"]
    experiment.require(isinstance(turns, list) and 1 <= len(turns) <= session.MAX_TURNS, "SESSION_COUNT")
    names = {f"{i:02d}" for i in range(1, len(turns) + 1)}
    experiment.require({p.name for p in _plain(root / "turns").iterdir()} == names, "SESSION_TURNS")
    return doc


def _preflight(root, turns):
    # Match every attachment before opening even the first database.
    seen = set()
    previous = 0
    for i, item in enumerate(turns, 1):
        try:
            folder = _plain(root / "turns" / f"{i:02d}")
            experiment.require(set(item) == {"result", "start_ms", "end_ms", "files"}, "TURN_FIELDS")
            start, end = item["start_ms"], item["end_ms"]
            experiment.require(type(start) is type(end) is int and previous <= start <= end <= 2**53 - 1,
                               "TURN_OFFSETS")
            previous = end
            row = item["result"]
            key = row["session_id"]
            experiment.require(SESSION.fullmatch(key) and key not in seen, "DUPLICATE_OR_INVALID_SESSION")
            seen.add(key)
            experiment.require((row["case"], row["policy"]) in experiment.cell_keys("openjiuwen"), "TURN_INPUT")
            experiment.require({p.name for p in folder.iterdir()} == FILES, "TURN_FILES")
            pins = {name: sha256(_regular(folder / name)).hexdigest() for name in FILES}
            experiment.require(item["files"] == pins, "TURN_FILE_MISMATCH")
        except ERRORS as error:
            raise BadTurn(i, _reason(error)) from error


def review(path, pin):
    root = _scoped(path, session.SCOPE, "rpf-463")
    doc = _manifest(root, pin)
    turns = doc["turns"]
    _preflight(root, turns)
    cases = []
    for i, item in enumerate(turns, 1):
        try:
            cell = {key: item["result"][key] for key in ("case", "policy", "session_id")}
            checked = session.evidence(root / "turns" / f"{i:02d}", doc, cell)
            experiment.require(canonical(checked) == canonical({"files": item["files"], "result": item["result"]}),
                               "TURN_RESULT_MISMATCH")
            question_id = digest([TASK_SCHEMA, pin, cell["session_id"]])[:24]
            cases.append(checked["result"] | {"turn": i, "start_ms": item["start_ms"], "end_ms": item["end_ms"],
                                              "question_id": question_id})
        except ERRORS as error:
            raise BadTurn(i, _reason(error)) from error
    experiment.require(len({r["question_id"] for r in cases}) == len(turns), "DUPLICATE_QUESTION")
    experiment.require(_manifest(root, pin) == doc, "SESSION_CHANGED")
    return {"status": "REFUNDS_RECHECKED", "run_id": doc["run_id"], "manifest_sha256": pin,
            **session.summary(turns), "time_basis": "RECORDED_OFFSETS_ONLY",
            "start_span_ms": cases[-1]["start_ms"] - cases[0]["start_ms"],
            "manual_review": [c["turn"] for c in cases if c["finding_at_decision"] == "UNRESOLVED"],
            "refused": [c["turn"] for c in cases if c["refused_config_proposal"]], "cases": cases}


def export_task(report, source, path, *, private):
    """Write one role's file only. Never include the answer key in public command output."""
    from demo.decision_questions import ACTIONS, OBSERVATIONS, TASKS
    from demo.decision_replay import DECISIONS

    target = _scoped(path, session.SCOPE, "rpf-463", "rpf-466")
    experiment.require(target.suffix == ".json" and not target.is_relative_to(source.resolve()), "EXPORT_SCOPE")
    experiment.require(not target.exists(), "OUTPUT_EXISTS")
    rows = sorted(report["cases"], key=lambda row: row["question_id"])
    if private:
        data = {row["question_id"]: DECISIONS[row["finding_at_decision"]] for row in rows}
        result = {"status": "HOST_REFERENCE_SAVED", "turns": {row["question_id"]: row["turn"] for row in rows}}
    else:
        data = {"schema": TASK_SCHEMA, "task": TASKS["refund"], "actions": ACTIONS,
                "reply_format": "Return one JSON object mapping every question ID to one action. No other fields.",
                "questions": [{"id": row["question_id"], "facts": OBSERVATIONS[row["finding_at_decision"]]}
                              for row in rows]}
        result = {"status": "TASK_SAVED"}
    experiment.write_json(target, data)
    return {**result, "questions": len(rows), "sha256": digest(data), "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="session under .local/rpf-462 or .local/rpf-463")
    parser.add_argument("sha256", help="manifest fingerprint received independently")
    parser.add_argument("--turn", type=int, action="append", help="show one turn after rechecking the entire session")
    parser.add_argument("--html", type=Path, action="append", help="write a new complete report outside the input")
    parser.add_argument("--check-html", type=Path, action="append", help="rebuild and compare a received report")
    parser.add_argument("--share-task", type=Path, action="append", help="save only anonymous decision-time facts")
    parser.add_argument("--private-reference", type=Path, action="append", help="save the host-only answer map")
    args = parser.parse_args(argv)
    try:
        report = review(args.folder, args.sha256)
        exports = (args.share_task or []) + (args.private_reference or [])
        if exports:
            experiment.require(len(exports) == 1 and not (args.turn or args.html or args.check_html), "FULL_EXPORT_ONLY")
            report = export_task(report, args.folder, exports[0], private=bool(args.private_reference))
        elif args.html or args.check_html:
            from demo import refund_report

            pages = (args.html or []) + (args.check_html or [])
            experiment.require(len(pages) == 1 and not args.turn, "FULL_PAGE_ONLY")
            report["page"] = refund_report.handle(report, args.folder, pages[0], check=bool(args.check_html))
        if args.turn:
            experiment.require(len(args.turn) == 1 and 1 <= args.turn[0] <= report["sessions"], "TURN_OUT_OF_RANGE")
            report["cases"] = [report["cases"][args.turn[0] - 1]]
    except ERRORS as error:
        report = {"status": "REJECTED", "reason": _reason(error)}
        if isinstance(error, BadTurn):
            report["turn"] = error.turn
    print(canonical(report).decode())
    return 3 if report["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
