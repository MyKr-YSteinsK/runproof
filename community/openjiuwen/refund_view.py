"""Rebuild a bilingual, script-free receipt from a checked case and its tool responses."""
from html import escape
from pathlib import Path
from string import Template

HEADERS = (("原行", "Row"), ("回执", "Receipt"), ("请求", "Request"), ("订单", "Order"), ("金额", "Amount"))
FIELDS = {"minor": ("金额", "amount"), "order": ("订单", "order"), "currency": ("币种", "currency"),
          "request": ("请求", "request"), "receipt": ("回执", "receipt")}
STEPS = {
    "rp_evi_request": ("核对登记的两份原件", "Check both registered exports"),
    "rp_settle_match": ("按请求核对本期回执", "Match current receipts to requests"),
    "rp_settle_limits": ("按订单合计，完全相同的通知只计一次", "Check caps, counting identical copies once"),
    "rp_settle_revisions": ("按回执号比较两版", "Compare revisions by receipt ID"),
}
FLAGS = {
    "NO_RECEIPT": ("未找到回执", "Receipt missing"), "MULTIPLE_RECEIPTS": ("多张回执", "Multiple receipts"),
    "RECEIPT_CONFLICT": ("同号回执冲突", "Conflicting receipt"), "UNLISTED_REQUEST": ("未登记请求", "Unlisted request"),
    "ORDER": ("订单不符", "Order mismatch"), "CURRENCY": ("币种不符", "Currency mismatch"),
    "AMOUNT": ("金额不符", "Amount mismatch"), "UNKNOWN_ORDER": ("未登记订单", "Unlisted order"),
    "CONFLICTING_RECEIPT": ("同号回执冲突", "Conflicting receipt"), "ABOVE_LIMIT": ("超过限额", "Above cap"),
}


def both(zh, en):
    return f'<span lang="zh-CN">{escape(zh)}</span><span lang="en">{escape(en)}</span>'


def nums(items):
    return ", ".join(map(str, items)) or "—"


def amount(ccy, value):
    if value is None:
        return "—"
    if ccy == "CNY":
        return f"¥{value // 100:,}.{value % 100:02}"
    return f"{ccy} {value:,} " + both("最小单位", "minor units")


def overview(a):
    if a["missing"]:
        return (both("待补原件，前后账本还不能比较", "An export is missing"),
                both("先按下方指纹找财务补件。已能核对的本期结果保留。", "Ask finance for the exact file below. Keep any current checks."))
    if a["history_block"] == "EMPTY_PREVIOUS_EXPORT":
        return (both("上次导出为空，未完成逐行比较", "The previous export has no rows"),
                both("当前插件需要非空旧表。请确认导出范围。", "This plugin needs a non-empty baseline. Check the export scope."))
    if a["history_block"]:
        return (both("同号回执内容冲突", "One receipt ID has conflicting entries"),
                both("先核对原始流水，不能任选一行比较两版。", "Resolve the conflict before comparing revisions."))
    if "revisions" in a["unresolved"]:
        if a["unresolved"] == ["revisions"]:
            title = both("本期逐笔相符，前后账本有差异", "Current checks match, but the ledger changed")
        else:
            title = both("本期有异常，前后账本也有差异", "Both current checks and history need review")
        return title, both("向财务核对修订原因，保留两次导出。", "Retain both exports and ask finance what changed.")
    if "match" in a["unresolved"]:
        return (both("回执与登记请求不一致", "The receipts do not match the requests"),
                both("按下方原行核对请求、订单和退款金额。", "Check the request, order and amount against the cited rows."))
    if "limits" in a["unresolved"]:
        return (both("逐笔相符，订单合计仍需复核", "Individual refunds match, but order totals need review"),
                both("核对订单限额与各笔退款。两张不同回执可能对应两次分笔退款。", "Check the cap and each refund. Different receipts can be installments."))
    return (both("本期逐笔相符，两次导出未见差异", "Requests, limits and both exports agree"),
            both("这次只核对登记的账本，客户到账仍需支付方确认。", "This checks the supplied ledger only. Confirm customer settlement separately."))


def row_table(rows, headers, highlights):
    head = "".join(f"<th scope='col'>{both(*h)}</th>" for h in headers)
    body = []
    for pos, row in enumerate(rows, 1):
        cells = [str(pos), *row[:-2], amount(*row[-2:])]
        cls = "highlight" if pos in highlights else ""
        tds = "".join(f'<td data-zh="{zh}" data-en="{en}">{value}</td>'
                      for (zh, en), value in zip(headers, cells, strict=True))
        body.append(f'<tr class="{cls}">{tds}</tr>')
    if not body:
        return "<p>" + both("没有记录", "No rows") + "</p>"
    return f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def differences(case, a):
    lines = []
    reg, exports = case["register"], case["exports"]
    highlight = {"current": set(), "previous": set()}
    for slot in a["missing"]:
        name = both("本期", "Current") if slot == "current" else both("上次", "Previous")
        lines.append(f'<div class="notice">{name} · {slot}.json · SHA-256<code>{reg[slot]["sha256"]}</code></div>')
    for slot, groups in a["conflicts"].items():
        for positions in groups:
            highlight[slot].update(positions)
            lines.append(f'<div class="notice">{slot}.json · ' + both("同号冲突行", "Conflicting rows") +
                         f' {nums(positions)}</div>')
    hist = a["history"]
    if hist:
        for item in hist["changed"]:
            fields = " · ".join(both(*FIELDS[k]) for k in item["fields"])
            panels = []
            for slot, zh, en in (("previous", "上次", "Prior"), ("current", "本期", "Current")):
                indices = item[slot + "_rows"]
                highlight[slot].update(indices)
                row = exports[slot][indices[0] - 1]
                value = " · ".join(amount(*row[-2:]) if k in ("minor", "currency") else row[{"request": 1, "order": 2}[k]]
                                   for k in item["fields"] if k != "currency" or "minor" not in item["fields"])
                location = both(f"{zh}第 {nums(indices)} 行", f"{en} rows {nums(indices)}")
                panels.append(f'<div><small>{location}</small><strong>{value}</strong></div>')
            lines.append(f'<h3>{row[0]} · {fields}</h3><div class="change">{panels[0]}<span class="arrow">→</span>{panels[1]}</div>')
            if "minor" in item["fields"] and "currency" not in item["fields"]:
                delta = row[-1] - exports["previous"][item["previous_rows"][0] - 1][-1]
                direction = both("本期减少", "Decrease") if delta < 0 else both("本期增加", "Increase")
                lines.append(f'<p class="delta">{direction} {amount(row[-2], abs(delta))}</p>')
        for direction, slot, label in (("removed", "previous", both("本期少了上次原行", "Missing from current, prior rows")),
                                       ("added", "current", both("本期新增原行", "New current rows"))):
            for positions in hist[direction]:
                highlight[slot].update(positions)
                lines.append(f'<p class="alert">{label} {nums(positions)}</p>')
    for row in a["match_exceptions"] or []:
        highlight["current"].update(row["receipt_rows"])
        flags = " · ".join(both(*FLAGS[flag]) for flag in row["flags"])
        request = row["request_row"]
        request_id = reg["requests"][request - 1][0] if request else "—"
        lines.append(f'<p class="alert">{request_id} · {flags} · {both("本期原行", "Current rows")} {nums(row["receipt_rows"])}</p>')
    return "".join(lines), highlight


def order_totals(reg, assessment):
    content = ""
    for item in assessment["totals"]:
        pos = item["order_row"]
        order, currency, cap = reg["orders"][pos - 1] if pos else ("—", "", None)
        total = amount(currency, item["observed_minor"])
        caption = f'{order} · {both("合计", "Total")} <strong>{total}</strong> / {both("限额", "Cap")} {amount(currency, cap)}'
        flags = " · ".join(both(*FLAGS[f]) for f in item["flags"])
        if item["excess_minor"]:
            flags += " " + amount(currency, item["excess_minor"])
        if flags:
            caption += f' · <strong class="alert">{flags}</strong>'
        content += f'<p>{caption}</p><small>{both("本期原行", "Current rows")} {nums(item["receipt_rows"])}</small>'
    return content


def render(case, report):
    a, exports, reg = report["assessment"], case["exports"], case["register"]
    title, guidance = overview(a)
    body, highlights = differences(case, a)
    if body:
        body = f'<section><h2>{both("先查这里", "Review these rows")}</h2>{body}</section>'
    if "current" in exports:
        count, copies = len(exports["current"]), a["repeat_notifications"]
        repeats = []
        for positions in a["positions"]["current"]:
            if len(positions) > 1 and positions not in a["conflicts"]["current"]:
                receipt = exports["current"][positions[0] - 1][0]
                repeats.append(both(f"{receipt} 第 {nums(positions)} 行只计一次。",
                                    f"{receipt} on rows {nums(positions)} counts once."))
        body += (f'<section><h2>{both("本期退款", "Current refunds")}</h2>'
                 f'<p>{both(f"{count} 条通知中，完全重复 {copies} 条。", f"{count} notifications, {copies} exact repeats.")}</p>'
                 + "".join(f"<small>{item}</small> " for item in repeats)
                 + order_totals(reg, a) + row_table(exports["current"], HEADERS, highlights["current"]) + '</section>')
    originals = ""
    if "previous" in exports:
        originals += (f'<details><summary>{both("上次导出", "Previous export")} · previous.json</summary>'
                      + row_table(exports["previous"], HEADERS, highlights["previous"]) + '</details>')
    originals += (f'<details><summary>{both("登记的请求", "Registered requests")} · register.json</summary>'
                  + row_table(reg["requests"], (HEADERS[0], *HEADERS[2:]), set()) + '</details>')
    body += f'<section>{originals}</section>'
    steps = ""
    for item in report["trace"]:
        flagged = item["result"]["review"]
        cls = "alert" if flagged else ""
        note = both("需核对", "Review") if flagged else both("已核对", "Checked")
        steps += (f'<li class="{cls}"><b>{both(*STEPS[item["tool"]])}</b>'
                  f'<code>{item["tool"]}</code><small>{note}</small></li>')
    skipped = ""
    if a["history_block"]:
        skipped = f'<p>{both("未比较两版", "History not compared")}<br><code>{a["history_block"]}</code></p>'
    sidebar = f'<section><h2>{both("查询顺序", "Tool path")}</h2><ol>{steps}</ol>{skipped}</section>'
    hashes = "".join(f'<dt>{escape(name)}.json</dt><dd><code>{pin}</code></dd>' for name, pin in sorted(report["files"].items()))
    hashes += "".join(f'<dt>runproof-{name}.zip</dt><dd><code>{pin}</code></dd>' for name, pin in sorted(report["plugins"].items()))
    sidebar += f'<section><details><summary>{both("原件与插件指纹", "File and plugin hashes")}</summary><dl>{hashes}</dl></details></section>'
    decision = both("转人工核对", "Manual review") if a["review"] else both("未见差异", "No discrepancies")
    page = Template(Path(__file__).with_suffix(".html").read_text(encoding="utf-8"))
    return page.substitute(
        scope=both("退款对账", "Refund review") + f' · {reg["ledger"]} / {reg["window"]} · v{reg["previous"]["revision"]} → v{reg["current"]["revision"]}',
        status="hold" if a["review"] else "", decision=decision, title=title, guidance=guidance, body=body,
        sidebar=sidebar, boundary=both("仅核对已登记的导出。请用独立收到的报告指纹复算。本页不能批准退款、重试或其他写入。",
                                    "Check the registered exports using an independently supplied report hash. No refund, retry or write is authorized.")
    ).encode("utf-8")
