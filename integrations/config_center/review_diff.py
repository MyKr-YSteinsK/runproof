"""Reconstruct and compare two ConfigCenter reviews of one pinned handoff."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path
import sys

from integrations.jiuwenswarm.saved_files import read_saved_file
from .save_evidence import InvalidEvidence, Once, SUMMARY, _check_file_sha256, _pinned_bytes
from .save_followup import (
    MESSAGES, _canonical, _check_request, _file_summary, _folder_hint, _inventory, _print_request, _save_request,
    _write_new, receive,
)

SCHEMA = "rpf-config-review-diff-v1"
RELATIONS = {
    "SAME": ("补件内容与顺序一致", "Same snapshots in the same order"),
    "APPENDED": ("B 仅在末尾追加", "B only appends snapshots"),
    "TRUNCATED": ("B 少了尾部补件", "B is missing the end of A"),
    "REMOVED": ("B 缺少部分补件", "B omits snapshots from A"),
    "INSERTED": ("B 在原顺序中插入了补件", "B inserts snapshots into A"),
    "REORDERED": ("相同补件的顺序不同", "Same snapshots in a different order"),
    "CHANGED": ("补件内容或出现次数不同", "Snapshot contents or counts differ"),
}
VERDICTS = {
    "CONFIRMED_COMMITTED": ("已确认保存", "Save confirmed"),
    "CONFIRMED_ROLLED_BACK": ("已确认回滚", "Rollback confirmed"),
    "NEEDS_REVIEW": ("待人工核对", "Manual review needed"),
}


def _subsequence(shorter, longer):
    remaining = iter(longer)
    return all(pin in remaining for pin in shorter)


def _relation(a, b):
    if a == b:
        return "SAME"
    if a == b[:len(a)]:
        return "APPENDED"
    if b == a[:len(b)]:
        return "TRUNCATED"
    if Counter(a) == Counter(b):
        return "REORDERED"
    if _subsequence(b, a):
        return "REMOVED"
    if _subsequence(a, b):
        return "INSERTED"
    return "CHANGED"


def compare(handoff_pin, before, after, *, read_bytes=read_saved_file):
    """Both selections must independently reproduce the same original handoff."""
    _check_file_sha256(handoff_pin)
    sides = {}
    for side, (pin, files) in (("before", before), ("after", after)):
        try:
            result = receive(pin, handoff_pin, files, read_bytes=read_bytes)
        except InvalidEvidence as error:
            return {"status": "REJECTED", "side": side, "reason": str(error)}
        if result["recordAction"] != "MATCHED":
            return {"status": "INCOMPLETE", "side": side, "reason": result["reason"],
                    "missing": result["missing"], "unexpected": result["unexpected"]}
        sides[side] = {key: result[key] for key in ("recordSha256", "status", "reason", "rows", "issues")}

    report = _report(handoff_pin, result["requestNumber"], result["intentSha256"], **sides)
    return {"status": report["status"], "report": report, "reportSha256": sha256(_canonical(report)).hexdigest()}


def _report(handoff_pin, request_number, intent_pin, before, after):
    sides = {"before": before, "after": after}
    # Compare raw fingerprints, not derived fields such as "comparedTo" or the filenames.
    a, b = ([row["snapshotSha256"] for row in s["rows"][1:]] for s in sides.values())
    changed = [slot for slot, (left, right) in enumerate(zip_longest(a, b), 1) if left != right]
    relation = _relation(a, b)
    hold = relation not in ("SAME", "APPENDED") or any(s["status"] == "NEEDS_REVIEW" for s in sides.values())
    status = "NEEDS_REVIEW" if hold else "CONSISTENT"
    return {"schema": SCHEMA, "handoffSha256": handoff_pin, "requestNumber": request_number,
            "intentSha256": intent_pin, **sides, "relation": relation, "status": status,
            "differentSlots": changed, "firstDifference": changed[0] if changed else None}


@dataclass
class _Diagnostics:
    """Local display context only. Never include paths in the report or stdout."""
    side: str = ""
    paths: tuple = ()
    reversed_report: bool = False


def compare_folders(handoff_pin, before, after, *, diagnostics=None):
    for pin in (handoff_pin, before[0], after[0]):
        _check_file_sha256(pin)

    def inventory(side, original=None):
        try:
            entries = _inventory(folders[side])
            if original is not None and entries != original:
                raise InvalidEvidence("RECEIVE_FOLDER_CHANGED")
            return entries
        except InvalidEvidence:
            if diagnostics is not None:
                diagnostics.side = side
            raise

    folders = {"before": Path(before[1]), "after": Path(after[1])}
    inventories = {side: inventory(side) for side in folders}
    paths = {side: sorted(entries, key=lambda p: p.name) for side, entries in inventories.items()}
    result = compare(handoff_pin, (before[0], paths["before"]), (after[0], paths["after"]))
    for side, entries in inventories.items():
        inventory(side, entries)
    if diagnostics is not None and result.get("unexpected"):
        diagnostics.paths = tuple(paths[result["side"]])
    return result


def _exchange(args, before, after, diagnostics):
    claimed = None
    if args.check_report:
        path, pin = args.check_report
        try:
            claimed = _pinned_bytes(Path(path), pin.lower(), read_bytes=read_saved_file)
        except OSError as error:
            raise InvalidEvidence("REPORT_UNAVAILABLE") from error
        except InvalidEvidence as error:
            raise InvalidEvidence("REPORT_" + str(error)) from error

    result = compare_folders(args.handoff_sha256, before, after, diagnostics=diagnostics)
    if "report" not in result:
        return result
    raw = _canonical(result["report"])
    if claimed is not None:
        if claimed != raw:
            # Only the two independently verified sets can explain a reversal.
            if diagnostics is not None:
                report = result["report"]
                reverse = _report(report["handoffSha256"], report["requestNumber"], report["intentSha256"],
                                  report["after"], report["before"])
                diagnostics.reversed_report = claimed == _canonical(reverse)
            raise InvalidEvidence("REPORT_RECOMPUTATION_MISMATCH")
        result["reportAction"] = "MATCHED"
    if args.save_report:
        try:
            if any(args.save_report.parent.samefile(folder) for _, folder in (before, after)):
                raise InvalidEvidence("OUTPUT_IN_RECEIVE_FOLDER")
            _write_new(args.save_report, raw)
        except OSError as error:
            raise InvalidEvidence("REPORT_WRITE_FAILED") from error
        except InvalidEvidence as error:
            raise InvalidEvidence(str(error).replace("RECORD_", "REPORT_")) from error
        result["reportAction"] = "SAVED"
    return result


def _positions(rows):
    # Slot zero is the shared handoff. Count mentions, not copies in the folder.
    positions = {}
    for row in rows[1:]:
        positions.setdefault(row["snapshotSha256"], []).append(row["slot"])
    return positions


def _show_occurrences(report, show, label):
    a, b = (_positions(report[key]["rows"]) for key in ("before", "after"))
    counts_a = Counter({pin: len(slots) for pin, slots in a.items()})
    counts_b = Counter({pin: len(slots) for pin, slots in b.items()})
    fewer, more = sum((counts_a - counts_b).values()), sum((counts_b - counts_a).values())
    shifted = len(report["differentSlots"])
    show(label((f"{shifted} 个位置不同。按指纹统计补件，B 比 A 少 {fewer} 次，多 {more} 次。",
                f"{shifted} differing positions. Snapshot occurrences in B vs A: {fewer} fewer, {more} more.")))
    show(label((f"仅 A 有的指纹 {len(a.keys() - b.keys())} 个，仅 B 有的指纹 {len(b.keys() - a.keys())} 个。",
                f"Distinct fingerprints only in A: {len(a.keys() - b.keys())}, only in B: {len(b.keys() - a.keys())}.")))

    def describe(slots):
        return ", ".join(f"#{slot}" for slot in slots) or "—"

    repeated = False
    for pin in dict.fromkeys([*a, *b]):
        left, right = a.get(pin, []), b.get(pin, [])
        if left == right and len(left) == 1:
            continue
        repeated |= max(len(left), len(right)) > 1
        show(f"  {pin} · A ({len(left)}) {describe(left)} · B ({len(right)}) {describe(right)}")
    if repeated:
        show(label(("同一指纹可重复出现。仅凭位置无法区分相同副本。",
                    "A fingerprint can recur. Positions cannot identify individual identical copies.")))


def _failure_hint(reason, diagnostics, zh):
    if diagnostics.reversed_report:
        return ("报告与反向重算的字节完全吻合。请向交接人核对 --before 和 --after 的顺序，再按原方向复核。"
                if zh else "The report matches the reverse order byte for byte. Confirm the order of --before and "
                "--after with the sender and check again.")
    if reason == "REPORT_RECOMPUTATION_MISMATCH":
        return ("报告与两组原件重算的结果不符。请核对报告来源和两组调查记录。"
                if zh else "The report differs from the recomputed result. Check its source and both review records.")
    if reason == "REPORT_UNAVAILABLE":
        return ("无法读取报告。请确认 --check-report 指向解压后的报告文件。" if zh else
                "Cannot read the report. Point --check-report at the extracted report file.")
    if reason == "REPORT_FILE_TOO_LARGE":
        return ("报告过大。请索取未经改写的报告原件。" if zh else
                "The report is too large. Obtain the unmodified original.")
    if reason in ("REPORT_FILE_DIGEST_MISMATCH", "REPORT_INVALID_FILE_SHA256"):
        return ("请核对 --check-report 的报告原件和独立取得的 SHA-256。不要用当前文件的新指纹替换。"
                if zh else "Check the original --check-report file and its independently obtained SHA-256. "
                "Do not substitute a new digest from this file.")
    if reason in ("MISSING_ANCHORS", "INVALID_RECEIVE_FOLDER", "INVALID_FOLDER_ENTRY",
                  "INCOMPLETE_FILES", "TOO_MANY_FILES"):
        return ("--before 配 A 组记录指纹和 A 目录，--after 配 B 组记录指纹和 B 目录。difference.json 留在两组之外。"
                if zh else "Pair --before with A's record digest and folder, --after with B's. "
                "Keep difference.json outside both folders.")
    return ""


def _summary(result, locale, diagnostics):
    zh = locale == "zh-CN"
    def show(text):
        print(text, file=sys.stderr)
    def label(pair):
        return pair[0 if zh else 1]
    if "report" not in result:
        side = {"before": "A", "after": "B"}.get(result.get("side", diagnostics.side), "")
        reason = result["reason"]
        problem = f"{side} {reason}".strip()
        if result["status"] == "INCOMPLETE":
            show(problem)
            _file_summary(result, locale, paths=diagnostics.paths)
        else:
            show(problem + " · " + label(("无法完成对照，暂停写入。", "Comparison unavailable. Pause writes.")))
        for hint in (_folder_hint(reason, zh), _failure_hint(reason, diagnostics, zh)):
            if hint:
                show(hint)
        return
    report = result["report"]
    show(report["requestNumber"] + " · " + label(RELATIONS[report["relation"]]))
    _show_occurrences(report, show, label)
    for name, side in (("A", report["before"]), ("B", report["after"])):
        show(name + " · " + label(VERDICTS[side["status"]]) + " · " + side["reason"])
        for issue in side["issues"]:
            against = f" ↔ #{issue['against']}" if "against" in issue else ""
            reason = issue["reason"]
            show(f"  #{issue['slot']}{against} · " + label(MESSAGES.get(reason, (reason, reason))))
    if report["firstDifference"]:
        show(label(("首次不同", "First difference")) + f" #{report['firstDifference']}")
    for slot in report["differentSlots"]:
        for name, side in (("A", report["before"]), ("B", report["after"])):
            rows = side["rows"]
            value = label(("无此项", "Absent"))
            if slot < len(rows):
                row = rows[slot]
                value = label(VERDICTS[row["status"]]) + " · " + row["snapshotSha256"]
                if "duplicateOf" in row:
                    value += label((" · 重复 #", " · Duplicate of #")) + str(row["duplicateOf"])
            show(f"#{slot} {name} · {value}")
    if result.get("reportAction"):
        show(result["reportAction"] + " · SHA-256 " + result["reportSha256"])
    if result["status"] == "NEEDS_REVIEW":
        held = [name for name, side in (("A", report["before"]), ("B", report["after"]))
                if side["status"] == "NEEDS_REVIEW"]
        if held:
            show(label(("仍需人工核对的调查组 ", "Manual review still required for ")) + " / ".join(held))
        else:
            show(label(("两组各自已有结论，但 B 没有完整保留 A 的补件顺序。",
                        "Both reviews have verdicts, but B does not preserve A as its opening sequence.")))
        show(label(("保留两套原件，暂停写入，交人工核对。", "Keep both sets. Pause writes for manual review.")))
    else:
        show(label(("顺序一致不代表授权重试。", "Consistent ordering does not authorize a retry.")))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--handoff-sha256", required=True, type=str.lower, action=Once)
    for flag in ("--before", "--after"):
        parser.add_argument(flag, required=True, nargs=2, action=Once, metavar=("RECORD_SHA256", "FOLDER"))
    exchange = parser.add_mutually_exclusive_group()
    exchange.add_argument("--save-report", type=Path, action=Once, help="write a new report outside both folders")
    exchange.add_argument("--check-report", nargs=2, action=Once, metavar=("FILE", "SHA256"),
                          help="check the pinned report against both complete sets of files")
    exchange.add_argument("--print-request", choices=tuple(SUMMARY), action=Once,
                          help="print only the first incomplete side's web missing-file list")
    exchange.add_argument("--save-request", nargs=2, action=Once, metavar=("LANG", "FILE"),
                          help="create a new UTF-8 request for the first incomplete side outside both folders")
    exchange.add_argument("--check-request", type=Path, action=Once, metavar="FILE",
                          help="compare an old list for the first incomplete side. Exit 2 if current, 3 otherwise.")
    parser.add_argument("--summary", choices=tuple(SUMMARY))
    args = parser.parse_args(argv)
    if args.save_request and args.save_request[0] not in SUMMARY:
        parser.error("use zh-CN or en-US when saving a list")
    if (args.print_request or args.save_request or args.check_request) and args.summary:
        parser.error("use list options without --summary")
    diagnostics = _Diagnostics() if args.summary else None
    try:
        before, after = ((pin.lower(), Path(folder)) for pin, folder in (args.before, args.after))
        result = _exchange(args, before, after, diagnostics)
    except InvalidEvidence as error:
        result = {"status": "REJECTED", "reason": str(error)}
    if args.summary:
        _summary(result, args.summary, diagnostics)
    if args.print_request or args.save_request or args.check_request:
        # Keep the side and its trusted pin together, even if both sets need the same bytes.
        side, pin = ("B", after[0]) if result.get("side") == "after" else ("A", before[0])
        if args.check_request:
            return _check_request(result, pin, args.handoff_sha256, side, args.check_request)
        if args.save_request:
            locale, path = args.save_request
            return _save_request(result, pin, args.handoff_sha256, side, locale, Path(path),
                                 folders=(before[1], after[1]))
        _print_request(result, pin, args.handoff_sha256, side, args.print_request)
    else:
        print(json.dumps(result, sort_keys=True))
    return {"CONSISTENT": 0, "NEEDS_REVIEW": 2, "INCOMPLETE": 2, "REJECTED": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
