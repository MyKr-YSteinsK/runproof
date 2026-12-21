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
REPORT_LIMIT = 4 * LIMIT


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


def read_file(filename, limit=LIMIT):
    path = Path(filename)
    if path.is_symlink() or not path.is_file():
        raise ValueError
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError
    return data


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def reject_number(value):
    raise ValueError


def same_value(expected, actual):
    # JSON true and 1 compare equal in Python, including inside a list.
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(same_value(x, y) for x, y in zip(expected, actual))
    if isinstance(expected, dict):
        return expected.keys() == actual.keys() and all(same_value(v, actual[k]) for k, v in expected.items())
    return expected == actual


def difference(expected, received):
    # Only name fields and rows taken from our own reconstruction.
    if not isinstance(received, dict):
        return {"reason": "INVALID_REPORT"}
    for key, value in expected.items():
        actual = received.get(key)
        if key == "events" and isinstance(actual, list):
            for index, event in enumerate(value):
                other = actual[index] if index < len(actual) else None
                if not same_value(event, other):
                    field = "events"
                    if isinstance(other, dict):
                        field = next((k for k, v in event.items() if not same_value(v, other.get(k))), "events")
                    return {"reason": "EVENT_MISMATCH", "event": index + 1, "rows": event["rows"], "field": field}
            if len(actual) == len(value):
                continue
        if not same_value(value, actual):
            return {"reason": "FIELD_MISMATCH", "field": key}
    if expected.keys() != received.keys():
        return {"reason": "EXTRA_FIELDS"}
    return None


def report_action(expected, filename, save, pin):
    if save:
        raw = (json.dumps(expected, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with Path(filename).open("xb") as stream:
                stream.write(raw)
        except FileExistsError:
            return {"reason": "OUTPUT_EXISTS"}
        except (OSError, ValueError):
            return {"reason": "SAVE_FAILED"}
    else:
        try:
            raw = read_file(filename, REPORT_LIMIT)
        except (OSError, ValueError):
            return {"reason": "REPORT_UNREADABLE"}
    digest = hashlib.sha256(raw).hexdigest()
    if not save:
        if pin is not None and digest != pin:
            return {"reason": "DIGEST_MISMATCH"}
        try:
            received = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields,
                                  parse_float=reject_number, parse_constant=reject_number)
        except (ValueError, RecursionError):
            return {"reason": "INVALID_REPORT"}
        mismatch = difference(expected, received)
        if mismatch:
            return mismatch
    return {"status": "SAVED" if save else "MATCHED", "report_sha256": digest,
            "pin_checked": pin is not None, "review_events": expected["review_events"]}


def report_summary(result, zh):
    if "reason" not in result:
        if result["status"] == "SAVED":
            yield "已另存报告。" if zh else "Report saved."
        elif result["pin_checked"]:
            yield "文件指纹及报告内容均吻合。" if zh else "File digest and report contents match."
        else:
            yield "报告内容吻合。未指定报告指纹。" if zh else "Report contents match. No file digest supplied."
        yield "SHA-256 " + result["report_sha256"]
        return
    messages = {
        "OUTPUT_EXISTS": ("目标已存在，请另选新文件名。", "Target exists. Choose a new file name."),
        "SAVE_FAILED": ("未能完成保存，请检查目标文件。", "Save failed. Check the target file."),
        "BEFORE_UNREADABLE": ("请检查补件前的原表。", "Check the original CSV before supplementation."),
        "AFTER_UNREADABLE": ("请检查补件后的新表。", "Check the updated CSV."),
        "REPORT_UNREADABLE": ("请检查报告路径与 4 MiB 大小限制。", "Check the report path and 4 MiB limit."),
        "DIGEST_MISMATCH": ("报告文件指纹不符。", "Report file digest mismatch."),
        "INVALID_REPORT": ("报告格式无效。", "Invalid report format."),
        "EXTRA_FIELDS": ("报告有额外字段。", "Report contains extra fields."),
        "FIELD_MISMATCH": ("报告字段不符", "Report field mismatch"),
        "EVENT_MISMATCH": ("报告与重算不符，核对数据行", "Event mismatch. Check data rows"),
    }
    detail = messages[result["reason"]][0 if zh else 1]
    if "rows" in result:
        detail += " " + ", ".join(map(str, result["rows"]))
    if "field" in result:
        titles = {"before_sha256": "补件前的原表指纹", "after_sha256": "补件后的新表指纹",
                  "added_flags": "新增疑点", "persisting_flags": "持续疑点", "cleared_flags": "消失的疑点",
                  "flags": "当前疑点", "events": "事件清单", "rows": "通知行", "filled_rows": "补件行",
                  "review_events": "待查事件数", "previous_review_events": "原待查事件数",
                  "unknown_rows": "凭证未确认行", "receipt_groups": "凭证分组", "payload_groups": "内容分组",
                  "shared_receipts": "跨事件共用凭证", "distinct_receipts": "不同凭证数",
                  "delivery": "投递情况", "status": "报告状态", "writes_authorized": "写入授权"}
        detail += " · " + (titles[result["field"]] if zh else result["field"])
    yield detail
    yield "保留原件，暂停写入。不要采信这份报告。" if zh else "Keep originals. Pause writes. Do not rely on this report."


def handle_report(args, locale):
    save = args[0] == "--save-report"
    pin = None
    if not save and len(args) == 6 and args[4] == "--report-sha256" and re.fullmatch("[a-fA-F0-9]{64}", args[5]):
        pin = args[5].lower()
        args = args[:4]
    if len(args) != 4 or args[3].startswith("--"):
        raise ValueError
    tables = []
    for path, reason in zip(args[1:3], ("BEFORE_UNREADABLE", "AFTER_UNREADABLE")):
        try:
            tables.append(read_file(path))
        except (OSError, ValueError):
            result = {"status": "REJECTED", "reason": reason, "writes_authorized": False}
            if locale:
                print("\n".join(report_summary(result, locale == "zh-CN")), file=sys.stderr)
            return result
    expected = compare(*tables)
    if expected["status"] == "INCOMPATIBLE":
        if locale:
            print("\n".join(comparison_summary(expected, locale == "zh-CN")), file=sys.stderr)
        return expected
    action = report_action(expected, args[3], save, pin)
    result = {"status": "REJECTED", "before_sha256": expected["before_sha256"],
              "after_sha256": expected["after_sha256"], "writes_authorized": False, **action}
    if locale:
        zh = locale == "zh-CN"
        print("\n".join(report_summary(result, zh)), file=sys.stderr)
        if "reason" not in result:
            print("\n".join(summary(expected, zh)), file=sys.stderr)
    return result


def main(args):
    locale = None
    try:
        if len(args) >= 3 and args[-2] == "--summary" and args[-1] in ("zh-CN", "en-US"):
            locale = args[-1]
            args = args[:-2]
        if args and args[0] in ("--check-report", "--save-report"):
            result = handle_report(args, locale)
            print(json.dumps(result, separators=(",", ":")))
            if result["status"] not in ("SAVED", "MATCHED"):
                return 3
            return 2 if result["review_events"] else 0
        if len(args) == 3 and args[0] == "--compare":
            report = compare(read_file(args[1]), read_file(args[2]))
        elif len(args) == 1 and args[0] != "--compare":
            report = audit(read_file(args[0]))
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
