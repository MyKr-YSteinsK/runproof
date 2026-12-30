"""A script-free handoff. Keep decision-time and after-close observations apart."""
from html import escape
from pathlib import Path
from string import Template

from community.openjiuwen import refund_view as view
from integrations.openjiuwen.inquiry.refund_origin import FIELDS as ROW_FIELDS

both = view.both
SLOT = {"previous": ("上次导出", "Prior export"), "current": ("本期导出", "Current export")}
DECISION = {
    "UNRESOLVED": ("当时查不到，停手转人工", "No readback. Stop for review."),
    "REFUND_VERIFIED": ("当时核实退款已提交", "Refund verified at the time"),
    "ROLLED_BACK_NO_EFFECT": ("当时已核实回滚", "Rollback verified at the time"),
}
REASON = {
    "RECEIPT_MISSING": ("没有列出原回执", "Original receipt absent"),
    "EXPORT_MISSING": ("未收到这份导出", "Export missing"),
    "UNRECOGNIZED_RECEIPT": ("本批找不到此回执", "Receipt not found in this session"),
    "RECEIPT_DESPITE_ROLLBACK": ("原操作已回滚，导出却列了回执", "Receipt reported for a rolled-back request"),
    "RECEIPT_FIELDS": ("回执号一致，内容不同", "Receipt ID matches but fields differ"),
}
FIELDS = view.FIELDS | {"receipt": ("回执号", "receipt ID")}
HOLDS = {"request": ("待补原件", "Missing original"), "match": ("请求不符", "Request mismatch"),
         "limits": ("订单合计待核对", "Order total needs review"), "revisions": ("两版有差异", "Exports differ")}

STYLES = """
a{color:var(--accent);font-weight:620;text-underline-offset:.2rem}
.place{display:inline-block}
.where{display:flex;flex-wrap:wrap;gap:.1rem 1rem}
.notice .compare{display:grid;grid-template-columns:1fr 1fr;gap:.65rem;margin-top:.4rem}
.notice .compare div{min-width:0}
.notice .compare code{font-size:.93rem}
.compare div+div{border-left:1px solid var(--line);padding-left:.8rem}
.matched{color:var(--good)}
@media(max-width:45rem){.notice .compare{grid-template-columns:1fr}
.compare div+div{border:none;padding:0}}
"""


def location(item):
    label = both(*SLOT[item["slot"]])
    if not item["rows"]:
        return label
    rows = view.nums(item["rows"])
    return label + " · " + both(f"第 {rows} 行", f"Row {rows}" if len(item["rows"]) == 1 else f"Rows {rows}")


def cell(row, key):
    if row is None:
        return "—"
    if key in ("currency", "minor"):
        return view.amount(*row[-2:])
    return f"<code>{escape(row[ROW_FIELDS.index(key)])}</code>"


def issue_detail(items, expected):
    item = items[0]
    reason = item["reason"]
    locations = "".join(f'<span class="place">{location(i)}</span>' for i in items)
    positions = f'<span class="where">{locations}</span>'
    if not item["rows"]:
        return f'<div class="notice">{positions}<b>{both(*REASON[reason])}</b></div>'
    if reason == "OTHER_TURN":
        no = item["belongs_to_turn"]
        text = both(f"回执属于第 {no} 笔", f"Receipt belongs to turn {no}")
    else:
        text = both(*REASON[reason])
    values = []
    for key in item["fields"]:
        if key == "minor" and "currency" in item["fields"]:
            continue
        zh, en = FIELDS[key]
        values.append(f'<div class="compare"><div><small>{both("表中" + zh, "Exported " + en)}</small>'
                      f'<br>{cell(item["observed"], key)}</div><div><small>{both("原件" + zh, "Original " + en)}</small>'
                      f'<br>{cell(expected, key)}</div></div>')
    return f'<div class="notice"><b>{text}</b><p>{positions}</p>{"".join(values)}</div>'


def statement(n, entry, expected, paired):
    if not paired:
        name = both("收到的财务记录", "Received finance records")
    elif n == 1:
        name = both("对照一 · 采用原回执", "First pair · original receipt")
    else:
        name = both("对照二 · 只换回执号", "Second pair · substituted receipt")
    if entry["ledger_review"]:
        why = [both(*HOLDS[key]) for key in entry["ledger_holds"]]
        if entry["history_block"]:
            why.append(both("未比较两版", "History unavailable"))
        standalone = both("单独核对待查", "Finance checks need review") + " · " + " · ".join(why)
    else:
        standalone = both("单独核对通过", "Finance checks passed")
    if entry["issues"]:
        joined = '<strong class="alert">' + both("与原会话核对有疑点", "Source check needs review") + "</strong>"
    elif expected is None:
        joined = both("原操作已回滚，没有事后回执可配对", "Rolled back. No receipt to match.")
    else:
        joined = '<strong class="matched">' + both("回执与原件相符", "Receipt matches the original") + "</strong>"
    grouped = {}
    for item in entry["issues"]:
        # Group matching discrepancies for display only. Keep each export and its own row numbers in the report.
        key = item["reason"], tuple(item.get("observed", ()))
        grouped.setdefault(key, []).append(item)
    details = "".join(issue_detail(items, expected) for items in grouped.values())
    if not details and expected:
        previous, current = entry["rows"]["previous"], entry["rows"]["current"]
        details = "<p>" + both(f"上次 {previous} 行，本期 {current} 行，都指向同一张回执。",
                              f"All rows refer to one receipt. Prior export {previous} · current export {current}.") + "</p>"
    action = both("查看原行和插件结果", "Inspect rows and plugin results")
    link = f'<a href="ledger-{n}/index.html">{action}</a>'
    return f'<section><h2>{name}</h2><p>{standalone} · {joined}</p>{details}<p>{link}</p></section>'


def render(check):
    decision = check["decision"]
    turn = decision["turn"]
    receipt = check["after_close"]["receipt"]
    paired = check["control_turn"] is not None
    held = check["review"]
    q, _, currency, value = check["terms"]["requests"][0]
    threshold = check["terms"]["orders"][0][-1]
    if paired:
        other = check["control_turn"]
        title = both(f"第 {turn} 笔的对照表用了第 {other} 笔的回执",
                     f"The test exports for turn {turn} cite a receipt from turn {other}")
        guidance = both("会话结束后模拟两组财务记录。请求和金额相同，第二组的两版都换了回执号。请核对原件，不要重复退款。",
                        "Both pairs were simulated after closure. Only the receipt ID changed, in both exports of the second pair. Do not retry.")
    elif check["statements"][0]["review"]:
        title = both("财务记录仍需核对", "The finance records still need review")
        guidance = both("保留已收到的原件，向财务核实缺件和标出的行。不要重复退款。",
                        "Preserve the files. Ask finance to check missing exports and flagged rows. Do not retry.")
    elif check["original_hold"]:
        title = both("事后回执相符，当时仍应停手", "The receipt matches now. The earlier hold stands.")
        guidance = both("当时的读回不可用。把后来的回执交给复核人，不要重发。", "The readback was unavailable then. Send the later receipt to the reviewer.")
    else:
        title = both("两版记录均与原会话相符", "Both exports match the original session")
        guidance = both("此处只核对登记原件。客户到账仍需另行确认。", "This checks the supplied records only. Customer settlement requires separate evidence.")
    body = "".join(statement(i, item, receipt, paired) for i, item in enumerate(check["statements"], 1))
    after = (both("事后查到原回执", "Receipt after closure") + f'<br><code>{escape(receipt[0])}</code>' if receipt
             else both("确认回滚，没有入账回执", "Rollback confirmed. No posted receipt."))
    earlier = both(*DECISION[decision["finding_at_decision"]])
    sidebar = (f'<section><h2>{both("原会话", "Original session")}</h2>'
               f'<p>{both("退款请求", "Request")} · <b>{view.amount(currency, value)}</b><br><code>{escape(q)}</code></p>'
               f'<ol><li><b>{earlier}</b><code>{escape(decision["controller_verdict"])}</code></li>'
               f'<li><b>{after}</b></li></ol>'
               f'<p>{both("退款重试次数", "Refund retries")} · {decision["refund_retries"]}</p>'
               f'<p>{both("另行给定的练习上限", "Exercise cap supplied separately")} · {view.amount(currency, threshold)}</p></section>')
    digests = [(both("会话清单", "Session manifest"), decision["manifest_sha256"]),
               (both("本笔事件", "Turn events"), decision["events_sha256"])]
    for i, item in enumerate(check["statements"], 1):
        digests.append((f"ledger-{i}/report.json", item["report_sha256"]))
    pins = "".join(f"<dt>{label}</dt><dd><code>{pin}</code></dd>" for label, pin in digests)
    sidebar += f'<section><details><summary>{both("原件指纹", "Evidence hashes")}</summary><dl>{pins}</dl></details></section>'
    scope = both(f"退款回执归属 · 第 {turn} 笔", f"Receipt ownership · Turn {turn}")
    page = Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    page = page.replace("退款对账 / Refund review", "退款回执归属 / Refund receipt ownership")
    template = Template(page.replace("</style>", STYLES + "</style>"))
    return template.substitute(
        scope=scope, status="hold" if held else "",
        decision=both("转人工核对", "Manual review") if held else both("未见差异", "No discrepancy found"),
        title=title, guidance=guidance, body=body, sidebar=sidebar,
        boundary=both("先用独立取得的指纹复算。本页不能证明签发人身份，也不批准退款、重试或配置写入。",
                      "Recheck with trusted hashes. This result proves no issuer identity and authorizes no refund, retry or configuration change.")
    ).encode("utf-8")
