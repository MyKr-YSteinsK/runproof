"""Return only missed positions to a respondent, then regrade both whole replies offline."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import review_sessions, session_exam
from .batch_report import read_report, save_report
from .session_resend import separate


SCHEMA = "runproof.session-feedback/v1"


def _positions(report, index):
    # One position may have several errors. Never match on operation alone.
    wrong = set()
    for case in report["cases"]:
        slots = {(s["record_sha256"], s["operation"]): s["id"] for s in case["slots"]}
        slots[None, "GROUP"] = case["question"]
        for finding in case["results"][index]["findings"]:
            wrong.add(slots[finding["record_sha256"], finding["operation"]])
    return wrong


def _notice(exam, first, positions):
    if not positions:
        raise ValueError("NO_CORRECTIONS")
    return canonical({"schema": SCHEMA, "exam_sha256": exam, "first_sha256": first,
                      "positions": sorted(positions)}) + b"\n"


def _feedback_bytes(report):
    return _notice(report["exam_sha256"], report["versions"][0]["reply_sha256"], _positions(report, 0))


def _read(pair, **kwargs):
    path, pin = pair
    return read_report(Path(path), pin.lower(), **kwargs)


def _save(output, data, evidence, inputs):
    separate(output, evidence, product_local_session.ROOT, *(Path(p) for p in inputs))
    save_report(review_sessions.ROOT, output, data)
    return sha256(data).hexdigest()


def issue(suite, pin, evidence, first, output):
    report = session_exam.grade(suite, pin, evidence, [("first", *first)])
    data = _feedback_bytes(report)
    digest = _save(output, data, evidence, [suite, first[0]])
    return {"status": "FEEDBACK_SAVED", "feedback_sha256": digest, "positions": len(_positions(report, 0))}


def _pointers(cases):
    result = {}
    for i, case in enumerate(cases):
        path = f"/cases/{i}"
        result[case["id"]] = path
        for j, slot in enumerate(case["operations"]):
            result[slot["id"]] = f"{path}/operations/{j}"
    return result


def locate(questions, pin, first, feedback):
    """Check shape and membership, not grading. Reply order need not match the exam."""
    sheet = session_exam.blank_sheet(_read((questions, pin), maximum=session_exam.MAX_EXAM))
    raw = _read(first, maximum=session_exam.MAX_REPLY)
    session_exam.parse_reply(raw, sheet)
    questions_at = _pointers(sheet["cases"])
    replies_at = _pointers(strict(raw)["cases"])
    data = _read(feedback)
    notice = strict(data)
    positions = notice.get("positions") if isinstance(notice, dict) else None
    if (not isinstance(positions, list) or not positions or len(positions) > len(questions_at)
            or any(not isinstance(p, str) or p not in questions_at for p in positions)
            or data != _notice(sheet["exam_sha256"], sha256(raw).hexdigest(), set(positions))):
        raise ValueError("INVALID_OR_UNBOUND_FEEDBACK")
    locations = []
    for key in positions:
        group = "-" not in key
        locations.append({"id": key, "kind": "GROUP" if group else "OPERATION",
                          "question": questions_at[key], "answer": replies_at[key] + ("/group" if group else "")})
    return {"status": "LOCATIONS_ONLY", "positions": locations}


def regrade(suite, pin, evidence, first, feedback, revision, *, observe=None):
    report = session_exam.grade(suite, pin, evidence, [("first", *first), ("revision", *revision)], observe=observe)
    # A digest pins a file, but even a well-formed notice could omit or invent a position.
    data = _read(feedback)
    if data != _feedback_bytes(report):
        raise ValueError("FEEDBACK_DIFFERS_FROM_ORIGINALS")
    original, revised = (_positions(report, i) for i in (0, 1))
    changes = {"corrected": sorted(original - revised), "still_wrong": sorted(original & revised),
               "new_errors": sorted(revised - original)}
    return {"schema": "runproof.session-retest/v1", "feedback_sha256": sha256(data).hexdigest(),
            "first": report["versions"][0]["status"], "revision": report["latest"],
            "first_wrong": len(original), "revision_wrong": len(revised), **changes, "grading": report}


def retest(suite, pin, evidence, first, feedback, revision, output):
    result = regrade(suite, pin, evidence, first, feedback, revision)
    digest = _save(output, canonical(result) + b"\n", evidence, [suite, first[0], feedback[0], revision[0]])
    return {key: value for key, value in result.items() if key not in ("schema", "grading")} | {"report_sha256": digest}


def summary(result, zh):
    lines = [("首次错题位置 " if zh else "First incorrect positions ") + str(result["first_wrong"]),
             ("反馈后错题位置 " if zh else "After feedback ") + str(result["revision_wrong"])]
    for key, cn, en in (("corrected", "改对", "Corrected"), ("still_wrong", "仍错", "Still wrong"),
                        ("new_errors", "新增错题", "New errors")):
        rows = result[key]
        lines.append(" · ".join([(cn if zh else en) + " " + str(len(rows)), *rows]))
    lines.extend(["SHA-256 " + result["report_sha256"],
                  "保留首次成绩。修订匹配不授权重试。" if zh else "First result retained. A match never authorizes retry."])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("issue", "locate", "retest"):
        cmd = sub.add_parser(name, allow_abbrev=False)
        cmd.add_argument("source", type=Path, metavar="QUESTIONS" if name == "locate" else "SUITE")
        cmd.add_argument("pin")
        if name != "locate":
            cmd.add_argument("evidence", type=Path)
            cmd.add_argument("--output", type=Path, required=True)
        cmd.add_argument("--first", nargs=2, required=True, metavar=("FILE", "SHA256"))
        if name != "issue":
            cmd.add_argument("--feedback", nargs=2, required=True, metavar=("FILE", "SHA256"))
        if name == "retest":
            cmd.add_argument("--revision", nargs=2, required=True, metavar=("FILE", "SHA256"))
            cmd.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.command == "locate":
            result = locate(args.source, args.pin, args.first, args.feedback)
        elif args.command == "issue":
            result = issue(args.source, args.pin, args.evidence, args.first, args.output)
        else:
            result = retest(args.source, args.pin, args.evidence, args.first, args.feedback, args.revision, args.output)
        print(summary(result, args.summary == "zh-CN") if getattr(args, "summary", None) else json.dumps(result))
        return 2 if result.get("revision") == "DIFFERENCES" else 0
    except (OSError, ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Za-z_0-9-]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
