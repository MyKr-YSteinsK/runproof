"""Give an offline respondent observations only. Grade against the holder's own originals."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from integrations.jiuwenswarm.saved_files import read_saved_file
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import review_sessions, session_regression, session_suite
from .batch_report import read_report, save_report
from .session_folder import new_directory, save_file
from .session_resend import separate


QUESTIONS = "runproof.session-exam/v1"
REPLY = "runproof.session-reply/v1"
MAX_EXAM = 2 * 1024 * 1024
MAX_REPLY = 512 * 1024

# This rubric is the same for every respondent. It contains no case-specific decisions.
RUBRIC = [
    "IDs are local to each question. Compare source and witness IDs across rounds. Null means absent.",
    "Return every case and slot by id. Set manual to true or false. List all applicable reasons once.",
    "Hold operations on conflicting records for the same operation (SEPARATE_RECORDS), incomplete sessions "
    "(SESSION_NOT_COMPLETED), missing investigation or missing witness of a completed session.",
    "A clean review can fill a missing investigation or witness if it only adds sources. Never cancel a "
    "disputed reading. Use MISSING_INVESTIGATION or MISSING_WITNESS only for material absent from both rounds.",
    "Any gap or effect other than COMMITTED in either round requires RECONCILE_READINGS. Add CHECK_TARGET "
    "for TARGET_UNREADABLE, TARGET_ABSENT or SQLITE_WAL_UNSUPPORTED.",
    "If either round needs a hold, retain it unless cleanly filled. Add RESTORE_OMITTED on held operations "
    "that lost a source. A clean operation losing a source need not itself be held.",
    "Hold the group for any held operation (OPERATION_HOLDS), any dropped source (OMITTED_ORIGINALS), or "
    "SCOPE_INCOMPLETE. Scope requires an investigation for each expected session and record in review, "
    "no unexpected sessions and no conflicting or wrong records in either round.",
]


def _question(key, comparison, details):
    # Aliases express equality only within this question, including across rounds.
    aliases = {}

    def alias(kind, value):
        if value is None:
            return None
        names = aliases.setdefault(kind, {})
        return names.setdefault(value, f"{kind}{len(names) + 1}")

    def identity(record):
        return {"session": alias("s", record["session_id"]), "record": alias("r", record["record_sha256"])}

    def observation(item):
        if not item:
            return None
        record, op = item
        return {"completed": "SESSION_NOT_COMPLETED" not in record["blockers"],
                "witness": alias("w", record["witness_sha256"]),
                "readings": [{"source": alias("i", r["sha256"]), "effect": r["effect"], "gaps": r["gaps"]}
                             for r in op["readings"]]}

    scope = [identity(row) for row in comparison["coverage"]["records"]]
    operations = []
    for i, row in enumerate(comparison["operations"], 1):
        before, review = details[row["record_sha256"], row["operation"]]
        record, op = before or review
        operations.append(dict(identity(record), id=f"{key}-{i}", domain=op["domain"],
                               operation=alias("o", row["operation"]),
                               before=observation(before), review=observation(review)))
    return {"id": key, "scope": scope, "operations": operations}


def _rebuild(suite, pin, evidence, *, observe=None):
    cases = session_suite.load_cases(suite, pin)
    names = {name for name, _ in cases}
    if session_suite.entries_in(evidence, names) != names:
        raise ValueError("INCOMPLETE_EVIDENCE")
    questions, private = [], {}
    for name, line in cases:
        details = {}
        result = review_sessions.compare_folder(evidence / name, line, details=details)
        # Bind even factually identical cases to the exact registry without exporting pins or labels.
        key = "q" + sha256(canonical([QUESTIONS, pin.lower(), line])).hexdigest()[:24]
        questions.append(_question(key, result, details))
        private[key] = (name, session_regression.decisions(result, details))
        if observe is not None:
            observe(name, result, details)
    if len(private) != len(cases):
        raise ValueError("QUESTION_COLLISION")
    exam = {"schema": QUESTIONS, "cases": sorted(questions, key=lambda q: q["id"]),
            "task": "Decide manual review and all applicable reasons per operation and group. No retry authorized.",
            "instructions": RUBRIC,
            "group_reasons": sorted(session_regression.GROUP), "operation_reasons": sorted(session_regression.ACTIONS)}
    raw = canonical(exam) + b"\n"
    if len(raw) > MAX_EXAM:
        raise ValueError("EXAM_TOO_LARGE")
    return raw, private


def blank_sheet(raw):
    exam = strict(raw)
    if (not isinstance(exam, dict) or exam.get("schema") != QUESTIONS or not isinstance(exam.get("cases"), list)
            or not 1 <= len(exam["cases"]) <= session_suite.MAX_CASES):
        raise ValueError("INVALID_QUESTIONS")
    cases = []
    try:
        for q in exam["cases"]:
            key = q["id"]
            if not re.fullmatch("q[0-9a-f]{24}", key) or not isinstance(q["operations"], list) or not q["operations"]:
                raise ValueError
            rows = []
            for i, row in enumerate(q["operations"], 1):
                if row["id"] != f"{key}-{i}":
                    raise ValueError
                rows.append({"id": row["id"], "manual": None, "reasons": []})
            cases.append({"id": key, "group": {"manual": None, "reasons": []}, "operations": rows})
        if len({c["id"] for c in cases}) != len(cases):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("INVALID_QUESTIONS") from exc
    return {"schema": REPLY, "exam_sha256": sha256(raw).hexdigest(), "cases": cases}


def prepare(suite, pin, evidence, output):
    with ExitStack() as cleanup:
        receipt = write_packet(suite, pin, evidence, output, cleanup)
        cleanup.pop_all()
    return receipt


def write_packet(suite, pin, evidence, output, cleanup):
    target = new_directory(review_sessions.ROOT, output)
    separate(target, evidence)
    raw, _ = _rebuild(suite, pin, evidence)
    sheet = blank_sheet(raw)
    target.mkdir(mode=0o700)
    cleanup.callback(target.rmdir)
    save_file(target / "questions.json", raw, cleanup)
    _, digest = save_file(target / "reply.json", canonical(sheet) + b"\n", cleanup)
    return {"status": "PREPARED", "exam_sha256": sheet["exam_sha256"], "template_sha256": digest,
            "cases": len(sheet["cases"])}


def _ordered(rows, template):
    if not isinstance(rows, list) or len(rows) != len(template):
        raise ValueError
    indexed = {row["id"]: row for row in rows}
    return [indexed[item["id"]] for item in template]


def parse_reply(raw, sheet):
    location = "HEADER"
    try:
        reply = strict(raw)
        if (not isinstance(reply, dict) or set(reply) != set(sheet) or reply["schema"] != REPLY
                or reply["exam_sha256"] != sheet["exam_sha256"]):
            raise ValueError
        location = "CASES"
        cases = _ordered(reply["cases"], sheet["cases"])
        for case, ref in zip(cases, sheet["cases"], strict=True):
            location = ref["id"] + "_GROUP"
            if set(case) != set(ref):
                raise ValueError
            session_regression.validate_decision(case["group"])
            location = ref["id"] + "_SLOTS"
            case["operations"] = _ordered(case["operations"], ref["operations"])
            for row in case["operations"]:
                location = row["id"]
                session_regression.validate_decision(row, ("id",))
        return cases
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("INVALID_EXAM_REPLY_" + location) from exc


def check(questions, pin, reply):
    sheet = blank_sheet(read_report(questions, pin.lower(), maximum=MAX_EXAM))
    raw = read_saved_file(reply, MAX_REPLY)
    if len(raw) > MAX_REPLY:
        raise ValueError("REPLY_TOO_LARGE")
    cases = parse_reply(raw, sheet)
    return {"status": "FORMAT_ONLY", "cases": len(cases), "reply_sha256": sha256(raw).hexdigest()}


def _grade(case, expected, previous):
    # Only the private rebuild supplies identities. Both lists are in comparison order.
    operations = [dict(ref, manual=row["manual"], reasons=row["reasons"])
                  for ref, row in zip(expected["operations"], case["operations"], strict=True)]
    translated = canonical(dict(expected, operations=operations, group=case["group"]))
    cell, issues = session_regression.grade(translated, expected, previous)
    cell["translated_sha256"] = cell.pop("answer_sha256")
    cell["status"] = "DIFFERENCES" if issues else "MATCH"
    return cell, issues


def grade(suite, pin, evidence, replies, *, observe=None):
    versions = [version for version, _, _ in replies]
    session_suite.validate_names(versions, session_regression.MAX_ANSWERS)
    raw, private = _rebuild(suite, pin, evidence, observe=observe)
    sheet = blank_sheet(raw)
    rows, previous = {}, {}
    for version, path, digest in replies:
        try:
            cases = parse_reply(read_report(Path(path), digest.lower(), maximum=MAX_REPLY), sheet)
        except ValueError as exc:
            raise ValueError(f"REPLY_{version}_{exc}") from exc
        for case in cases:
            key = case["id"]
            name, expected = private[key]
            if key not in rows:
                rows[key] = {"id": name, "question": key, "evidence_error": None,
                             "expected_group": expected["group"], "results": [],
                             "expected_holds": sum(op["manual"] for op in expected["operations"]),
                             "slots": [{"id": row["id"], "record_sha256": ref["record_sha256"],
                                        "operation": ref["operation"]} for row, ref in
                                       zip(case["operations"], expected["operations"], strict=True)]}
            cell, previous[key] = _grade(case, expected, previous.get(key))
            rows[key]["results"].append(cell)
    report = session_suite.results(list(rows.values()), versions)
    for item, (_, _, digest) in zip(report["versions"], replies, strict=True):
        item["reply_sha256"] = digest.lower()
    return dict(report, schema="runproof.session-exam-result/v1", suite_sha256=pin.lower(),
                exam_sha256=sheet["exam_sha256"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "grade"):
        cmd = sub.add_parser(name, allow_abbrev=False)
        cmd.add_argument("suite", type=Path)
        cmd.add_argument("pin")
        cmd.add_argument("evidence", type=Path)
        cmd.add_argument("--output", type=Path, required=name == "prepare")
        if name == "grade":
            cmd.add_argument("--reply", nargs=3, action="append", required=True, metavar=("VERSION", "FILE", "SHA256"))
            cmd.add_argument("--summary", choices=("zh-CN", "en-US"))
    validate = sub.add_parser("check", allow_abbrev=False)
    validate.add_argument("questions", type=Path)
    validate.add_argument("pin")
    validate.add_argument("reply", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            print(json.dumps(check(args.questions, args.pin, args.reply)))
            return 0
        if args.command == "prepare":
            print(json.dumps(prepare(args.suite, args.pin, args.evidence, args.output)))
            return 0
        report = grade(args.suite, args.pin, args.evidence, args.reply)
        if args.output:
            separate(args.output, args.evidence, product_local_session.ROOT)
            data = canonical(report) + b"\n"
            save_report(review_sessions.ROOT, args.output, data)
            print("SHA-256 " + sha256(data).hexdigest(), file=sys.stderr)
        print(session_suite.summary(report, args.summary == "zh-CN") if args.summary else json.dumps(report))
        return 0 if report["status"] == "MATCH" else 2
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Za-z_0-9-]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
