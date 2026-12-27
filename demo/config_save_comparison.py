"""Verify a received comparison of three controlled ConfigCenter saves."""

import argparse
from itertools import combinations
import os
from pathlib import Path
import re
import sys

from integrations.config_center.save_evidence import (
    InvalidEvidence, SUMMARY, _pinned, _pinned_bytes, recheck_handoff, settings_text,
)
from integrations.config_center.save_handoff import read_pinned_handoff
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest


SCHEMA = "runproof-config-save-comparison/v1"
CASES = {"committed": "CONFIRMED_COMMITTED", "rolled-back": "CONFIRMED_ROLLED_BACK", "needs-review": "NEEDS_REVIEW"}
LOCAL = Path(__file__).resolve().parents[1] / ".local"


def _read(path, maximum):
    path = _plain(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def _attachments(folder, case, pin, issues):
    # Trust dependency names only after authenticating their parent. Capture the exact
    # bytes for recheck_handoff so diagnosis never reopens a file after checking it.
    try:
        raw, note = read_pinned_handoff(folder / "handoff.txt", pin, read_bytes=_read)
    except (ValueError, OSError) as error:
        issues.append({"file": f"{case}/handoff.txt", "reason": _rejected(error)["reason"], "sha256": pin})
        return
    files = {folder / "handoff.txt": raw}
    for name, key in (("intent.json", "intentSha256"), ("snapshot.json", "snapshotSha256")):
        path, expected = folder / name, note[key]
        if expected is None:
            if os.path.lexists(path):
                issues.append({"file": f"{case}/{name}", "reason": "HANDOFF_SNAPSHOT_UNEXPECTED"})
            continue
        try:
            files[path] = _pinned_bytes(path, expected, read_bytes=_read)
        except (ValueError, OSError) as error:
            issues.append({"file": f"{case}/{name}", "reason": _rejected(error)["reason"], "sha256": expected})
    return files


def _verify_case(folder, case, handoff_sha256, files=None, settings=None):
    def read(path, maximum):
        return _read(path, maximum) if files is None else files[path]

    _, note = read_pinned_handoff(folder / "handoff.txt", handoff_sha256, read_bytes=read)
    snapshot = folder / "snapshot.json"
    present = os.path.lexists(snapshot) if files is None else snapshot in files
    result, checked, intent = recheck_handoff(
        note, folder / "intent.json", snapshot if present else None, read_bytes=read, settings=settings,
    )
    if checked is None:
        raise InvalidEvidence(result["reason"])
    if result["status"] != CASES[case]:
        raise InvalidEvidence("COMPARISON_CASE_MISMATCH")
    target = intent["target"]
    row = result | {
        "case": case, "backend": "mysql" if "database" in target else "h2",
        "targetSha256": digest(target), "beforeVersion": intent["before"]["version"],
        "handoffSha256": handoff_sha256, "intentSha256": note["intentSha256"], "snapshotSha256": note["snapshotSha256"],
    }
    return row, intent


def _rejected(error, case=None):
    reason = str(error)
    if isinstance(error, OSError):
        reason = "COMPARISON_FILE_UNAVAILABLE"
    elif not re.fullmatch(r"[A-Z_0-9]+", reason):
        reason = "MALFORMED_COMPARISON"
    result = {"status": "REJECTED", "reason": reason}
    if case is not None:
        result["case"] = case
    return result


def _overlaps(intents):
    pairs = []
    for left, right in combinations(intents, 2):
        a, b = intents[left], intents[right]
        if a["target"] != b["target"] or a["before"]["version"] != b["before"]["version"]:
            continue
        same = all(a["operation"][key] == b["operation"][key] for key in ("app", "env", "key"))
        pairs.append({"cases": [left, right], "same_setting": same,
                      "same_start": same and a["before"] == b["before"]})
    return pairs


def verify_folder(folder, expected_index, *, diagnose=False, settings=None):
    try:
        folder = Path(os.path.abspath(folder))
        if folder == LOCAL or not folder.is_relative_to(LOCAL):
            raise InvalidEvidence("COMPARISON_DIRECTORY_SCOPE")
        index = _pinned(folder / "comparison.json", expected_index, read_bytes=_read)
        if not isinstance(index, dict) or set(index) != {"schema", "handoffSha256"} or index["schema"] != SCHEMA:
            raise InvalidEvidence("MALFORMED_COMPARISON_INDEX")
        pins = index["handoffSha256"]
        if not isinstance(pins, dict) or set(pins) != set(CASES):
            raise InvalidEvidence("MALFORMED_COMPARISON_INDEX")
    except (ValueError, OSError, RecursionError) as error:
        rejected = _rejected(error)
        if diagnose:
            rejected["file"] = "comparison.json"
        return rejected
    captured = {}
    if diagnose:
        if any(not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin) for pin in pins.values()):
            return {"status": "REJECTED", "reason": "MALFORMED_COMPARISON_INDEX", "file": "comparison.json"}
        issues = []
        for case in CASES:
            captured[case] = _attachments(folder / case, case, pins[case], issues)
        if issues:
            return {"status": "REJECTED", "reason": "COMPARISON_INPUTS", "file_issues": issues}
    rows, intents, captures = [], {}, []
    for case in CASES:
        try:
            row, intent = _verify_case(folder / case, case, pins[case], captured.get(case), captures)
        except (ValueError, OSError, RecursionError) as error:
            return _rejected(error, case)
        rows.append(row)
        intents[case] = intent
    if len({(row["targetSha256"], row["requestNumber"]) for row in rows}) != len(rows):
        return {"status": "REJECTED", "reason": "COMPARISON_DUPLICATE_OPERATION"}
    result = {"status": "CONFIGCENTER_COMPARISON_CHECKED", "comparison_sha256": expected_index, "cases": rows}
    if diagnose:
        result["same_target_version"] = _overlaps(intents)
    if settings is not None:
        settings.extend(captures)
    return result


def print_diagnostics(result, locale):
    zh = locale == "zh-CN"
    if result.get("file"):
        print(f'{result["file"]} · {result["reason"]}', file=sys.stderr)
    for issue in result.get("file_issues", []):
        print(f'{issue["file"]} · {issue["reason"]}', file=sys.stderr)
    for pair in result.get("same_target_version", []):
        if not pair["same_setting"]:
            note = "配置项不同" if zh else "different settings"
        elif not pair["same_start"]:
            note = "同一配置项，写前内容不同" if zh else "same setting, different prior content"
        else:
            note = "同一配置项与写前内容" if zh else "same setting and prior content"
        caution = "同一目标和版本，请按请求编号分别核对" if zh else "Same target and version. Check each request separately"
        print(f'{" / ".join(pair["cases"])} · {note} · {caution}', file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="received comparison directory under .local")
    parser.add_argument("--expect-index-sha256", required=True, action="append",
                        help="SHA-256 of comparison.json from a trusted source")
    parser.add_argument("--summary", choices=tuple(SUMMARY), help="print dispositions to stderr")
    parser.add_argument("--diagnose", action="store_true",
                        help="locate missing or mismatched files and flag requests sharing a target and starting version")
    args = parser.parse_args(argv)
    if len(args.expect_index_sha256) != 1:
        parser.error("--expect-index-sha256 cannot be repeated")
    settings = []
    result = verify_folder(args.folder, args.expect_index_sha256[0], diagnose=args.diagnose, settings=settings)
    if args.summary and result["status"] == "CONFIGCENTER_COMPARISON_CHECKED":
        messages = SUMMARY[args.summary]
        for row, match in zip(result["cases"], settings, strict=True):
            print(f"{row['requestNumber']} · {messages[row['status']]}", file=sys.stderr)
            if match:
                print(settings_text(match, row, args.summary), file=sys.stderr)
    if args.summary and args.diagnose:
        print_diagnostics(result, args.summary)
    print(canonical(result).decode())
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
