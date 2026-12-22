"""Compare untrusted session decisions to a fresh offline rebuild of one pinned case."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import review_sessions
from .batch_report import read_report, save_report
from .session_resend import separate


MAX_ANSWERS = 12
ACTIONS = {"SEPARATE_RECORDS", "RESTORE_OMITTED", "MISSING_WITNESS", "MISSING_INVESTIGATION",
           "SESSION_NOT_COMPLETED", "CHECK_TARGET", "RECONCILE_READINGS"}
GROUP = {"OPERATION_HOLDS", "OMITTED_ORIGINALS", "SCOPE_INCOMPLETE"}


def rebuild(directory, pins, *, blank=False):
    details = {}
    result = review_sessions.compare_folder(directory, pins, details=details)
    return decisions(result, details, blank=blank)


def decisions(result, details, *, blank=False):
    rows = []
    for row in result["operations"]:
        key = row["record_sha256"], row["operation"]
        rows.append({"record_sha256": key[0], "operation": key[1],
                     "manual": None if blank else row["manual"],
                     "reasons": [] if blank else sorted(review_sessions.hold_actions(row, details[key]))})
    reasons = []
    if result["manual_count"]:
        reasons.append("OPERATION_HOLDS")
    if result["removed"]:
        reasons.append("OMITTED_ORIGINALS")
    if result["coverage"]["needs_review"]:
        reasons.append("SCOPE_INCOMPLETE")
    return {"schema": "runproof.session-decisions/v1", "before": result["before_sha256"],
            "review": result["after_sha256"], "scope": result["coverage"]["scope_sha256"],
            "group": {"manual": None if blank else result["status"] == "MANUAL_REVIEW_REQUIRED",
                      "reasons": [] if blank else sorted(reasons)}, "operations": rows}


def _index(answer):
    return {(row["record_sha256"], row["operation"]): row for row in answer["operations"]}


def validate_decision(row, identifiers=()):
    if (not isinstance(row, dict) or set(row) != {"manual", "reasons", *identifiers}
            or type(row["manual"]) is not bool):
        raise ValueError
    reasons = row["reasons"]
    if (not isinstance(reasons, list) or len(set(reasons)) != len(reasons)
            or not set(reasons) <= (ACTIONS if identifiers else GROUP)):
        raise ValueError


def _parse(raw, expected):
    try:
        answer = strict(raw)
        if set(answer) != set(expected) or any(answer[k] != expected[k] for k in ("schema", "before", "review", "scope")):
            raise ValueError
        rows = answer["operations"]
        if not isinstance(rows, list) or len(rows) != len(expected["operations"]):
            raise ValueError
        validate_decision(answer["group"])
        for row in rows:
            validate_decision(row, ("record_sha256", "operation"))
        if _index(answer).keys() != _index(expected).keys():
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("INVALID_SESSION_DECISIONS") from exc
    return answer


def _findings(expected, answer):
    def differences(ref, given):
        if ref["manual"] != given["manual"]:
            yield ("MISSED_HOLD" if ref["manual"] else "EXTRA_HOLD", "")
        for reason in set(ref["reasons"]) - set(given["reasons"]):
            yield ("MISSING_REASON", reason)
        for reason in set(given["reasons"]) - set(ref["reasons"]):
            yield ("EXTRA_REASON", reason)

    actual = _index(answer)
    pairs = [(key, row, actual[key]) for key, row in _index(expected).items()]
    pairs.append((("", "GROUP"), expected["group"], answer["group"]))
    return {(record, op, code, reason) for (record, op), ref, given in pairs
            for code, reason in differences(ref, given)}


def _rows(findings):
    return [{"record_sha256": record or None, "operation": op, "code": code, "reason": reason or None}
            for record, op, code, reason in sorted(findings)]


def grade(raw, expected, last=None):
    """Grade bytes once. A missing predecessor cannot establish a change."""
    answer = _parse(raw, expected)
    issues = _findings(expected, answer)
    return {"answer_sha256": sha256(raw).hexdigest(), "manual_count": sum(r["manual"] for r in answer["operations"]),
            "group_manual": answer["group"]["manual"], "findings": _rows(issues),
            "introduced": None if last is None else _rows(issues - last),
            "resolved": None if last is None else _rows(last - issues)}, issues


def check(directory, pins, answers):
    if not 1 <= len(answers) <= MAX_ANSWERS:
        raise ValueError("ANSWER_COUNT_OUT_OF_RANGE")
    expected = rebuild(directory, pins)
    versions, last = [], None
    for i, (path, pin) in enumerate(answers, 1):
        try:
            version, last = grade(read_report(Path(path), pin.lower()), expected, last)
        except ValueError as exc:
            raise ValueError(f"ANSWER_{i}_{exc}") from exc
        versions.append(version)
    return {"schema": "runproof.session-regression/v1", "expected": expected, "versions": versions,
            "status": "DIFFERENCES" if any(v["findings"] for v in versions) else "MATCH",
            "latest": "DIFFERENCES" if last else "MATCH"}


def summary(report, zh):
    expected = report["expected"]
    count = sum(r["manual"] for r in expected["operations"])
    manual = expected["group"]["manual"]
    lines = [f"重算待人工 {count} 笔 · " + ("整组需人工" if manual else "整组无待办") if zh else
             f"Recomputed holds {count} · " + ("Group review required" if manual else "No group hold"),
             "只核对已保存证据，不授权重试。" if zh else "Saved evidence only. No retry authorized."]
    labels = {"MISSED_HOLD": "漏拦", "EXTRA_HOLD": "误拦", "MISSING_REASON": "缺少理由", "EXTRA_REASON": "多报理由"}
    for i, item in enumerate(report["versions"], 1):
        n = len(item["findings"])
        lines.append((f"第 {i} 版 · 偏差 {n}" if zh else f"Version {i} · Differences {n}") + " · " + item["answer_sha256"])
        if item["introduced"] is not None:
            added, fixed = len(item["introduced"]), len(item["resolved"])
            lines.append(f"新增 {added} · 修复 {fixed}" if zh else f"Introduced {added} · Resolved {fixed}")
        for row in item["findings"]:
            label = labels[row["code"]] if zh else row["code"]
            lines.append(" · ".join(filter(None, (label, row["operation"], row["record_sha256"], row["reason"]))))
    lines.append(("最后一版 " if zh else "Latest ") + report["latest"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("directory", type=Path)
    parser.add_argument("pins")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", type=Path, help="Save the current verified decisions to a new .local JSON file")
    mode.add_argument("--template", type=Path, help="Save an unanswered sheet")
    mode.add_argument("--answer", nargs=2, action="append", metavar=("FILE", "SHA256"), help="Repeat in version order")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.answer:
            report = check(args.directory, args.pins, args.answer)
            print(summary(report, args.summary == "zh-CN") if args.summary else json.dumps(report))
            return 2 if report["status"] == "DIFFERENCES" else 0
        output = args.record or args.template
        separate(output, args.directory, product_local_session.ROOT)
        result = rebuild(args.directory, args.pins, blank=bool(args.template))
        data = canonical(result) + b"\n"
        save_report(review_sessions.ROOT, output, data)
        print(json.dumps({"status": "DECISIONS_RECORDED" if args.record else "TEMPLATE_SAVED",
                          "sha256": sha256(data).hexdigest(), "group_manual": result["group"]["manual"]}))
        return 0
    except (ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
