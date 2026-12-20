# SPDX-License-Identifier: Apache-2.0
"""Offline callback audit. Output record positions only, never a retry decision."""
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
LIMIT = 1024 * 1024


def audit(data):
    if len(data) > LIMIT:
        raise ValueError
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["source", "event", "payload", "receipt"]:
        raise ValueError
    groups = defaultdict(list)
    owners = defaultdict(set)
    receipt_rows = defaultdict(list)
    for index, row in enumerate(rows, 1):
        if index > 4096 or len(row) != 4:
            raise ValueError
        source, event, payload, receipt = row
        if not all(TOKEN.fullmatch(v) for v in row[:3]) or (receipt != "?" and not TOKEN.fullmatch(receipt)):
            raise ValueError
        groups[source, event].append((index, payload, receipt))
        if receipt != "?":
            owners[source, receipt].add(event)
            receipt_rows[source, receipt].append(index)
    if not groups:
        raise ValueError

    # Report a shared receipt once even if thousands of events cite it.
    shared = {key: indices for key, indices in receipt_rows.items() if len(owners[key]) > 1}
    findings = []
    for (source, _), entries in groups.items():
        receipts = defaultdict(list)
        payloads = defaultdict(list)
        unknown = []
        for index, payload, receipt in entries:
            payloads[payload].append(index)
            if receipt == "?":
                unknown.append(index)
            else:
                receipts[receipt].append(index)
        flags = []
        if len(receipts) > 1:
            flags.append("MULTIPLE_RECEIPTS")
        if any((source, r) in shared for r in receipts):
            flags.append("REUSED_RECEIPT")
        if len(payloads) > 1:
            flags.append("PAYLOAD_CHANGED")
        if unknown:
            flags.append("UNKNOWN")
        findings.append({
            "rows": [i for i, _, _ in entries],
            "delivery": "REDELIVERY" if len(entries) > 1 else "SINGLE",
            "distinct_receipts": len(receipts),
            "flags": flags,
            "receipt_groups": list(receipts.values()),
            "unknown_rows": unknown,
            "payload_groups": list(payloads.values()) if len(payloads) > 1 else [],
        })
    return {
        "status": "CHECKED", "sha256": hashlib.sha256(data).hexdigest(),
        "review_events": sum(bool(item["flags"]) for item in findings),
        "events": findings, "shared_receipts": list(shared.values()), "writes_authorized": False,
    }


def summary(report, zh):
    def positions(rows):
        return ", ".join(map(str, rows))

    def grouped(groups):
        return " / ".join("[" + positions(rows) + "]" for rows in groups)

    count = report["review_events"]
    yield (f"需人工核对 {count} 个事件。数据行从 1 开始，不计表头。" if zh else
           f"Events to review: {count}. Data rows start at 1 after the header.")
    for event in report["events"]:
        if not event["flags"] and event["delivery"] == "SINGLE":
            continue
        yield ("同一事件的通知行 " if zh else "Event rows ") + positions(event["rows"])
        if not event["flags"]:
            yield "  重复投递，表内仅见一张凭证。" if zh else "  Redelivery. Only one receipt appears in the table."
            continue
        if event["receipt_groups"]:
            yield ("  按凭证分组 " if zh else "  Rows by receipt ") + grouped(event["receipt_groups"])
        if "MULTIPLE_RECEIPTS" in event["flags"]:
            yield "  多张凭证，疑似重复执行，需查账。" if zh else "  Multiple receipts. Check for duplicate execution."
        if event["unknown_rows"]:
            yield ("  凭证未确认行 " if zh else "  Unconfirmed receipt rows ") + positions(event["unknown_rows"])
        if event["payload_groups"]:
            yield ("  内容不同，按内容分组 " if zh else "  Payload differs. Rows by payload ") + grouped(event["payload_groups"])
    for rows in report["shared_receipts"]:
        yield ("跨事件共用同一凭证的行 " if zh else "Receipt shared across events at rows ") + positions(rows)
    if count:
        yield "暂停相关写入，保留原件，只读对账。" if zh else "Pause writes. Keep originals and reconcile read-only."
    yield ("通知数不能证明执行次数。本检查不授权重试。" if zh else
           "Delivery counts cannot establish execution counts. This check never authorizes a retry.")


def main(args):
    locale = None
    try:
        if len(args) == 3 and args[1] == "--summary" and args[2] in ("zh-CN", "en-US"):
            locale = args[2]
            args = args[:1]
        if len(args) != 1:
            raise ValueError
        path = Path(args[0])
        if path.is_symlink() or not path.is_file():
            raise ValueError
        with path.open("rb") as stream:
            report = audit(stream.read(LIMIT + 1))
    except (OSError, ValueError, csv.Error):
        if locale:
            print("输入无效，未完成核对。" if locale == "zh-CN" else "Invalid input. Check not completed.", file=sys.stderr)
        print(json.dumps({"status": "INVALID", "writes_authorized": False,
                          "check": "local CSV, header, row length, aliases and size limits"}))
        return 3
    print(json.dumps(report, separators=(",", ":")))
    if locale:
        print("\n".join(summary(report, locale == "zh-CN")), file=sys.stderr)
    return 2 if report["review_events"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
