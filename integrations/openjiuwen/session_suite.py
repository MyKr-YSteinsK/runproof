"""Retest a registered set of session cases without counting omitted answers as matches."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

from integrations.jiuwenswarm.saved_files import read_saved_file
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import review_sessions, session_regression
from .batch_report import MAX_BYTES, read_report, save_report
from .session_folder import DEVICE, PINS
from .session_resend import separate


MAX_CASES = 16
LABEL = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")
STATUSES = ("MATCH", "DIFFERENCES", "MISSING_ANSWER", "INVALID_ANSWER", "INVALID_EVIDENCE")


def validate_names(names, maximum):
    if (not 1 <= len(names) <= maximum or len(set(names)) != len(names)
            or not all(LABEL.fullmatch(name) and not DEVICE.match(name + ".json") for name in names)):
        raise ValueError("INVALID_OR_DUPLICATE_LABEL")


def registry(cases):
    validate_names([name for name, _ in cases], MAX_CASES)
    rows, seen = [], set()
    for name, line in cases:
        pins = PINS.fullmatch(line.strip().lower())
        if not pins or len(set(pins.groups())) != 3 or pins.groups() in seen:
            raise ValueError("INVALID_OR_DUPLICATE_CASE")
        seen.add(pins.groups())
        rows.append({"id": name, "before": pins[1], "review": pins[2], "scope": pins[3]})
    return canonical({"schema": "runproof.session-suite/v1", "cases": rows}) + b"\n"


def load_cases(file, pin):
    raw = read_report(Path(file), pin.lower(), maximum=8192)
    try:
        rows = strict(raw)["cases"]
        if not isinstance(rows, list) or len(rows) > MAX_CASES:
            raise ValueError
        cases = [(r["id"], "before={before} review={review} scope={scope}".format(**r)) for r in rows]
        if registry(cases) != raw:
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("INVALID_SUITE") from exc
    return cases


def entries_in(directory, allowed):
    """Only descend into exact, predeclared names. Reject unassigned inputs."""
    _plain(directory)
    with os.scandir(directory) as entries:
        names = set()
        for item in entries:
            if item.name not in allowed:
                raise ValueError("UNREGISTERED_ENTRY")
            names.add(item.name)
    return names


def _layout(root, names, versions):
    top = entries_in(root, {"evidence", "answers"})
    evidence = entries_in(root / "evidence", set(names)) if "evidence" in top else set()
    present = entries_in(root / "answers", set(versions)) if "answers" in top else set()
    allowed = {name + ".json" for name in names}
    return evidence, {v: entries_in(root / "answers" / v, allowed) if v in present else set() for v in versions}


def _cell(folder, filename, present, expected, previous):
    raw, pin = None, None
    if present:
        try:
            data = read_saved_file(_plain(folder / filename), MAX_BYTES)
            if len(data) <= MAX_BYTES:
                raw, pin = data, sha256(data).hexdigest()
        except (OSError, ValueError):
            pass
    if expected is None:
        status = "INVALID_EVIDENCE"
    elif not present:
        status = "MISSING_ANSWER"
    else:
        if raw is not None:
            try:
                grade, issues = session_regression.grade(raw, expected, previous)
                return dict(grade, status="DIFFERENCES" if issues else "MATCH"), issues
            except ValueError:
                pass
        status = "INVALID_ANSWER"
    return {"status": status, "answer_sha256": pin, "submitted": present}, None


def _totals(version, cells):
    counts = Counter(cell["status"] for cell in cells)
    comparable = [cell for cell in cells if cell.get("introduced") is not None]
    status = ("INCOMPLETE" if any(counts[k] for k in STATUSES[2:]) else
              "DIFFERENCES" if counts["DIFFERENCES"] else "MATCH")
    return {"version": version, "status": status, "counts": {key: counts[key] for key in STATUSES},
            "compared_cases": len(comparable),
            "introduced": sum(len(c["introduced"]) for c in comparable) if comparable else None,
            "resolved": sum(len(c["resolved"]) for c in comparable) if comparable else None}


def run(file, pin, directory, versions, *, inventory=None):
    validate_names(versions, session_regression.MAX_ANSWERS)
    cases = load_cases(file, pin)
    root = Path(directory).absolute()
    evidence, answers = _layout(root, [name for name, _ in cases], versions)
    rows, selection = [], []
    for name, line in cases:
        expected, error = None, "MISSING_FOLDER"
        if name in evidence:
            try:
                expected = session_regression.rebuild(root / "evidence" / name, line)
                error = None
            except (OSError, ValueError) as exc:
                error = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,100}", str(exc)) else "UNREADABLE"
        cells, previous = [], None
        for version in versions:
            filename = name + ".json"
            cell, previous = _cell(root / "answers" / version, filename, filename in answers[version], expected, previous)
            cells.append(cell)
            selection.append([name, version, cell["answer_sha256"] or ("UNREADABLE" if filename in answers[version] else None)])
        rows.append({"id": name, "evidence_error": error, "expected_group": expected["group"] if expected else None,
                     "expected_holds": sum(op["manual"] for op in expected["operations"]) if expected else None,
                     "results": cells})
    digest = sha256(canonical(selection)).hexdigest()
    if inventory is not None and inventory.lower() != digest:
        raise ValueError("ANSWER_SELECTION_CHANGED")
    return dict(results(rows, versions), schema="runproof.session-suite-result/v1",
                suite_sha256=pin.lower(), inventory_sha256=digest)


def results(rows, versions):
    totals = [_totals(v, [row["results"][i] for row in rows]) for i, v in enumerate(versions)]
    states = {item["status"] for item in totals}
    status = next(k for k in ("INCOMPLETE", "DIFFERENCES", "MATCH") if k in states)
    return {"status": status, "latest": totals[-1]["status"], "versions": totals, "cases": rows}


def summary(report, zh):
    labels = dict(zip(STATUSES, ("匹配", "偏差", "缺答卷", "答卷无效", "原件无效") if zh else STATUSES))
    lines = ["仅复测已有证据，判断匹配不授权重试。" if zh else "Saved evidence only. A match never authorizes retry."]
    for i, version in enumerate(report["versions"]):
        counts = version["counts"]
        lines.append(version["version"] + " · " + " · ".join(f"{labels[k]} {counts[k]}" for k in STATUSES))
        if i:
            n, added, fixed = version["compared_cases"], version["introduced"], version["resolved"]
            lines.append((f"可比 {n} 组 · 新增 {added} · 修复 {fixed}" if zh else f"Comparable {n} · Introduced {added} · Resolved {fixed}")
                         if n else ("无可比案例" if zh else "No comparable cases"))
        for case in report["cases"]:
            cell = case["results"][i]
            group = case["expected_group"]
            hold = ("整组需人工" if zh else "Group hold") if group and group["manual"] else ""
            lines.append(" · ".join(filter(None, (case["id"], labels[cell["status"]], case["evidence_error"], hold))))
            for issue in cell.get("findings", []):
                lines.append("  " + " · ".join(filter(None, (issue["operation"], issue["record_sha256"], issue["code"], issue["reason"]))))
    lines.append(("整批 " if zh else "Overall ") + report["status"] + (" · 最后版本 " if zh else " · Latest ") + report["latest"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    register = sub.add_parser("register", allow_abbrev=False)
    register.add_argument("--case", nargs=2, action="append", required=True, metavar=("ID", "PINS"))
    register.add_argument("--output", type=Path, required=True)
    execute = sub.add_parser("run", allow_abbrev=False)
    execute.add_argument("suite", type=Path)
    execute.add_argument("sha256")
    execute.add_argument("directory", type=Path)
    execute.add_argument("--versions", nargs="+", required=True)
    execute.add_argument("--inventory")
    execute.add_argument("--output", type=Path)
    execute.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.output:
            separate(args.output, product_local_session.ROOT)
        if args.command == "register":
            data = registry(args.case)
            save_report(review_sessions.ROOT, args.output, data)
            print(json.dumps({"status": "SUITE_REGISTERED", "sha256": sha256(data).hexdigest(), "cases": len(args.case)}))
            return 0
        report = run(args.suite, args.sha256, args.directory, args.versions, inventory=args.inventory)
        if args.output:
            separate(args.output, args.directory)
            data = canonical(report) + b"\n"
            save_report(review_sessions.ROOT, args.output, data)
            print("SHA-256 " + sha256(data).hexdigest(), file=sys.stderr)
        print(summary(report, args.summary == "zh-CN") if args.summary else json.dumps(report))
        return {"MATCH": 0, "DIFFERENCES": 2, "INCOMPLETE": 3}[report["status"]]
    except (ValueError, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
