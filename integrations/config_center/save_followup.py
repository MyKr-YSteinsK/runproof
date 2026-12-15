"""Recheck ordered ConfigCenter readbacks without losing earlier evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from .save_evidence import (
    EXIT, InvalidEvidence, Once, SUMMARY, _pinned, _read_bytes, _read_original_handoff,
    _snapshot, inspect_save, recheck_handoff_details,
)
from .save_handoff import verified_handoff

MAX_FOLLOW_UPS = 8
SCHEMA = "rpf-config-save-followup-v1"
CONFLICT = "CONTRADICTORY_EVIDENCE"
MESSAGES = {
    "LOWER_VERSION": ("版本低于前一份可比读回，请核对顺序", "Lower version, check the supplied order"),
    "VERSION_CONTENT_CONFLICT": ("同版本的配置内容冲突", "Different settings at the same version"),
    "ORIGINAL_REQUEST_MISMATCH": ("补错请求", "Different request"),
    "TARGET_MISMATCH": ("补件来自另一套数据库", "Different database"),
    "FILE_DIGEST_MISMATCH": ("文件指纹不符", "File digest mismatch"),
    "READBACK_UNAVAILABLE": ("缺少读回", "Readback unavailable"),
    CONFLICT: ("证据冲突", "Conflicting evidence"),
}


def _read_follow_up(intent, path, pin, read_bytes):
    try:
        snapshot = _snapshot(_pinned(path, pin, read_bytes=read_bytes))
        return inspect_save(intent, snapshot), snapshot
    except OSError:
        return {"status": "REJECTED", "reason": "READBACK_UNAVAILABLE"}, None
    except InvalidEvidence as error:
        return {"status": "REJECTED", "reason": str(error)}, None


def review(note, intent_path, snapshot_path, follow_ups, *, read_bytes=_read_bytes):
    """Slot zero is the handoff. Input order is supplied, never inferred from file dates."""
    if not 1 <= len(follow_ups) <= MAX_FOLLOW_UPS:
        raise InvalidEvidence("INVALID_FOLLOW_UP_COUNT")
    original, checked, intent, snapshot = recheck_handoff_details(
        note, intent_path, snapshot_path, read_bytes=read_bytes)
    if checked is None:
        raise InvalidEvidence(original["reason"])

    rows, seen, terminal, versions = [], {}, {}, {}
    previous = None
    issues = []
    for slot in range(len(follow_ups) + 1):
        if slot:
            path, pin = follow_ups[slot - 1]
            result, snapshot = _read_follow_up(intent, path, pin, read_bytes)
            record = verified_handoff(result, intent["before"]["version"], note["intentSha256"], pin)
        else:
            result, record = original, checked
        status, reason = result["status"], result["reason"]
        row = {"slot": slot, "status": status, "reason": reason}
        rows.append(row)
        if record is None:
            issues.append({"slot": slot, "reason": reason})
            continue

        row.update({key: record[key] for key in ("snapshotSha256", "originalVersion", "currentVersion")})
        pin = record["snapshotSha256"]
        if pin and pin in seen:
            row["duplicateOf"] = seen[pin]
        elif pin:
            seen[pin] = slot

        if reason in {CONFLICT, "DIFFERENT_REQUEST", "INVALID_RECEIPT", "HISTORY_OR_STATE_MISMATCH"}:
            issues.append({"slot": slot, "reason": reason})
        if status.startswith("CONFIRMED_"):
            for other, index in terminal.items():
                if status != other:
                    issues.append({"slot": slot, "reason": CONFLICT, "against": index})
            terminal.setdefault(status, slot)

        current = snapshot and snapshot["current"]
        if current is None:
            continue
        version = current["version"]
        first, digest = versions.setdefault(version, (slot, current["settingsSha256"]))
        if digest != current["settingsSha256"]:
            issues.append({"slot": slot, "reason": "VERSION_CONTENT_CONFLICT", "against": first})
        if previous is not None:
            index, last = previous
            row["comparedTo"] = index
            row["change"] = "HIGHER" if version > last else "EQUAL" if version == last else "LOWER"
            if version < last:
                issues.append({"slot": slot, "reason": "LOWER_VERSION", "against": index})
        previous = slot, version

    return {"schema": SCHEMA, "requestNumber": note["requestNumber"], "intentSha256": note["intentSha256"],
            "beforeVersion": note["beforeVersion"], "rows": rows, "issues": issues,
            "status": "NEEDS_REVIEW" if issues else rows[-1]["status"],
            "reason": issues[0]["reason"] if issues else rows[-1]["reason"]}


def _summary(result, locale):
    zh = locale == "zh-CN"
    def show(message):
        print(message, file=sys.stderr)

    show(f"{result['requestNumber']} · " + (f"保存前版本 {result['beforeVersion']}，按提交顺序核对" if zh
         else f"Version before save {result['beforeVersion']}, in supplied order"))
    for row in result["rows"]:
        slot = row["slot"]
        title = ("原交接" if zh else "Handoff") if not slot else (f"补件 {slot}" if zh else f"Follow-up {slot}")
        saved, observed = row.get("originalVersion") or "—", row.get("currentVersion") or "—"
        versions = f"原请求保存版本 {saved}，采集时版本 {observed}" if zh else f"Saved {saved}, observed {observed}"
        same = ""
        if "duplicateOf" in row:
            same = (" · 字节相同 #" if zh else " · Identical to #") + str(row["duplicateOf"])
        show(f"#{slot} {title} · {row['status']} · {row['reason']} · {versions}{same}")
    for item in result["issues"]:
        reason = item["reason"]
        message = MESSAGES.get(reason, (reason, reason))[0 if zh else 1]
        against = f" ↔ #{item['against']}" if "against" in item else ""
        show(f"#{item['slot']}{against} · {message}")
    show(SUMMARY[locale][result["status"]])


def _canonical(record):
    # Preserve the JSON types as well as the values (False is not slot 0).
    return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _read_record(pair):
    path, pin = pair
    try:
        return _pinned(Path(path), pin.lower())
    except OSError as error:
        raise InvalidEvidence("RECORD_UNAVAILABLE") from error
    except InvalidEvidence as error:
        raise InvalidEvidence("RECORD_" + str(error)) from error


def _exchange(result, args, claimed):
    if not args.save_record and not args.check_record:
        return result
    if any("snapshotSha256" not in row for row in result["rows"]):
        return result | {"recordAction": "INCOMPLETE"}
    raw = _canonical(result)
    if args.check_record:
        if _canonical(claimed) != raw:
            raise InvalidEvidence("RECORD_RECOMPUTATION_MISMATCH")
        return result | {"recordAction": "MATCHED", "recordSha256": args.check_record[1].lower()}
    try:
        with args.save_record.open("xb") as output:
            output.write(raw)
    except FileExistsError as error:
        raise InvalidEvidence("RECORD_ALREADY_EXISTS") from error
    except OSError as error:
        raise InvalidEvidence("RECORD_WRITE_FAILED") from error
    return result | {"recordAction": "SAVED", "recordSha256": sha256(raw).hexdigest()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("intent", type=Path)
    parser.add_argument("--handoff", action=Once, type=Path, required=True)
    parser.add_argument("--handoff-sha256", action=Once, type=str.lower, required=True)
    parser.add_argument("--snapshot", action=Once, type=Path, help="original snapshot listed in the handoff")
    parser.add_argument("--follow-up", action="append", nargs=2, metavar=("FILE", "SHA256"), required=True,
                        help="supply 1 to 8 readbacks in order with independent digests")
    parser.add_argument("--summary", choices=tuple(SUMMARY))
    exchange = parser.add_mutually_exclusive_group()
    exchange.add_argument("--save-record", action=Once, type=Path, help="create a new portable review record")
    exchange.add_argument("--check-record", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                          help="verify the trusted record and recompute it from the original files")
    args = parser.parse_args(argv)
    try:
        claimed = _read_record(args.check_record) if args.check_record else None
        note = _read_original_handoff(args)
        result = review(note, args.intent, args.snapshot, [(Path(p), pin.lower()) for p, pin in args.follow_up])
        result = _exchange(result, args, claimed)
        if args.summary:
            _summary(result, args.summary)
            if "recordAction" in result:
                print(result["recordAction"], result.get("recordSha256", ""), file=sys.stderr)
    except OSError:
        result = {"status": "REJECTED", "reason": "ORIGINAL_INTENT_UNAVAILABLE"}
    except InvalidEvidence as error:
        result = {"status": "REJECTED", "reason": str(error)}
    print(json.dumps(result, sort_keys=True))
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
