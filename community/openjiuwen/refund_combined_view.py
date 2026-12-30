"""Offline comparison of two independent inventories and the rows visible together."""
from html import escape
from pathlib import Path
from string import Template

if __package__:
    from . import refund_progress_view as progress
else:
    import refund_progress_view as progress

view, both, listed = progress.view, progress.both, progress.listed
RELATIONS = {
    "IDENTICAL": ("两边交接记录相同", "Identical handoffs"),
    "PARTNER_CONTINUES": ("乙方开头的记录与甲方全部记录一致", "B starts with A’s full history"),
    "HOME_CONTINUES": ("甲方开头的记录与乙方全部记录一致", "A starts with B’s full history"),
    "SAME_FILES": ("原件相同，收件经过不同", "Same files, different histories"),
    "PARTNER_CONTAINS": ("乙方持有甲方全部原件，收件经过不同", "B has all of A’s files in a different history"),
    "HOME_CONTAINS": ("甲方持有乙方全部原件，收件经过不同", "A has all of B’s files in a different history"),
    "COMPLEMENTARY": ("双方各自持有对方缺少的原件", "Each side has files the other needs"),
}
COLUMNS = (("回执", "Receipt"), ("导出原行", "Export row"), ("流水原行", "Journal rows"), ("不同字段", "Differences"))
STYLE = """
a{color:var(--accent);text-underline-offset:.2em}
.sources{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:.8rem;margin:.8rem 0}
.sources>div{background:var(--tint);padding:.9rem 1rem;border-radius:.6rem;border-top:3px solid var(--accent)}
.sources>div+div{background:var(--lilac);border-top-color:var(--purple)}
.sources p{margin-top:.4rem}
.sources a{font-weight:700}
.sources small{display:block}
td code{font-weight:700;padding:.1rem .33rem;background:var(--tint);border-radius:.3rem;margin-inline-start:.35rem}
td:nth-child(3) code{background:var(--lilac)}
tr td:last-child{color:var(--warn);font-size:.93rem}
tr td:first-child{font-weight:700}
tr.new td:first-child{border-left:3px solid var(--warn)}
section>a{display:inline-block;margin-top:.75rem}
@media (max-width:36rem){tr td:last-child{grid-column:1/-1}td code{margin:0;display:block;width:fit-content}}
"""


def headline(report):
    state, rows = report["after"], report["row_changes"]
    fresh = [row for row in rows if row["new"]]
    if fresh:
        count = len(fresh)
        if all(row["fields"] == ["request"] for row in fresh):
            sample = fresh[0]
            receipt, request, _, currency, amount = sample["export"]
            journal = sample["journal"][1]
            title = both(f"合并核对后发现 {count} 行请求号不符",
                         f"Combining the files reveals {count} " + ("request mismatch" if count == 1 else "request mismatches"))
            guidance = (both(f"同一张回执 {receipt}，金额 ", f"Receipt {receipt} for ") + view.amount(currency, amount)
                        + both(f"。导出表记在 {request} 名下，流水对应的却是 {journal}。请按回执号核对原申请。",
                               f" is linked to {request} in the export and {journal} in the journal. Check the original request."))
            return title, guidance
        title = both(f"合并核对后发现 {count} 行与流水不符",
                     f"Newly visible export rows that differ from the journal · {count}")
        return title, both("请导出方和财务方按回执号核对原行。重复通知可能对应同一笔退款。",
                           "Ask both custodians to check the original rows by receipt ID. Several rows can refer to one refund.")
    if state["missing"]:
        return (both("双方的原件还没收齐", "Originals are still missing"),
                both("继续向保管方索取下列原件，已有疑点仍须核对。", "Request the originals below and keep existing findings open."))
    if state["review"]:
        return (both("材料齐了，仍有账目要查", "All files received, review still needed"),
                both("逐项对照原始记录和审批，保留双方原件。", "Compare the records and approval. Retain both handoffs."))
    return (both("材料齐了，核对范围内未见差异", "All files received and consistent in scope"),
            both("已按同一登记核对原件。客户是否到账仍须另查。", "The registered records agree. Check customer settlement separately."))


def inventory(report, role, title):
    side = report[role]
    missing = [k for k in progress.SLOTS if k not in side["present"]]
    text = f'<div><a href="{role}/index.html">' + both(*title) + '</a><p>' + listed(side["present"]) + '</p>'
    text += '<small>' + (both("当时缺", "Missing then") + " · " + listed(missing) if missing
                         else both("当时已收齐", "All files held")) + '</small>'
    if side["issues"]:
        text += '<small class="alert">' + progress.concerns(side["issues"]) + '</small>'
    elif missing:
        text += '<small>' + both("单看未见差异，仍待补件", "No differences seen yet. Waiting for files.") + '</small>'
    else:
        text += '<small>' + both("当时未见差异", "No differences seen then") + '</small>'
    return text + '</div>'


def values(row, fields):
    parts = []
    if "request" in fields:
        parts.append(escape(row[1]))
    if "order" in fields:
        parts.append(escape(row[2]))
    if "currency" in fields or "minor" in fields:
        parts.append(view.amount(row[3], row[4]))
    return '<code>' + ' · '.join(parts) + '</code>'


def row_table(rows):
    count = len({row["receipt"] for row in rows})
    caption = both(f"{len(rows)} 行差异涉及 {count} 个回执号", f"Export rows · {len(rows)} / Receipt IDs · {count}")
    html = '<section><h2>' + caption + '</h2><table><thead><tr>'
    html += ''.join('<th scope="col">' + both(*col) + '</th>' for col in COLUMNS) + '</tr></thead><tbody>'
    for row in rows:
        fields = row["fields"]
        export = both(*progress.SLOTS[row["slot"]]) + f' · {row["export_row"]}'
        journal = view.nums(row["journal_rows"])
        why = ' · '.join(both(*view.FIELDS[field]) for field in fields)
        why += ' · ' + (both("新发现", "New") if row["new"] else both("原有", "Known"))
        cells = (escape(row["receipt"]), export + values(row["export"], fields),
                 journal + values(row["journal"], fields), why)
        html += '<tr class="new">' if row["new"] else '<tr>'
        html += ''.join(f'<td data-zh="{zh}" data-en="{en}">{cell}</td>'
                        for (zh, en), cell in zip(COLUMNS, cells, strict=True)) + '</tr>'
    return html + '</tbody></table></section>'


def render(report):
    title, guidance = headline(report)
    state = report["after"]
    body = '<section><h2>' + both("双方分别收到了什么", "What each side received") + '</h2><div class="sources">'
    body += inventory(report, "home", ("甲方原记录", "A · Original handoff"))
    body += inventory(report, "partner", ("乙方原记录", "B · Original handoff")) + '</div>'
    body += '<p>' + both(*RELATIONS[report["relation"]]) + '</p>'
    if report["added"]:
        body += '<p><b>' + both("甲方本次补入", "Added to A") + '</b> · ' + listed(report["added"]) + '</p>'
    else:
        body += '<p>' + both("没有新原件，甲方进度不变。", "No new files. A’s progress is unchanged.") + '</p>'
    if report["shared"]:
        body += '<p>' + both("两边都有，只计一份", "Already held by both, counted once") + ' · ' + listed(report["shared"]) + '</p>'
    if state["missing"]:
        body += '<p class="notice">' + both("仍缺", "Still missing") + ' · ' + listed(state["missing"]) + '</p>'
    body += '</section>'
    if report["row_changes"]:
        body += row_table(report["row_changes"])
    body += '<section><h2>' + both("核对结果", "Review findings") + '</h2>'
    for new, label in ((True, ("核对后新发现", "New together")), (False, ("保留的疑点", "Still open"))):
        issues = [key for key in state["issues"] if (key in report["new_issues"]) is new]
        if issues:
            body += '<p class="notice"><b>' + both(*label) + '</b> · ' + progress.concerns(issues) + '</p>'
    for amount in state["over_cap"]:
        body += '<p>' + escape(amount["order"]) + ' · ' + both("超出审批 ", "Above approval ")
        body += '<b class="alert">' + view.amount(amount["currency"], amount["excess_minor"]) + '</b></p>'
    body += '<a href="progress/index.html">' + both("查看接收进度和原件要求", "Open progress and file requests") + '</a></section>'
    n = report["home"]["deliveries"] + int(bool(report["added"]))
    sidebar = '<section><h2>' + both("查回原始证据", "Trace the evidence") + '</h2>'
    sidebar += f'<a href="progress/step-{n:02}/index.html">' + both("查看两版导出和流水原行", "Inspect exports and journal rows") + '</a>'
    sidebar += '<p>' + both("按甲方现有记录接收乙方原件。这里的顺序只说明怎么核对，无法推断双方谁先收到。",
                            "A receives files from B. The comparison order cannot tell who received the originals first.") + '</p></section>'
    sidebar += '<section><h2>' + both("本次新增检查", "Additional checks") + '</h2>'
    for key, calls in report["checks"].items():
        sidebar += '<p>' + both(*progress.PHASES[key]) + '<br><code>' + ' → '.join(calls) + '</code></p>'
    if not report["checks"]:
        sidebar += '<p>' + both("仅复核双方历史，无需新的工具查询。", "Both histories replayed. No new tool queries.") + '</p>'
    sidebar += '<details><summary>' + both("核对指纹", "Compare hashes") + '</summary><dl>'
    for label, value in [(("首次调查", "Initial audit"), report["start_sha256"]),
                         (("甲方原记录", "A’s progress"), report["home"]["progress_sha256"]),
                         (("乙方原记录", "B’s progress"), report["partner"]["progress_sha256"]),
                         (("接收后", "After receipt"), report["progress_sha256"])]:
        sidebar += '<dt>' + both(*label) + f'</dt><dd><code>{value}</code></dd>'
    sidebar += '</dl></details></section>'
    template = Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    return Template(template.replace("</style>", STYLE + "</style>")).substitute(
        scope=both("退款核对 · 两份交接", "Refund review · Two handoffs"), status="hold" if state["review"] else "",
        decision=both("待核对", "Review") if state["review"] else both("已核对", "Checked"),
        title=title, guidance=guidance, body=body, sidebar=sidebar,
        boundary=both("请另行确认来源与完整性。核对结果不能授权重退或写入。", "Verify source and completeness separately. No retry or write authority.")
    ).encode("utf-8")
