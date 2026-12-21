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


def parse_rows(data):
    if len(data) > LIMIT:
        raise ValueError
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["source", "event", "payload", "receipt"]:
        raise ValueError
    parsed = []
    for index, row in enumerate(rows, 1):
        if index > 4096 or len(row) != 4:
            raise ValueError
        source, event, payload, receipt = row
        if not all(TOKEN.fullmatch(v) for v in row[:3]) or (receipt != "?" and not TOKEN.fullmatch(receipt)):
            raise ValueError
        parsed.append(row)
    if not parsed:
        raise ValueError
    return parsed


def findings_for(rows):
    groups = defaultdict(list)
    owners = defaultdict(set)
    receipt_rows = defaultdict(list)
    for index, (source, event, payload, receipt) in enumerate(rows, 1):
        groups[source, event].append((index, payload, receipt))
        if receipt != "?":
            owners[source, receipt].add(event)
            receipt_rows[source, receipt].append(index)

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
        "review_events": sum(bool(item["flags"]) for item in findings),
        "events": findings, "shared_receipts": list(shared.values()), "writes_authorized": False,
    }


def audit(data):
    return {"status": "CHECKED", "sha256": hashlib.sha256(data).hexdigest(), **findings_for(parse_rows(data))}


def compare(before, after):
    old, new = parse_rows(before), parse_rows(after)
    pins = {"before_sha256": hashlib.sha256(before).hexdigest(), "after_sha256": hashlib.sha256(after).hexdigest()}
    rejected = {"status": "INCOMPATIBLE", **pins, "writes_authorized": False}
    if len(old) != len(new):
        return {**rejected, "reason": "ROW_COUNT_CHANGED", "before_rows": len(old), "after_rows": len(new)}

    filled = []
    for index, (prior, current) in enumerate(zip(old, new, strict=True), 1):
        if prior[:3] != current[:3]:
            return {**rejected, "reason": "NOTIFICATION_CHANGED", "row": index}
        if prior[3] != current[3]:
            if prior[3] != "?":
                return {**rejected, "reason": "KNOWN_RECEIPT_CHANGED", "row": index}
            filled.append(index)

    # Fixed source/event/payload order keeps the event groups aligned. Recompute
    # both whole tables: filling one row can flag a different, untouched event.
    previous, latest = findings_for(old), findings_for(new)
    for prior, current in zip(previous["events"], latest["events"], strict=True):
        was, now = prior["flags"], current["flags"]
        current["cleared_flags"] = [flag for flag in was if flag not in now]
        current["added_flags"] = [flag for flag in now if flag not in was]
        current["persisting_flags"] = [flag for flag in now if flag in was]
    return {"status": "COMPARED", **pins, "filled_rows": filled,
            "previous_review_events": previous["review_events"], **latest}


def comparison_summary(report, zh):
    if report["status"] == "INCOMPATIBLE":
        if report["reason"] == "ROW_COUNT_CHANGED":
            detail = ("数据行数变化 " if zh else "Row count changed ") + f'{report["before_rows"]} → {report["after_rows"]}'
        else:
            if report["reason"] == "KNOWN_RECEIPT_CHANGED":
                reason = "原有凭证被更改或撤回" if zh else "known receipt changed or withdrawn"
            else:
                reason = "来源、事件或内容变化" if zh else "source, event or payload changed"
            detail = f'第 {report["row"]} 行{reason}' if zh else f'Row {report["row"]} — {reason}'
        yield detail
        yield ("无法作为补件核对。暂停写入，保留两份原件并核对顺序。" if zh else
               "Cannot compare as a supplement. Pause writes, keep both originals and check their order.")
        return
    yield ("待人工核对的事件数 " if zh else "Events to review ") + (
        f'{report["previous_review_events"]} → {report["review_events"]}')
    if report["filled_rows"]:
        yield ("补入凭证的行 " if zh else "Receipt supplied at rows ") + ", ".join(map(str, report["filled_rows"]))
    else:
        yield "没有补入新凭证。" if zh else "No receipts were supplied."


def flag_changes(event, zh):
    labels = {
        "UNKNOWN": "凭证未确认" if zh else "unconfirmed receipt",
        "MULTIPLE_RECEIPTS": "多张凭证" if zh else "multiple receipts",
        "REUSED_RECEIPT": "跨事件共用凭证" if zh else "receipt shared across events",
        "PAYLOAD_CHANGED": "内容不同" if zh else "different payloads",
    }
    for key, title in [("cleared_flags", "已消除的疑点" if zh else "Cleared"),
                       ("added_flags", "新增疑点" if zh else "New"),
                       ("persisting_flags", "仍有疑点" if zh else "Still present")]:
        if event[key]:
            yield "  " + title + " · " + ("、" if zh else ", ").join(labels[f] for f in event[key])


def summary(report, zh):
    def positions(rows):
        return ", ".join(map(str, rows))

    def grouped(groups):
        return " / ".join("[" + positions(rows) + "]" for rows in groups)

    comparing = report["status"] in ("COMPARED", "INCOMPATIBLE")
    count = report.get("review_events")
    if comparing:
        yield from comparison_summary(report, zh)
        if report["status"] == "INCOMPATIBLE":
            return
        yield "数据行从 1 开始，不计表头。" if zh else "Data rows start at 1 after the header."
    else:
        yield (f"需人工核对 {count} 个事件。数据行从 1 开始，不计表头。" if zh else
               f"Events to review: {count}. Data rows start at 1 after the header.")
    for event in report["events"]:
        if not event["flags"] and event["delivery"] == "SINGLE" and not event.get("cleared_flags"):
            continue
        heading = "事件涉及行 " if comparing else "同一事件的通知行 "
        yield (heading if zh else "Event rows ") + positions(event["rows"])
        if comparing:
            yield from flag_changes(event, zh)
        if not event["flags"] and event["delivery"] == "REDELIVERY":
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


def read_csv(filename):
    path = Path(filename)
    if path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        return stream.read(LIMIT + 1)


def main(args):
    locale = None
    try:
        if len(args) >= 3 and args[-2] == "--summary" and args[-1] in ("zh-CN", "en-US"):
            locale = args[-1]
            args = args[:-2]
        if len(args) == 3 and args[0] == "--compare":
            report = compare(read_csv(args[1]), read_csv(args[2]))
        elif len(args) == 1 and args[0] != "--compare":
            report = audit(read_csv(args[0]))
        else:
            raise ValueError
    except (OSError, ValueError, csv.Error):
        if locale:
            print("输入无效，未完成核对。" if locale == "zh-CN" else "Invalid input. Check not completed.", file=sys.stderr)
        print(json.dumps({"status": "INVALID", "writes_authorized": False,
                          "check": "local CSV, header, row length, aliases and size limits"}))
        return 3
    print(json.dumps(report, separators=(",", ":")))
    if locale:
        print("\n".join(summary(report, locale == "zh-CN")), file=sys.stderr)
    if report["status"] == "INCOMPATIBLE":
        return 3
    return 2 if report["review_events"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
