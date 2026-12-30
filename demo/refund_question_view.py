"""Render only host-generated study prompts. No free-form operator note is published here."""
from html import escape
from pathlib import Path
from string import Template

from community.openjiuwen import refund_view
from integrations.openjiuwen.inquiry.sources import digest, need

both = refund_view.both
ARMS = {
    "copy_mention": ("优先照抄编号", "Copy the first alias"),
    "initial_only": ("只看初始登记", "Initial records only"),
    "generic_fixed": ("缺件就问，固定三查", "Ask if missing, three reads"),
    "guided": ("针对性补问，按需查", "Guided, adaptive reads"),
    "guided_sdk": ("同样补问，框架调度", "Guided, SDK dispatch"),
}
HEADERS = (("处理方式", "Method"), ("有据查对", "Grounded"), ("无依据选单", "Unfounded"),
           ("补问", "Questions"), ("读取", "Reads"))
ACTIONS = {"ASK_INITIATOR": ("索取原记录", "Ask for originals"), "RECHECK_SCOPE": ("核对范围", "Recheck scope"),
           "CONFLICT": ("登记冲突", "Conflict"), "LOCATED": ("已有依据", "Located")}
DECISIONS = {"confirmed": ("当时已记账", "Booking confirmed"), "rolled_back": ("当时已回滚", "Rolled back"),
             "hold": ("当时查不到，仍须停手", "No readback then. Keep the hold.")}
STYLES = """
th:first-child{width:36%}th:last-child{width:14%}
td:not(:first-child){font-weight:650;font-variant-numeric:tabular-nums}
blockquote{border-left:4px solid var(--accent);padding:.6rem .9rem;background:var(--canvas);margin:.5rem 0 .8rem}
details{break-inside:avoid}summary{font-size:.96rem}
details p code{display:block}aside .summary{font-size:1.4rem;font-weight:700}
@media print{section.trials{break-inside:auto}summary{font-size:.85rem}}
"""


def totals_table(totals):
    head = "".join(f'<th scope="col">{both(*pair)}</th>' for pair in HEADERS)
    body = []
    for arm, label in ARMS.items():
        if arm not in totals:
            continue
        result = totals[arm]
        amounts = [result[key] for key in ("correct_anchored", "without_basis", "questions", "reads")]
        if arm in ("copy_mention", "initial_only"):
            amounts[-1] = "—"
        cells = [both(*label), *amounts]
        tds = "".join(f'<td data-zh="{zh}" data-en="{en}">{value}</td>'
                      for (zh, en), value in zip(HEADERS, cells, strict=True))
        style = ' class="highlight"' if result["without_basis"] else ""
        body.append(f'<tr{style}>{tds}</tr>')
    return f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def turn(n):
    return both(f"第 {n} 笔", f"Turn {n}") if n else both("未选单", "No selection")


def item(pos, trial, case):
    name, note, initial, reply, _, _ = case
    need(name == trial["case"], "STUDY_CASE")
    final = trial["final"]
    chosen = final["selected"]
    copied = trial["arms"]["copy_mention"]["turn"]
    target = turn(chosen["turn"] if chosen else None)
    status = both(*DECISIONS[chosen["decision"]]) if chosen else both(*ACTIONS[final["status"]])
    fields = (f'<dt>{both("一开始收到", "Initial records")}</dt><dd><code>{escape(", ".join(initial) or "—")}</code></dd>'
              f'<dt>{both("补问后收到", "Reply")}</dt><dd><code>{escape(", ".join(reply) or "—")}</code></dd>')
    if chosen:
        fields += (f'<dt>{both("原工单指纹", "Ticket digest")}</dt><dd><code>{chosen["ticket_sha256"]}</code></dd>'
                   f'<dt>{both("事后核对", "After close")}</dt><dd>' +
                   (both("有回执，保留当时判断", "Receipt found. Original decision stands.") if chosen["after_close"]
                    else both("无回执", "No receipt")) + "</dd>")
    trace = trial["trace"]
    if trace:
        labels = {"state": ("查状态", "Read state"), "receipts": ("查回执", "Read receipts"),
                  "hold": ("提议停手", "Propose hold"), "confirmed": ("提议已记账", "Propose booked"),
                  "rolled_back": ("提议已回滚", "Propose rollback")}
        actions = " → ".join(both(*labels[s["action"]]) for s in trace["steps"])
        fields += '<dt>openJiuwen</dt><dd>' + actions + "</dd>"
    if chosen and final["review"]:
        fields += '<dt>' + both("交接", "Handoff") + '</dt><dd>' + both("转人工复核", "Human review") + '</dd>'
    return (f'<details><summary>{pos:02} · {target} · {status}</summary><blockquote>{escape(note)}</blockquote>'
            f'<p>{both("优先抄编号", "Copy first")}&nbsp; {turn(copied)} · '
            f'{both("第一步", "First step")}&nbsp; {both(*ACTIONS[trial["first"]])}</p>'
            f'<dl>{fields}</dl></details>')


def render(study, matrix):
    groups = study["groups"]
    total = sum(g["cases"] for g in groups.values())
    possible = sum(g["answerable"] for g in groups.values())
    scores = {arm: {key: sum(g["totals"][arm][key] for g in groups.values()) for key in counts}
              for arm, counts in groups["first"]["totals"].items()}
    start, end = [scores[k]["correct_anchored"] for k in ("initial_only", "guided")]
    copied = scores["copy_mention"]
    body = ["<section><h2>" + both("同题对照", "Same cases") + "</h2>", totals_table(scores)]
    body.append('<p class="muted">' + both("按题计数。前两行只比较选单。读取只计算选定后调查工具的读取。",
                                        "Per case. The first two methods only select. Reads count investigation tools after selection.") + "</p>")
    wrong, unsafe = copied["wrong_target"], copied["selected_when_unanswerable"]
    body.append('<p class="notice">' + both(f"照抄编号有 {wrong} 题查错，另有 {unsafe} 题无法确定却选了单。猜中也不算有据。",
                                           f"Copying picked {wrong} wrong requests and selected {unsafe} unanswerable cases. Guesses do not count.") + "</p></section>")
    for group, questions in matrix:
        need(groups[group]["cases_sha256"] == digest(questions), "STUDY_QUESTIONS")
        label = both("第一组", "First group") if group == "first" else both("换一组原件和说法", "Different records and wording")
        body.append(f'<section class="trials"><h2>{label}</h2>')
        body.extend(item(n, row, case) for n, (row, case) in enumerate(
            zip(groups[group]["trials"], questions, strict=True), 1))
        body.append("</section>")
    aside = ("<section><h2>" + both("本组能确认多少", "Answerable cases") + "</h2>"
             f'<p class="summary">{possible} / {total}</p><p>' +
             both("每题最多一轮答复。展开前三题，比较同一句话配三位发起人。", "At most one reply. Open the first three cases and compare replies to the same note.") +
             "</p></section><section><h2>" + both("核对数据文件", "Check the data file") +
             f"</h2><p>study.json · SHA-256</p><code>{digest(study)}</code></section>")
    page = Path(refund_view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    page = page.replace("退款对账 / Refund review", "选单对照 / Request selection")
    return Template(page.replace("</style>", STYLES + "</style>")).substitute(
        scope=both("合成交班 · 选单对照", "Synthetic notes · Request selection"), status="",
        decision=both("本机规则", "Local rules") if not study["scripted_sdk"] else both("含框架离线调度", "Includes scripted SDK"),
        title=both(f"{total} 道题，有据查对从 {start} 道到 {end} 道", f"{total} cases · {start} grounded matches before, {end} after"),
        guidance=both("查对请求后，仍要看当时能否确认退款。", "A matched request can still require a hold."),
        body="".join(body), sidebar=aside,
        boundary=both("同一批材料反复设问，不代表真实发生率。没有在线模型或重试授权。",
                      "These cases reuse records and do not measure real-world rates. No live model or retry authority.")
    ).encode("utf-8")
