"""Triage explicitly selected Reference Agent investigations and original Witnesses offline."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from typing import NamedTuple

from integrations.jiuwenswarm.saved_request import check_saved_artifact
from integrations.jiuwenswarm.saved_files import SHA256
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import (
    READBACK_DIFFERS, _execution_snapshot, _readback_changes, witness_matches_session,
)
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION, canonical, digest, strict

from .batch_report import MAX_BYTES, read_report, save_report
from .session_folder import locate
from .session_scope import coverage, read_scope

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "runproof.session-review/v1"
MAX_FILES = 32


def _collect(investigations, witnesses):
    if not 1 <= len(investigations) + len(witnesses) <= MAX_FILES:
        raise ValueError("FILE_COUNT_OUT_OF_RANGE")
    groups = {}
    # Check every selection, including copies. Never let an earlier good pin mask a bad file.
    for investigation, entries in ((True, investigations), (False, witnesses)):
        for index, (path, pin) in enumerate(entries, 1):
            checked, raw = check_saved_artifact(Path(path), pin.lower(), investigation=investigation)
            if raw is None:
                role = "INVESTIGATION" if investigation else "WITNESS"
                raise ValueError(f"{role}_{index}_{checked['reason']}")
            artifact = strict(raw)
            session = artifact["session"]
            key = session["session_id"], digest(session)
            group = groups.setdefault(key, {"session": session, "reports": {}, "witness": None})
            if investigation:
                group["reports"][checked["sha256"]] = artifact
            else:
                group["witness"] = raw
    return groups


def _reading(report, pin, index):
    row = report["summary"]["domains"][index]
    changes = []
    if READBACK_DIFFERS in row["gaps"]:
        after = _execution_snapshot(report["session"], row["domain"])
        saved = report["readings"][index]["snapshot"]
        key = "order" if row["domain"] == "order" else "config"
        changes = _readback_changes(after, saved, key)
    return {"sha256": pin, "effect": row["effect"], "gaps": row["gaps"], "changes": changes}


def review(investigations, witnesses):
    return _review(_collect(investigations, witnesses))


def _review(groups):
    counts = Counter(session_id for session_id, _ in groups)
    records = []
    for (ident, fingerprint), group in sorted(groups.items()):
        session, reports, witness = group["session"], group["reports"], group["witness"]
        blockers = []
        if counts[ident] > 1:
            blockers.append("SESSION_RECORDS_DIFFER")
        if not reports:
            blockers.append("MISSING_INVESTIGATION")
        if session["status"] != "COMPLETED":
            blockers.append("SESSION_NOT_COMPLETED")
        elif witness is None:
            blockers.append("MISSING_WITNESS")
        if witness and any(not witness_matches_session(report, witness) for report in reports.values()):
            raise ValueError("WITNESS_PAIR_MISMATCH")

        operations = []
        for index, contract in enumerate(session["candidates"]):
            readings = [_reading(reports[pin], pin, index) for pin in sorted(reports)]
            # A clean observation never cancels another observation that needs review.
            manual = bool(blockers) or any(r["effect"] != "COMMITTED" or r["gaps"] for r in readings)
            operations.append({"domain": contract["candidate"], "operation": contract["effect"]["operation_id"],
                               "manual": manual, "readings": readings})
        records.append({"session_id": ident, "record_sha256": fingerprint, "blockers": blockers,
                        "witness_sha256": sha256(witness).hexdigest() if witness else None,
                        "operations": operations})
    pending = sum(op["manual"] for record in records for op in record["operations"])
    return {"schema": SCHEMA, "records": records, "manual_count": pending,
            "status": "MANUAL_REVIEW_REQUIRED" if pending else "SAVED_REVIEWS_CHECKED"}


class _Selection(NamedTuple):
    raw: bytes
    pins: set[str]
    witnesses: set[str]


def _selection(path, expected, *, folder=False):
    """Read only membership hints until all bytes have been independently rebuilt."""
    raw = read_report(Path(path), expected.lower())
    try:
        report = strict(raw)
        records = report["records"]
        if folder and (report["schema"] != SCHEMA or canonical(report) + b"\n" != raw
                       or not isinstance(records, list) or not 1 <= len(records) <= MAX_FILES):
            raise ValueError
        pins, witnesses = set(), set()
        for record in records:
            readings = [r["sha256"] for r in record["operations"][0]["readings"]]
            if folder:
                order, ops = record["operations"]
                if (not SESSION.fullmatch(record["session_id"]) or not SHA256.fullmatch(record["record_sha256"])
                        or (order["domain"], ops["domain"]) != ("order", "ops")
                        or readings != [r["sha256"] for r in ops["readings"]]
                        or not (readings or record["witness_sha256"])
                        or len(set(readings)) != len(readings) or pins.intersection(readings)
                        or record["witness_sha256"] in witnesses):
                    raise ValueError
            if record["witness_sha256"] is not None:
                witnesses.add(record["witness_sha256"])
            pins.update(readings)
        if pins & witnesses:
            raise ValueError
        pins.update(witnesses)
        if not 1 <= len(pins) <= MAX_FILES or not all(SHA256.fullmatch(p) for p in pins):
            raise ValueError
    except (ValueError, TypeError, IndexError, KeyError, RecursionError, OverflowError) as exc:
        raise ValueError("INVALID_SESSION_REPORT") from exc
    return _Selection(raw, pins, witnesses)


def _rebuild(selection, investigations, witnesses, side):
    reports = [item for item in investigations if item[1].lower() in selection.pins]
    proofs = [item for item in witnesses if item[1].lower() in selection.pins]
    groups = _collect(reports, proofs)
    result = _review(groups)
    if canonical(result) + b"\n" != selection.raw:
        raise ValueError(side + "_SESSION_REPORT_MISMATCH")
    # Keep owner identity local to the comparison, outside the v1 saved projection.
    for row in result["records"]:
        row["owner_id"] = groups[row["session_id"], row["record_sha256"]]["session"]["owner_id"]
    return result


def _operations(result):
    return {(record["record_sha256"], op["operation"]): (record, op)
            for record in result["records"] for op in record["operations"]}


def _source_labels(pair):
    if not pair:
        return {}
    record, op = pair
    labels = {r["sha256"]: [r["effect"], *r["gaps"]] for r in op["readings"]}
    if record["witness_sha256"]:
        labels[record["witness_sha256"]] = ["WITNESS"]
    return labels


def compare(reports, investigations, witnesses, scope=None, *, details=None):
    if not 1 <= len(investigations) + len(witnesses) <= 2 * MAX_FILES:
        raise ValueError("FILE_COUNT_OUT_OF_RANGE")
    first, second = _selection(*reports[:2]), _selection(*reports[2:])
    return _compare(reports, first, second, investigations, witnesses, scope, details)


class FolderSelection(NamedTuple):
    reports: list
    files: dict[str, Path]
    scope: tuple[Path, str]
    first: _Selection
    second: _Selection

    def items(self, pins):
        return [{"sha256": pin,
                 "role": "witness" if pin in self.first.witnesses or pin in self.second.witnesses else "investigation",
                 "version": ("review" if pin not in self.first.pins else
                             "before" if pin not in self.second.pins else "both")}
                for pin in sorted(pins)]

    @property
    def expected(self):
        return self.first.pins | self.second.pins

    @property
    def missing(self):
        return self.expected - self.files.keys()

    @property
    def extra(self):
        return self.files.keys() - self.expected


class FolderMismatch(ValueError):
    def __init__(self, folder):
        super().__init__("SESSION_COMPARISON_FILES_MISMATCH")
        self.missing = folder.items(folder.missing)
        self.extra = [{"name": folder.files[p].name, "sha256": p} for p in sorted(folder.extra)]

    def summary(self, zh):
        lines = ["拒收 · 仅供找件，尚未核实业务结果。" if zh else "REJECTED · Locate files only. No verified outcome."]
        labels = {"before": "仅旧版", "review": "仅新版", "both": "两版共用",
                  "investigation": "调查", "witness": "原凭证"}
        for item in self.missing:
            role, side = item["role"], item["version"]
            label = f"缺少 · {labels[role]} · {labels[side]}" if zh else f"Missing · {role} · {side}"
            lines.append(f"{label} · {item['sha256']}")
        for item in self.extra:
            label = "未列入 · 保留在原目录" if zh else "Unlisted · Keep in the original folder"
            lines.append(f"{label} · {item['name']} · {item['sha256']}")
        return "\n".join(lines)


def inspect_folder(directory, pins):
    reports, files, scope = locate(directory, pins)
    first, second = _selection(*reports[:2], folder=True), _selection(*reports[2:], folder=True)
    read_scope(*scope)
    folder = FolderSelection(reports, files, scope, first, second)
    if (len(folder.expected) > MAX_FILES or folder.expected.intersection((reports[1], reports[3], scope[1]))
            or (first.witnesses | second.witnesses) & ((first.pins - first.witnesses) | (second.pins - second.witnesses))):
        raise ValueError("INVALID_SESSION_REPORT")
    return folder


def compare_folder(directory, pins, *, details=None):
    folder = inspect_folder(directory, pins)
    if folder.missing or folder.extra:
        raise FolderMismatch(folder)
    witness_pins = folder.first.witnesses | folder.second.witnesses
    investigations, witnesses = [], []
    for pin, path in sorted(folder.files.items()):
        (witnesses if pin in witness_pins else investigations).append((path, pin))
    return _compare(folder.reports, folder.first, folder.second, investigations, witnesses, folder.scope, details)


def _compare(reports, first, second, investigations, witnesses, scope, details):
    supplied = {pin.lower() for _, pin in investigations + witnesses}
    if supplied != first.pins | second.pins:
        raise ValueError("SESSION_COMPARISON_FILES_MISMATCH")
    before = _rebuild(first, investigations, witnesses, "BEFORE")
    after = _rebuild(second, investigations, witnesses, "AFTER")
    left, right = _operations(before), _operations(after)
    keys = left.keys() | right.keys()
    # A record conflict can span the two selections even if neither list saw it alone.
    counts = Counter(operation for _, operation in keys)
    rows = []
    for key in sorted(keys):
        fingerprint, operation = key
        old, new = left.get(key), right.get(key)
        previous, current = _source_labels(old), _source_labels(new)
        removed = previous.keys() - current.keys()
        added = current.keys() - previous.keys()
        was = old[1]["manual"] if old else None
        now = new[1]["manual"] if new else None
        conflict = counts[operation] > 1
        filled = bool(was and now is False and added and not removed and not conflict
                      and old[0]["blockers"] in (["MISSING_WITNESS"], ["MISSING_INVESTIGATION"]))
        rows.append({"operation": operation, "record_sha256": fingerprint,
                     "before_manual": was, "after_manual": now, "record_conflict": conflict,
                     "added": sorted(added), "removed": sorted(removed), "supplemented": filled,
                     "sources": {pin: (previous.get(pin) or current[pin]) for pin in sorted(added | removed)},
                     "manual": bool(conflict or now or (was and not filled))})
    pending = sum(row["manual"] for row in rows)
    lost = sorted(first.pins - second.pins)
    result = {"schema": "runproof.session-comparison/v1", "before_sha256": reports[1].lower(),
              "after_sha256": reports[3].lower(), "before_manual": before["manual_count"],
              "after_manual": after["manual_count"], "manual_count": pending,
              "added": sorted(second.pins - first.pins), "removed": lost, "operations": rows,
              "status": "MANUAL_REVIEW_REQUIRED" if pending or lost else "SAVED_REVIEWS_CHECKED"}
    if scope:
        result["coverage"] = coverage(scope, before["records"], after["records"])
        if result["coverage"]["needs_review"]:
            result["status"] = "MANUAL_REVIEW_REQUIRED"
    # Only expose the rebuilt rows to the human summary, never extend the v1 JSON.
    if details is not None:
        details.update({key: (left.get(key), right.get(key)) for key in keys})
    return result


def hold_actions(row, pair):
    """Keep the human trace and the regression answer on the same action codes."""
    if not row["manual"]:
        return []
    before, after = pair
    actions = []
    if row["record_conflict"]:
        actions.append("SEPARATE_RECORDS")
    if row["removed"]:
        actions.append("RESTORE_OMITTED")
    blockers = (after or before)[0]["blockers"]
    if "MISSING_WITNESS" in blockers and not (before and before[0]["witness_sha256"]):
        actions.append("MISSING_WITNESS")
    if "MISSING_INVESTIGATION" in blockers and not (before and before[1]["readings"]):
        actions.append("MISSING_INVESTIGATION")
    if "SESSION_NOT_COMPLETED" in blockers:
        actions.append("SESSION_NOT_COMPLETED")
    readings = [r for item in pair if item for r in item[1]["readings"]]
    gaps = {gap for reading in readings for gap in reading["gaps"]}
    if gaps & {"TARGET_UNREADABLE", "TARGET_ABSENT", "SQLITE_WAL_UNSUPPORTED"}:
        actions.append("CHECK_TARGET")
    if any(r["effect"] != "COMMITTED" or r["gaps"] for r in readings):
        actions.append("RECONCILE_READINGS")
    return actions


def _hold_lines(row, pair, label):
    before, after = pair
    actions = hold_actions(row, pair)
    previous, current = _source_labels(before), _source_labels(after)
    lines = []
    for side, item in ((label("旧版", "Before"), before), (label("新版", "After"), after)):
        if item and item[0]["blockers"]:
            lines.append(side + " · " + ", ".join(item[0]["blockers"]))
    for pin in sorted(previous.keys() & current.keys()):
        lines.append(label("两版共用", "Shared") + " " + pin + " · " + " · ".join(current[pin]))
    if "SEPARATE_RECORDS" in actions:
        lines.append(label("同号记录冲突。请按执行记录指纹分开核对原账本，禁止合并。",
                           "Conflicting records. Check the original ledger by record digest. Keep them separate."))
    if "RESTORE_OMITTED" in actions:
        lines.append(label("找回标有减号的旧原件，保留旧版疑点。", "Recover the originals marked minus. Keep prior holds open."))
    if "MISSING_WITNESS" in actions:
        lines.append(label("请保管人补交同一次执行的原凭证。", "Obtain the original Witness for this execution."))
    if "MISSING_INVESTIGATION" in actions:
        lines.append(label("请保管人补交同一记录的调查，先核对原账本。", "Obtain the investigation after checking the original ledger."))
    if "SESSION_NOT_COMPLETED" in actions:
        lines.append(label("会话未完成，保留现场交人工核对。", "Incomplete session. Preserve the records for manual review."))
    readings = [r for item in pair if item for r in item[1]["readings"]]
    for reading in {r["sha256"]: r for r in readings if r["changes"]}.values():
        changes = [label("状态", "State") if key == "STATE" else label("收据", "Receipts")
                   for key in reading["changes"]]
        lines.append(label("与执行时不同", "Changed since execution") + " · " + " / ".join(changes)
                     + " · " + reading["sha256"])
    if "CHECK_TARGET" in actions:
        lines.append(label("读回失败。请保管人核对原实例和目标可读性，再单独保存只读调查。",
                           "Readback failed. Check the original instance and target availability, then retain a separate read-only investigation."))
    if "RECONCILE_READINGS" in actions:
        lines.append(label("核对执行时的状态、收据与各次读回。正常读回不能清除旧疑点。",
                           "Compare execution state and receipts with each readback. A clean reading cannot clear a prior concern."))
    return ["  " + line for line in lines]


def _group_summary(result, label, trace):
    coverage = result.get("coverage")
    if result["status"] == "MANUAL_REVIEW_REQUIRED":
        title = label("整组仍需人工核对", "Group review required")
    elif coverage is None:
        title = label("所选操作无待办", "No holds in selection")
    else:
        title = label("登记范围内未发现待办", "No holds in the registered scope")
    lines = [f"{title} · {result['status']}"]
    if result["manual_count"]:
        lines.append(label("逐笔核对下方待办。", "Check the operation holds below."))
    if result["removed"]:
        lines.append(f"{label('新版漏列原件', 'Originals omitted from latest')} {len(result['removed'])} · "
                     + label("原件已参与重算。保留并核对漏列原因。", "Already checked. Retain them and reconcile the omission."))
        if not trace:
            lines.extend("  " + pin for pin in result["removed"])
    if coverage is None:
        lines.append(label("调查范围未知。请取得独立登记，才能核对是否漏查。",
                           "Coverage unknown. Obtain an independent scope to check for omitted sessions."))
    elif coverage["needs_review"]:
        rows = coverage["records"]
        if coverage["outside"] or any("RECORD_DIFFERS" in (r["before"], r["after"]) for r in rows):
            lines.append(label("先核对范围外会话或不符的执行记录，禁止合并。",
                               "Resolve out-of-scope sessions or conflicting records before combining evidence."))
        missing = sum(r["after"] in ("ABSENT", "WITNESS_ONLY") for r in rows)
        if missing:
            lines.append(f"{label('新版缺调查的登记会话', 'Registered sessions without a latest investigation')} {missing} · "
                         + label("先找回旧调查，仍缺时请保管人只读补查。", "Recover prior investigations first. Request read-only checks for remaining gaps."))
    return lines


def comparison_summary(result, zh, *, details=None, trace=None):
    def label(cn, en):
        return cn if zh else en

    lines = ["BOTH_REPORTS_MATCHED", result["before_sha256"] + " -> " + result["after_sha256"],
             *_group_summary(result, label, trace),
             f"{label('清单待办', 'Listed holds')} {result['before_manual']} -> {result['after_manual']} · "
             f"{label('对照后待人工', 'Review after comparison')} {result['manual_count']}",
             label("仅限两版所选文件。保留原件，不得据此重试。",
                   "Selected files only. Preserve originals and do not retry.")]
    if "coverage" in result:
        check = result["coverage"]
        session = trace[0].partition("-")[0] if trace else None
        states = {"ABSENT": label("未列入", "Absent"), "RECORD_DIFFERS": label("执行记录不符", "Record differs"),
                  "WITNESS_ONLY": label("仅原凭证", "Witness only"), "INVESTIGATED": label("有调查", "Investigated")}
        lines.extend([f"{label('范围指纹', 'Scope digest')} {check['scope_sha256']}",
                      f"{label('新版有调查', 'Investigated in latest')} {check['after_investigated']}/{len(check['records'])}"
                      f" · {label('两版均未列入', 'Absent from both')} {check['missing_both']}",
                      label("范围有差异，请人工核对。", "Check scope discrepancies.") if check["needs_review"]
                      else label("新版覆盖指定范围。", "Latest list covers the stated scope.")])
        for row in check["records"]:
            if trace and row["session_id"] != session:
                continue
            lines.append(f"{row['session_id']} · {states[row['before']]} -> {states[row['after']]} · "
                         f"{label('实例', 'Instance')} {row['owner_id']} · {row['record_sha256']}")
        for row in check["outside"]:
            if trace and row["session_id"] != session:
                continue
            side = label("旧版", "Before") if row["side"] == "before" else label("新版", "After")
            lines.append(f"{side} · {label('范围外', 'Outside scope')} {row['session_id']} · {row['record_sha256']}")
    rows = sorted(result["operations"], key=lambda r: not r["manual"])
    if trace:
        operation, record = trace
        rows = [r for r in rows if r["manual"] and r["operation"] == operation and r["record_sha256"] == record]
        if len(rows) != 1:
            raise ValueError("HOLD_NOT_FOUND")
        lines.append(label("已重算整组，仅展开指定待办。加号为新增，减号为新版缺少。",
                           "Full selection recomputed. Showing one hold. Plus means added, minus means omitted."))
    for row in rows:
        flags = [label("需人工", "Review") if row["manual"] else label("所选记录一致", "Consistent in selection")]
        if row["record_conflict"]:
            flags.append(label("同号执行记录冲突", "Conflicting execution records"))
        if row["supplemented"]:
            flags.append(label("保留原件并补齐缺件", "Missing evidence supplied"))
        if row["before_manual"] is None:
            flags.append(label("新增操作", "New operation"))
        elif row["after_manual"] is None:
            flags.append(label("新版未列", "Operation omitted"))
        elif row["after_manual"] and not row["before_manual"]:
            flags.append(label("新增待办", "New hold"))
        elif row["manual"] and row["after_manual"] is False:
            flags.append(label("新版未列为待办，仍需核对", "Hold absent from latest list, still open"))
        domain = label("退款", "Refund") if row["operation"].endswith("-order") else label("配置", "Configuration")
        lines.append(" · ".join([*flags, domain, row["operation"], row["record_sha256"]]))
        for field, marker in (("removed", "-"), ("added", "+")):
            for pin in row[field]:
                lines.append(f"  {marker} {pin} " + " · ".join(row["sources"][pin]))
        if row["manual"] and details is not None:
            lines.extend(_hold_lines(row, details[row["record_sha256"], row["operation"]], label))
    return "\n".join(lines)


def summary(result, zh, selected):
    def label(cn, en):
        return cn if zh else en

    records = result["records"]
    unique = sum(len(row["operations"][0]["readings"]) + int(row["witness_sha256"] is not None)
                 for row in records)
    sessions = len({row["session_id"] for row in records})
    lines = [f"{label('需人工核对的操作', 'Operations to review')} · {result['manual_count']}",
             f"{label('会话', 'Sessions')} {sessions} · {label('执行记录', 'Session records')} {len(records)} · "
             f"{label('不同文件', 'Distinct files')} {unique} · {label('重复选择', 'Repeated selections')} {selected - unique}",
             label("仅核对所选文件。保留原件，暂停有疑点的写入，不得据此重试。",
                   "Selected evidence only. Preserve originals, pause disputed writes and do not retry.")]
    for manual in (True, False):
        for record in result["records"]:
            for op in record["operations"]:
                if op["manual"] != manual:
                    continue
                state = label("需人工", "Review") if manual else label("所选记录一致", "Consistent in selection")
                topic = label("退款", "Refund") if op["domain"] == "order" else label("配置", "Configuration")
                lines.append(f"{state} · {topic} · {op['operation']}")
                lines.append(f"  {label('执行记录', 'Session record')} {record['record_sha256']}")
                if record["witness_sha256"]:
                    lines.append(f"  Witness {record['witness_sha256']}")
                for code in record["blockers"]:
                    reason = {
                        "SESSION_RECORDS_DIFFER": label("同一会话的执行记录不同，请分开核对", "Separate different records of this session"),
                        "MISSING_INVESTIGATION": label("补交调查报告", "Obtain the investigation"),
                        "MISSING_WITNESS": label("补交原凭证", "Obtain the original Witness"),
                        "SESSION_NOT_COMPLETED": label("会话未完成", "Session incomplete"),
                    }[code]
                    lines.append(f"  {reason} [{code}]")
                for row in op["readings"]:
                    effect = {
                        "COMMITTED": label("本次读回确认效果", "Effect observed"),
                        "UNCONFIRMED": label("无法确认效果", "Unconfirmed"),
                        "STATE_RECEIPT_MISMATCH": label("状态与收据不一致", "State and receipts disagree"),
                        "NO_EFFECT_OBSERVED": label("未观察到效果", "No effect observed"),
                    }[row["effect"]]
                    lines.append(f"  {label('调查', 'Investigation')} {row['sha256']} · {effect} [{row['effect']}]")
                    if row["changes"]:
                        fields = [label("状态", "State") if key == "STATE" else label("收据", "Receipts")
                                  for key in row["changes"]]
                        lines.append("    " + label("与执行时不同", "Changed since execution") + " · " + " / ".join(fields))
                    if row["gaps"]:
                        lines.append("    " + ", ".join(row["gaps"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("investigation", "witness"):
        parser.add_argument("--" + name, action="append", nargs=2, metavar=("FILE", "SHA256"), default=[])
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--save-report", type=Path, help="new JSON under .local")
    output.add_argument("--check-report", nargs=2, metavar=("FILE", "SHA256"))
    output.add_argument("--compare-reports", nargs=4, action="append", metavar=("BEFORE", "SHA256", "AFTER", "SHA256"),
                        help="Recompute both lists from their combined originals and compare operations.")
    output.add_argument("--compare-folder", nargs=2, action="append", metavar=("DIRECTORY", "PINS"),
                        help="Rebuild a flat handoff with one quoted 'before=… review=… scope=…' line.")
    parser.add_argument("--scope", nargs=2, metavar=("FILE", "SHA256"), action="append",
                        help="Check a comparison against a separately pinned ledger scope.")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"))
    parser.add_argument("--trace-hold", nargs=2, action="append", metavar=("OPERATION", "RECORD_SHA256"),
                        help="Show one pending operation after recomputing the entire comparison. Requires --summary.")
    args = parser.parse_args(argv)
    try:
        comparing = args.compare_reports or args.compare_folder
        if args.trace_hold and (not comparing or not args.summary or len(args.trace_hold) != 1):
            raise ValueError("EXPECTED_ONE_HOLD_WITH_COMPARISON_SUMMARY")
        if args.scope and (not args.compare_reports or len(args.scope) != 1):
            raise ValueError("EXPECTED_ONE_SCOPE_WITH_COMPARISON")
        if comparing:
            if len(comparing) != 1:
                raise ValueError("EXPECTED_ONE_COMPARISON")
            details = {}
            if args.compare_folder:
                if args.investigation or args.witness:
                    raise ValueError("SESSION_FOLDER_MIXED_INPUTS")
                result = compare_folder(*args.compare_folder[0], details=details)
            else:
                result = compare(args.compare_reports[0], args.investigation, args.witness,
                                 args.scope[0] if args.scope else None, details=details)
            trace = args.trace_hold[0] if args.trace_hold else None
            print(comparison_summary(result, args.summary == "zh-CN", details=details, trace=trace)
                  if args.summary else json.dumps(result))
            return 2 if result["status"] == "MANUAL_REVIEW_REQUIRED" else 0
        result = review(args.investigation, args.witness)
        raw = canonical(result) + b"\n"
        if len(raw) > MAX_BYTES:
            raise ValueError("BATCH_REPORT_TOO_LARGE")
        if args.check_report:
            path, pin = args.check_report
            if read_report(Path(path), pin.lower()) != raw:
                raise ValueError("SESSION_REPORT_MISMATCH")
        if args.save_report:
            save_report(ROOT, args.save_report, raw)
    except FolderMismatch as error:
        print(error.summary(args.summary == "zh-CN") if args.summary else
              json.dumps({"status": "REJECTED", "reason": str(error), "missing": error.missing, "extra": error.extra}))
        return 3
    except (OSError, ValueError) as error:
        reason = str(error) if isinstance(error, ValueError) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    report_pin = sha256(raw).hexdigest()
    if args.summary:
        print(summary(result, args.summary == "zh-CN", len(args.investigation) + len(args.witness)))
        print("SHA-256", report_pin)
        if args.check_report:
            print("REPORT_MATCHED")
    else:
        print(json.dumps({"review": result, "report_sha256": report_pin, "report_matched": bool(args.check_report)}))
    return 2 if result["manual_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
