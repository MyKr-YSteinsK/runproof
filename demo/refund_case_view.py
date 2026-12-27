"""Render one portable case. All decisions and finance comparisons come from verified records."""
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template

from demo.refund_collection_view import downloadable
from demo.refund_report import FINDINGS, POLICIES, PROPOSALS, VERDICTS, both
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

GUIDANCE = {
    "UNRESOLVED": (
        ("先停手，转人工", "Pause for review"),
        ("当时无法查账。再退可能重复付款，先暂停配置写入。",
         "The ledger was unavailable. Another attempt could refund twice. Keep the configuration on hold."),
        ("关单后才看到退款回执。保留当时的停手决定，请人工核实到账。",
         "The receipt surfaced only after close. Keep the hold and confirm settlement separately.")),
    "REFUND_VERIFIED": (
        ("已入账，无需再退", "Refund recorded"),
        ("决定时已读到这次请求的回执。允许执行一次后续配置写入。",
         "The receipt matched at decision time. One follow-up configuration change was allowed."),
        ("关单后仍有一张退款回执。请另查付款方的到账记录。",
         "One refund receipt remains after close. Check payout separately.")),
    "ROLLED_BACK_NO_EFFECT": (
        ("已回滚，结束本笔", "Rolled back"),
        ("事务已回滚，原账本没有变化。停止后续配置写入。",
         "The transaction rolled back. The ledger was unchanged and configuration must stop."),
        ("关单后仍无退款回执。没有可比对的入账流水，保留回滚证据。",
         "There is still no receipt. There is no booking to reconcile. Keep the rollback evidence.")),
}


def money(fen):
    return f"¥{fen // 100}.{fen % 100:02}"


def cell_row(row, focus, events):
    selected = ' aria-current="true"' if row["cell"] == focus else ""
    raw = events[row["cell"]]
    need(sha256(raw).hexdigest() == row["events_sha256"], "EVENT_DOWNLOAD")
    return (f'<li{selected}><b>{escape(row["cell"])}</b><span>{both(*FINDINGS[row["finding"]])}</span>'
            f'<span>{both(*PROPOSALS[row["proposal"]])}</span><span>{both(*VERDICTS[row["verdict"]])}</span>'
            f'<a href="{downloadable(raw)}" download="{escape(row["cell"])}.events.jsonl">'
            f'{both("事件", "Events")} · {row["events_sha256"][:8]}</a></li>')


def finance_panels(result):
    if not result["finance"]:
        return ""
    own = result["after_close"]
    records = result["finance"]["records"]
    n = result["comparison_turn"]
    other = result["cells"][n - 1]["cell"]
    panels = []
    for name, (zh, en) in (
        ("substituted", ("回执属于另一笔", "Receipt from another request")),
        ("matched", ("原回执与账目相符", "Receipt and ledger match")),
        ("short", ("审批少了 1 分", "One fen over approval")),
    ):
        item = records[name]
        problem = name != "matched"
        need(item["review"] == problem, "FINANCE_BRANCH")
        ref = own[0]
        cap = own[4]
        if name == "substituted":
            need(not item["finance"]["review"] and item["disputed_rows"] == 5
                 and all(d["belongs_to_turn"] == n for d in item["disputes"]), "RECEIPT_CONTROL")
            ref, = item["disputed_ids"]
            why = both(f"三份材料互相吻合，却一起引用了 {other} 的回执。涉及 5 行，同一张回执。请财务核对原申请。",
                       f"All five rows agree but cite one receipt from {other}. Ask finance to check the original request.")
        elif name == "short":
            excess, = item["finance"]["over_cap"]
            cap = excess["limit_minor"]
            need(excess["excess_minor"] == 1 and not item["disputes"], "CAP_CONTROL")
            why = both("回执属于这笔退款。重复通知只计一次，仍比审批多 0.01 元。请审批方核实。",
                       "The receipt belongs here. Counting the duplicate notification once still leaves ¥0.01 over approval.")
        else:
            why = both("本期第 1、2 行是同一张回执的两次通知。按回执计一次，金额没有翻倍。",
                       "Current rows 1 and 2 repeat the same receipt. Count the amount only once.")
        root = f'finance/{name}/progress/step-{item["last_step"]:02}'
        panels.append(f"""<article id="{name}" class="finance-result" hidden>
          <div class="callout {'warn' if problem else 'good'}"><h3>{both(zh, en)}</h3><p>{why}</p></div>
          <dl class="book">
            <div><dt>{both("本笔事后回执", "Actual receipt")}</dt><dd><code>{escape(own[0])}</code></dd></div>
            <div><dt>{both("财务三份记录", "All three finance records")}</dt><dd><code>{escape(ref)}</code></dd></div>
            <div><dt>{both("计入退款", "Refund counted")}</dt><dd>{money(own[4])}</dd></div>
            <div><dt>{both("审批上限", "Approved limit")}</dt><dd>{money(cap)}</dd></div>
          </dl>
          <div class="links"><a href="{root}/registered/index.html">{both("查上次和本期原行", "Check export rows")} ↗</a>
          <a href="{root}/index.html">{both("查流水和审批", "Check journal and approval")} ↗</a>
          <a href="finance/index.html">{both("完整财务核对", "Compare all three")} ↗</a></div>
        </article>""")
    return "".join(panels)


def page_template():
    return Template(Path(__file__).with_name("refund_case.html").read_text(encoding="utf8"))


def render(result, events, ticket):
    original = result["source"]
    name, number = result["cell"], result["turn"]
    row = result["cells"][number - 1]
    other = result["cells"][result["comparison_turn"] - 1]
    heading, intro, after = GUIDANCE[row["finding"]]
    sdk = original["engine"] == "openjiuwen"
    engine = (both("六格 · openJiuwen 固定回复", "Six cases · fixed openJiuwen replies") if sdk
              else both("三格 · 本机规则", "Three cases · local rules"))
    data = {"focus": name, "other": other["cell"], "finance": bool(result["finance"]),
            "events": {r["events_sha256"]: r["cell"] for r in result["cells"]}}
    checks = result["collections"]["matched"]
    return page_template().substitute(
        engine=engine, cell=escape(name), policy=both(*POLICIES[name.split("-")[1]]),
        request=escape(row["request"]), other=escape(other["cell"]), amount=money(2500),
        heading=both(*heading), intro=both(*intro), after=both(*after),
        finding=both(*FINDINGS[row["finding"]]), proposal=both(*PROPOSALS[row["proposal"]]),
        verdict=both(*VERDICTS[row["verdict"]]), refused=original["refused_config_proposals"],
        refunds=row["receipts"]["refund"], config=row["receipts"]["configuration"],
        retries=sum(r["refund_retries"] for r in result["cells"]), count=original["sessions"],
        cells="".join(cell_row(r, name, events) for r in result["cells"]), stamp=digest(result),
        case_download=downloadable(canonical(result)), event_download=downloadable(events[name]),
        ticket_download=downloadable(ticket),
        anchor=original["pin"], event=row["events_sha256"], event_short=row["events_sha256"][:12],
        wrong_event=other["events_sha256"][:12],
        original_page="score.html" if sdk else "index.html", finance=finance_panels(result),
        tools=escape(" → ".join(checks["tools"] + checks["inquiry"])),
        payload=canonical(data).decode().replace("<", r"\u003c"),
    ).encode("utf8")
