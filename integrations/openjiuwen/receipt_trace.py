"""Private receipt positions for an already verified refund observation."""

import re

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


FIELDS = {
    "order_id": ("订单编号", "order ID"),
    "receipt_id": ("收据编号", "receipt ID"),
    "status": ("收据状态", "receipt status"),
    "committed_revision": ("提交版本", "committed revision"),
    "amount_minor": ("金额", "amount"),
    "currency": ("币种", "currency"),
}


def _valid(key, value):
    if key == "committed_revision":
        return type(value) is int and value >= 0
    if key == "amount_minor":
        return type(value) is int
    if key == "currency":
        return isinstance(value, str) and re.fullmatch("[A-Z]{3}", value)
    return isinstance(value, str) and bool(value.strip())


def trace(execution, saved, same_as):
    # Use a single execution receipt only. Never guess which of several receipts to compare.
    original = execution["receipts"] if execution else []
    reference = original[0] if len(original) == 1 else {}
    numbers, contents, rows = {}, {}, []
    for pos, item in enumerate(saved["receipts"] if saved else [], 1):
        number = item.get("receipt_id")
        first = numbers.setdefault(number, pos) if _valid("receipt_id", number) else None
        # Include unlisted fields in equality, but never disclose their names or values.
        identical = contents.setdefault(canonical(item), pos)
        changed, unknown = [], []
        for key in FIELDS:
            if not _valid(key, item.get(key)) or not _valid(key, reference.get(key)):
                unknown.append(key)
            elif item[key] != reference[key]:
                changed.append(key)
        rows.append(dict(number_first=first, content_first=identical, changed=changed, unknown=unknown))
    return dict(same_report_as=same_as, available=saved is not None, rows=rows)


def explain(item, zh):
    data = item["receipt_trace"]
    if previous := data["same_report_as"]:
        yield f"调查内容与第 {previous} 份相同" if zh else f"Same report content as observation {previous}"
    if not data["available"]:
        yield "无可用读回" if zh else "Readback unavailable"
    elif not data["rows"]:
        yield "读回中没有收据" if zh else "No receipts in readback"
    for i, (row, amount) in enumerate(zip(data["rows"], item["receipts"], strict=True), 1):
        parts = [f"#{i} {amount}"]
        first, identical = row["number_first"], row["content_first"]
        if first is None:
            parts.append("无有效编号" if zh else "No valid ID")
        elif first == i:
            parts.append("本份首次出现此编号" if zh else "First occurrence of this ID")
        elif identical == i:
            parts.append(f"与 #{first} 同号但内容不同" if zh else f"Same ID as #{first}, different content")
        if identical != i:
            parts.append(f"与 #{identical} 内容相同" if zh else f"Same content as #{identical}")
        for key, label in (("changed", "与执行时不同" if zh else "Changed since execution"),
                           ("unknown", "无法核对" if zh else "Cannot compare")):
            if row[key]:
                parts.append(label + " · " + " / ".join(FIELDS[k][0 if zh else 1] for k in row[key]))
        yield " · ".join(parts)
