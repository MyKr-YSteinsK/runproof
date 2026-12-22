"""Triage explicitly selected Reference Agent investigations and original Witnesses offline."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from integrations.jiuwenswarm.saved_request import check_saved_artifact
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import (
    READBACK_DIFFERS, _execution_snapshot, _readback_changes, witness_matches_session,
)
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict

from .batch_report import MAX_BYTES, read_report, save_report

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
    groups = _collect(investigations, witnesses)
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
    parser.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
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
