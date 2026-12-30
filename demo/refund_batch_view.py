"""Render a self-contained, bilingual inbox. The filter never changes coverage or printed rows."""
from html import escape
from pathlib import Path
from string import Template

from community.openjiuwen import refund_view as view
from demo.refund_origin_view import DECISION, HOLDS, SLOT

both = view.both
STATES = {
    "REVIEW_REQUIRED": ("review", "需复查", "Review"),
    "NOT_RECEIVED": ("missing", "未收到", "Not received"),
    "CHECKED": ("clear", "未见差异", "Clear"),
}
SYMBOLS = {"review": "!", "missing": "…", "clear": "✓"}

STYLES = """
a{color:var(--accent);font-weight:650;text-underline-offset:.22em}
.filters{display:none}
@supports selector(article:has(:checked)){
 .filters{display:flex;gap:.4rem;padding:.8rem 1.1rem;flex-wrap:wrap;align-items:center}
 .filters input{position:absolute;width:1px;height:1px;clip-path:inset(50%);margin:0}
 .filters label{cursor:pointer;padding:.45rem .72rem;font-weight:600;font-size:.92rem;border-radius:.45rem}
 .filters label:has(:checked){color:var(--paper);background:var(--ink)}
 .filters label:has(:focus-visible){outline:3px solid var(--accent);outline-offset:2px}
 article:has(#review:checked) .entry:not(.review),
 article:has(#missing:checked) .entry:not(.missing),
 article:has(#clear:checked) .entry:not(.clear){display:none}
}
.entry{display:grid;grid-template-columns:2.5rem minmax(0,1fr);gap:.75rem;padding:1.2rem}
.counter{border-radius:50%;width:2.3rem;height:2.3rem;display:grid;place-items:center;background:var(--tint);color:var(--accent);font-weight:700}
.note h2{font-variant-numeric:tabular-nums}
.note{display:flex;align-items:center;justify-content:space-between;gap:.25rem .75rem;flex-wrap:wrap}
.note strong{color:var(--good);font-size:.92rem}
.review .counter{background:var(--tint);color:var(--warn)}
.review .note strong,.reason{color:var(--warn)}
.missing .note strong,.missing .counter{color:var(--muted)}
.missing .counter{background:var(--canvas)}
.entry code{display:inline-block;margin:.2rem 0;color:var(--muted);font-size:.9rem}
.entry p{margin:.25rem 0}
.entry a{display:inline-block;margin-top:.45rem}
.track{display:flex;overflow:hidden;border-radius:.4rem;background:var(--canvas);height:.62rem;margin:.9rem 0}
.track span+span{border-left:2px solid var(--paper)}
.fill-review{background:var(--warn)}.fill-missing{background:var(--muted)}.fill-clear{background:var(--good)}
.stat{display:flex;justify-content:space-between;align-items:baseline;margin-top:.35rem}
.stat b{font-size:1.18rem}
@media(max-width:36rem){.filters{gap:.2rem;padding:.65rem}.filters label{padding:.43rem .6rem}.entry{gap:.5rem;padding:.9rem;grid-template-columns:2rem minmax(0,1fr)}.counter{width:1.85rem;height:1.85rem}}
@media print{.filters{display:none}article .entry{display:grid!important}a{color:inherit}}
"""


def reason(row):
    if row["status"] == "NOT_RECEIVED":
        if row["finding_at_decision"] == "ROLLED_BACK_NO_EFFECT":
            return "<p>" + both("请向财务核实没有入账记录。本笔未调用对账工具。",
                                "Ask finance to confirm there is no posting. No finance tools ran for this turn.") + "</p>"
        return "<p>" + both("请按请求代号向交班人索取材料。本笔未调用对账工具。",
                            "Ask for the records using the request ID. No finance tools ran for this turn.") + "</p>"
    notes = []
    for key in row["missing_exports"]:
        zh, en = SLOT[key]
        notes.append(both(f"请补交{zh}。", f"Supply the missing {en.lower()}."))
    rollback = row["finding_at_decision"] == "ROLLED_BACK_NO_EFFECT"
    if rollback:
        # Any row after rollback is an origin issue, even if the plugin matched the request.
        if row["origin_issues"] > len(row["missing_exports"]):
            notes.append(both("回滚后仍列出回执。请向财务核对原行。", "A receipt is listed despite rollback. Check the rows with finance."))
        elif not row["missing_exports"]:
            notes.append(both("两版都没有入账行，与回滚记录一致。请向财务确认未入账。",
                              "Both exports are empty, consistent with rollback. Ask finance to confirm no posting."))
    elif row["other_turns"]:
        turns = view.nums(row["other_turns"])
        notes.append(both(f"表中引用了第 {turns} 笔的回执。", f"Receipt from another turn ({turns})."))
    elif row["origin_issues"] > len(row["missing_exports"]):
        notes.append(both("请核对回执和原请求的差异。", "Check the receipt against the original request."))
    for hold in row["ledger_holds"]:
        if hold != "request" and not (rollback and hold == "match"):
            notes.append(both(*HOLDS[hold]))
    if row["history_block"] and not row["missing_exports"]:
        notes.append(both("两版暂时无法逐行比较。", "The exports cannot be compared row by row yet."))
    if not notes and row["finding_at_decision"] == "UNRESOLVED":
        notes.append(both("事后找到回执，仍需保留当时的停手决定。",
                          "A later receipt does not clear the original hold."))
    return "".join(f'<p class="reason">{note}</p>' for note in notes)


def entry(row):
    turn = row["turn"]
    kind, zh, en = STATES[row["status"]]
    label = both(f"第 {turn} 笔", f"Turn {turn}") + " · " + view.amount(row["currency"], row["minor"])
    link = ""
    if kind != "missing":
        link = (f'<a href="turn-{turn:02}/index.html">' +
                both(f"查看第 {turn} 笔的回执归属", f"Trace the receipt for turn {turn}") + " →</a>")
    return (f'<section class="entry {kind}"><span class="counter" aria-hidden="true">{SYMBOLS[kind]}</span>'
            f'<div><div class="note"><h2>{label}</h2><strong>{both(zh, en)}</strong></div>'
            f'<code>{escape(row["request"])}</code><p>{both(*DECISION[row["finding_at_decision"]])}</p>'
            f'{reason(row)}{link}</div></section>')


def render(doc):
    counts = doc["counts"]
    n, received = counts["total"], counts["received"]
    options = [("total", "全部", "All"), *STATES.values()]
    filters, stats, bar = [], [], []
    for key, zh, en in options:
        value = counts[key]
        if key != "total":
            stats.append(f'<div class="stat">{both(zh, en)}<b>{value}</b></div>')
        if value:
            label = both(f"{zh} {value}", f"{en} {value}")
            active = " checked" if key == "total" else ""
            filters.append(f'<label><input type="radio" name="show" id="{key}"{active}>{label}</label>')
            if key != "total":
                bar.append(f'<span class="fill-{key}" style="flex:{value}"></span>')
    selector = '<section class="filters" role="group" aria-label="筛选 / Filter">' + "".join(filters) + "</section>"
    sidebar = ('<section><h2>' + both("全批进度", "Whole session") + '</h2>'
               '<div class="track" aria-hidden="true">' + "".join(bar) + '</div>' + "".join(stats) +
               '<p class="muted">' + both("收到部分原件算已收，缺件会列入复查。", "Partial records count as received and require review.") +
               '</p></section><section><h2>' + both("复核依据", "Evidence") +
               '</h2><p>' + both(f'逐笔检查上限为 {doc["exercise_cap_minor"]} 分。按原会话顺序列出。',
                                 f'Exercise cap per check: {doc["exercise_cap_minor"]} fen. Listed in session order.') +
               '</p><p>' + both(f'财务工具调用 {doc["calls"]} 次', f'Finance tool calls: {doc["calls"]}') +
               '</p><details><summary>' + both("核对指纹", "Check hashes") +
               '</summary><dl><dt>' + both("会话清单", "Session manifest") +
               f'</dt><dd><code>{doc["manifest_sha256"]}</code></dd><dt>' + both("原工单清单", "Original ticket roster") +
               f'</dt><dd><code>{doc["roster_sha256"]}</code></dd></dl></details></section>')
    page = Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    page = page.replace("退款对账 / Refund review", "退款交接 / Refund handoff")
    template = Template(page.replace("</style>", STYLES + "</style>"))
    guidance = (both("先核对有疑点的回执，再按原请求补齐材料。不要重复退款。",
                     "Check disputed receipts, then request missing records by request ID. Do not retry a refund.")
                if doc["review"] else both("本批材料核对完成。客户到账仍需另行确认。",
                                           "These records check out. Confirm customer settlement separately."))
    return template.substitute(
        scope=both("退款交接 · 按原会话核对", "Refund handoff · Original session"),
        status="hold" if doc["review"] else "",
        decision=both("仍有待办", "Open items") if doc["review"] else both("未见差异", "No discrepancies"),
        title=both(f"{n} 笔退款，已收 {received} 笔的材料", f"Records received for {received} of {n} refunds"),
        guidance=guidance,
        body=selector + "".join(entry(r) for r in doc["items"]), sidebar=sidebar,
        boundary=both("请用独立取得的指纹复算。这里只核对已登记的材料，不证明签发人身份，不批准任何写入。",
                      "Verify against independently kept hashes. This review establishes no issuer identity and authorizes no writes.")
    ).encode("utf-8")
