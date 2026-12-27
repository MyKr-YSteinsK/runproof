"""Bilingual, script-free view of original exports and independently supplied finance records."""
from pathlib import Path
from string import Template

if __package__:
    from . import refund_view as view
else:
    import refund_view as view

both, nums = view.both, view.nums
SLOTS = {"previous": ("上次", "Previous"), "current": ("本期", "Current")}
LABELS = {
    "MISSING_VISIBLE": ("当时已有，导出缺行", "Recorded by cutoff but missing from export"),
    "FIRST_RECORDED_LATER": ("到本期才有记录", "First recorded after cutoff"),
    "BEFORE_FIRST_RECORD": ("表里已有，流水当时还没有", "Export precedes the first record"),
    "NO_SOURCE_RECORD": ("流水中没有这张回执", "No matching receipt in the journal"),
    "JOURNAL_CONFLICT": ("流水同号冲突，不能选一条作准", "Conflicting journal entries, no authoritative copy"),
    "EXPORT_CONFLICT": ("导出中同号内容不同", "Conflicting copies in export"),
    "FEWER_COPIES": ("通知副本偏少", "Fewer copies in export"),
    "EXTRA_COPIES": ("通知副本偏多", "Extra copies in export"),
    "FIELDS_DIFFER": ("回执内容不符", "Receipt fields differ"),
}
FIELDS = view.FIELDS | {
    "limit": ("限额", "cap"), "absent_in_register": ("未登记", "not registered"),
    "absent_in_approval": ("审批中未列出", "not in approval"),
}
HEADERS = (("流水序号", "Sequence"), *view.HEADERS[1:])


def words(fields):
    return " · ".join(both(*FIELDS[f]) for f in fields)


def heading(audit, source):
    diff = audit["comparison"]
    if diff is None:
        return (both("还缺财务方的原始流水", "The original finance journal is missing"),
                both("向财务方索取下方指纹对应的文件。两张表本身不能说明当时是否已收到通知。",
                     "Request the file with the expected hash below. The exports alone cannot establish the cutoff."))
    issues = audit["reasons"]
    flags = {f for exp in diff["exports"].values() for row in exp["rows"] for f in row["flags"]}
    if audit["original_assessment"]["missing"]:
        return (both("缺整份导出，不能据此判定漏行", "A missing file cannot establish missing rows"),
                both("先取回原登记指向的文件，再对照流水。", "Retrieve the registered original and check again."))
    if flags - {"FIRST_RECORDED_LATER"}:
        if flags <= {"FEWER_COPIES", "EXTRA_COPIES"}:
            return (both("相同回执的通知条数不符", "Identical receipt counts differ"),
                    both("核对各版导出的去重规则。一张回执只计一次金额，单靠副本数无法判断多退或少退。",
                         "Check each export’s duplicate filter. Copy counts alone cannot establish overpayment or underpayment."))
        if flags == {"FIELDS_DIFFER"} and all(
            any(change["fields"] == ["request"] for row in item["rows"] for change in row["changes"])
            for item in diff["exports"].values()
        ):
            return (both("两版都有回执记到了别的请求上", "Both exports assign receipts to different requests"),
                    both("逐行对照流水和表内的请求号。即使合计不变，也要向财务方确认归属。",
                         "Check request IDs against the journal with finance, even if the totals agree."))
        if flags == {"MISSING_VISIBLE"}:
            return (both("导出漏了当时已有的回执", "The export omits a receipt already recorded"),
                    both("向导出方核对原行和筛选范围。通知条数与退款金额要分开查看。",
                         "Ask about the original rows and export filter. Compare notification counts separately from money."))
        return (both("导出与财务流水对不上", "Exports and finance journal disagree"),
                both("按回执号核对标出的原行，请两方核实差异。相同副本无法区分先后。",
                     "Check highlighted rows by receipt ID with both parties. Identical copies cannot be told apart."))
    for total in audit["projection"]["assessment"]["totals"]:
        if total["excess_minor"]:
            order, currency, limit = source["approval"]["orders"][total["order_row"]-1]
            return (both("流水超过审批限额 ", "Journal exceeds the approved cap by ")
                    + view.amount(currency, total["excess_minor"]),
                    f'{order} · ' + both("按回执合计 ", "Receipt total ") + view.amount(currency, total["observed_minor"])
                    + " · " + both("审批限额 ", "Approved cap ") + view.amount(currency, limit)
                    + both("。请按审批编号核对。", ". Check the approval reference."))
    if "APPROVAL_DIFFERS" in issues or "JOURNAL_REVIEW" in issues:
        return (both("还需核对审批或流水", "Check the approval or journal"),
                both("按审批编号核对请求、币种和限额。不要用登记值替代审批值。",
                     "Check requests, currency and caps by approval reference. Keep declared values separate."))
    if "FIRST_RECORDED_LATER" in flags:
        return (both("上次导出时，流水还没记下这笔", "The journal did not yet show this refund"),
                both("通知在两个截止位置之间出现。请复查原来的新增记录。不能据此推断客户何时到账。",
                     "A notification arrived between cutoffs. Review the original addition. Settlement time remains unknown."))
    if issues:
        return (both("流水未消除原调查的疑点", "The original review is still open"),
                both("打开原调查核对待查项。", "Open the original review to inspect the findings."))
    return (both("两版与各自截止时的流水相符", "Both exports match their journal cutoffs"),
            both("仅在所交的流水和审批范围内相符，客户到账仍需另查。",
                 "Agreement covers only the supplied journal and approval. Check settlement separately."))


def receipt_detail(row):
    return f'{row[1]} · {row[2]} · {view.amount(*row[-2:])}'


def export_section(slot, case, source, result):
    point = source["checkpoints"][slot]
    end = point["through"]
    title = both(*SLOTS[slot]) + f' · v{point["revision"]}'
    html = f'<section><h2>{title}</h2>'
    if result["status"] == "MISSING_EXPORT":
        return html + '<p class="notice">' + both(f"未收到 {slot}.json，无法逐行核对。",
                                                    f"{slot}.json missing. No row comparison.") + '</p></section>'
    rows = case["exports"][slot]
    cutoff = both(f"截止到流水第 {end} 条", f"Through entry {end}") if end else both(
        "截止时没有通知", "No notifications at cutoff")
    html += '<p>' + cutoff + " · " + both(f"表内 {len(rows)} 条通知",
                                           f"{len(rows)} exported notifications") + '</p>'
    highlights = set()
    for item in result["rows"]:
        if not item["flags"]:
            continue
        visible, saved = item["journal_rows"], item["export_rows"]
        highlights.update(saved)
        status = " · ".join(both(*LABELS[flag]) for flag in item["flags"])
        later = item["flags"] == ["FIRST_RECORDED_LATER"]
        style = "" if later else ' class="notice"'
        html += f'<div{style}><h3>{item["receipt"]} · {status}</h3>'
        if visible:
            html += both(f"当时的流水序号 {nums(visible)}", f"Journal entries at cutoff {nums(visible)}")
            if "JOURNAL_CONFLICT" not in item["flags"]:
                html += '<br>' + receipt_detail(source["entries"][visible[0]-1][1:])
        elif item["first_record"]:
            number = item["first_record"]
            html += both(f"后来首次见于流水第 {number} 条", f"First seen later at journal entry {number}")
            html += '<br>' + receipt_detail(source["entries"][number-1][1:])
        if saved and not item["changes"]:
            html += '<br>' + both(f"导出原行 {nums(saved)}", f"Export rows {nums(saved)}")
        for entry in item["changes"]:
            pos = entry["row"]
            html += '<br>' + both(f"导出第 {pos} 行不符 · ", f"Row {pos} differs · ") + words(entry["fields"])
            html += '<br>' + receipt_detail(rows[pos-1])
        html += '</div>'
    if not result["review"]:
        html += '<p>' + both("截至当时，行和副本数均相符。", "Rows and copy counts match this cutoff.") + '</p>'
    return html + view.row_table(rows, view.HEADERS, highlights) + '</section>'


def terms(case, source, comparison):
    approval = source["approval"]
    html = f'<section><h2>{both("审批与登记", "Approval and register")} · {approval["reference"]}</h2>'
    if not comparison["approval_differences"]:
        return html + '<p>' + both("订单限额与请求相符。", "Order caps and requests agree.") + '</p></section>'
    for entry in comparison["approval_differences"]:
        table, i, j = entry["table"], entry["registered_row"], entry["approval_row"]
        html += f'<p class="notice"><b>{entry["id"]}</b> · {words(entry["fields"])}</p>'
        for title, owner, pos in ((("审批", "Approval"), approval, j), (("登记", "Register"), case["register"], i)):
            if pos:
                row = owner[table][pos-1]
                html += '<p>' + both(*title) + both(f"第 {pos} 行", f" row {pos}") + ' · '
                if table == "requests":
                    html += row[1] + ' · '
                html += view.amount(*row[-2:]) + '</p>'
    return html + '</section>'


def render(case, source, audit):
    reg, original = case["register"], audit["original_assessment"]
    title, guidance = heading(audit, source)
    prior = both("仍需核对", "Review required") if original["review"] else both("登记范围内相符", "Agrees in scope")
    body = ""
    sidebar = f'<section><h2>{both("原调查", "Original review")}</h2><p>{prior}</p>'
    if original["history"]:
        for label, key in ((("本期新增行", "Added current rows"), "added"),
                           (("本期未见的上次原行", "Previous rows absent now"), "removed")):
            for positions in original["history"][key]:
                sidebar += f'<p>{both(*label)} · {nums(positions)}</p>'
        for item in original["history"]["changed"]:
            sidebar += '<p>' + both("两版不同", "Changed") + ' · ' + words(item["fields"]) + '</p>'
    if original["history_block"]:
        sidebar += '<p>' + both("原调查未比较两版", "Original revisions not compared") + '</p>'
    sidebar += view.order_totals(reg, original)
    sidebar += f'<p><a href="registered/index.html">{both("查看原调查和原始行号", "Open the original review")}</a></p></section>'
    if source:
        diff = audit["comparison"]
        approval_card = terms(case, source, diff)
        if diff["approval_differences"]:
            body += approval_card
        for name in SLOTS:
            body += export_section(name, case, source, diff["exports"][name])
        if not diff["approval_differences"]:
            body += approval_card
        rows = [row[1:] for row in source["entries"]]
        highlighted = {n for item in diff["exports"].values() for r in item["rows"] if r["flags"] for n in r["journal_rows"]}
        body += f'<section><h2>{both("财务流水原行", "Original journal entries")}</h2>'
        body += '<p>' + both("两版各自从第 1 条读到截止处。相同回执的完全相同副本只计一次金额。",
                            "Each view starts at entry 1. Identical receipt copies contribute only once to the total.") + '</p>'
        body += view.row_table(rows, HEADERS, highlighted) + '</section>'
        report = audit["projection"]
        control = report["assessment"]
        sidebar += f'<section><h2>{both("流水按审批核算", "Journal under approved caps")}</h2>'
        sidebar += view.order_totals(source["approval"], control)
        sidebar += '<p>' + both("这里的原行指流水序号。", "Rows here refer to journal entries.") + '</p>'
        for exc in control["match_exceptions"]:
            request_row = exc["request_row"]
            key = source["approval"]["requests"][request_row-1][0] if request_row else "—"
            labels = " · ".join(both(*view.FLAGS[f]) for f in exc["flags"])
            sidebar += f'<p class="alert">{key} · {labels}</p>'
            sidebar += '<small>' + both("流水序号", "Journal entries") + " " + nums(exc["receipt_rows"]) + '</small>'
        if control["history_block"]:
            sidebar += '<p class="alert">' + both("两版流水未逐项比较", "Journal revisions not compared")
            sidebar += f' · {control["history_block"]}</p>'
        sidebar += '<details><summary>' + both("流水视图的工具顺序", "Tools on journal views") + '</summary><ol>'
        for step in report["trace"]:
            sidebar += f'<li><code>{step["tool"]}</code></li>'
        sidebar += '</ol></details></section>'
    else:
        body = '<section><h2>' + both("请补交原流水", "Request the original journal") + '</h2>'
        body += f'<p class="notice">SHA-256<code>{audit["journal_sha256"]}</code></p></section>'
    sidebar += '<section><details><summary>' + both("独立核对指纹", "Compare independent hashes") + '</summary><dl>'
    sidebar += f'<dt>registered/report.json</dt><dd><code>{audit["report_sha256"]}</code></dd>'
    sidebar += f'<dt>journal.json</dt><dd><code>{audit["journal_sha256"]}</code></dd></dl></details></section>'
    page = Template(Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8"))
    return page.substitute(
        scope=both("退款导出与流水", "Refund cutoffs") + f' · {reg["ledger"]} / {reg["window"]}',
        status="hold" if audit["review"] else "",
        decision=both("转人工核对", "Manual review") if audit["review"] else both("未见差异", "No discrepancies"),
        title=title, guidance=guidance, body=body, sidebar=sidebar,
        boundary=both("须独立确认来源和流水完整性。截止位置仅说明何时有记录。此页不能确认到账、批准重试或退款。",
                      "Confirm origin and journal completeness separately. A cutoff concerns records only. No proof of settlement, retry or refund authority.")
    ).encode("utf-8")
