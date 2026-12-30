"""Bilingual, network-free view of a source check and its unchanged finance handoffs."""
from html import escape
from pathlib import Path
from string import Template

from community.openjiuwen import refund_progress_view as progress, refund_view as view
from demo.refund_origin_view import DECISION, REASON, cell

both = view.both
NAMES = {"matched": ("原回执", "Original receipt"),
         "substituted": ("三份材料一起换回执", "All three cite another receipt"),
         "short": ("只减审批上限", "Only the approval changes"),
         "received": ("收到的整份交接", "Received handoff")}
STYLE = """
a{color:var(--accent);font-weight:620;text-underline-offset:.22em}
nav,.casehead{display:flex;flex-wrap:wrap;gap:.45rem 1.25rem;align-items:baseline}
.casehead{justify-content:space-between}
nav{margin-top:.65rem;font-size:.92rem}
.casehead .status{font-size:.9rem}
section p{margin-top:.5rem}
section b{color:var(--ink)}
.casehead small{margin-right:.5rem;letter-spacing:.04em}
.steps{border-left:2px solid var(--line);margin:.75rem 0 .25rem .35rem;padding-left:1rem}
.steps h3{margin:.95rem 0 .18rem}
.steps h3::before{display:inline-block;content:"";width:.65rem;height:.65rem;border-radius:50%;background:var(--accent);
margin:0 .7rem .1rem -1.4rem;box-shadow:0 0 0 4px var(--paper)}
.steps p{margin-top:0}
.stamp{background:var(--canvas);padding:.6rem .8rem;border-radius:.45rem;margin-top:.65rem}
.notice{margin-top:.6rem;padding:.55rem .85rem}
.notice p{margin-top:.2rem}
.detail{font-size:.9rem;color:var(--muted)}
.compare{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:.25rem 1.2rem;margin-top:.4rem}
.compare code{font-size:.94rem;font-weight:650;margin:0}
.compare div{min-width:0}
.compare small{display:block}
.stamp code{display:block}
.stamp code+small{display:block;margin-top:.4rem}
aside dd+dt{margin-top:.65rem}
@media(max-width:36rem){.casehead{display:block}.casehead .status{margin-top:.4rem}nav a{padding:.25rem 0}}
"""


def heading(check):
    if check["control_turn"] is not None:
        n = check["control_turn"]
        turn = check["decision"]["turn"]
        return (both(f"查的是第 {turn} 笔，三份材料却都用了第 {n} 笔的回执",
                     f"Checking turn {turn}. Three records cite the receipt from turn {n}."),
                both("收班后模拟三组记录。以原回执为准，第二组只换回执号，第三组只把审批上限减一分。",
                     "Three simulations after closure. Only the receipt ID changes in the second. Only the approval falls by one fen in the third."))
    item = check["records"]["received"]
    if item["disputes"]:
        return (both("财务记录与原会话对不上", "Finance records disagree with the session"),
                both("先核对标出的原行，再请保管人检查回执归属与缺件。不要重退。",
                     "Inspect the flagged rows and request the original evidence. Do not retry."))
    if item["finance"]["review"]:
        return (both("还要核对财务交接", "The finance handoff still needs review"),
                both("保留已有原件。根据缺件要求和财务疑点逐项追查。",
                     "Keep all originals and follow up on missing records and open findings."))
    if check["original_hold"]:
        return (both("事后回执相符，当时仍应停手", "The receipt matches now. The earlier hold stands."),
                both("当时未能读回。把后来的记录交给复核人。", "Readback was unavailable. Send the later records to the reviewer."))
    return (both("本次记录与原会话相符", "The supplied records match the session"),
            both("核对范围仅限原请求与所交材料。", "Only the original request and submitted records were checked."))


def conflicts(items, expected):
    first = items[0]
    if first["reason"] == "OTHER_TURN":
        n = first["belongs_to_turn"]
        reason = both(f"回执属于第 {n} 笔", f"This receipt belongs to turn {n}")
    else:
        reason = both(*REASON[first["reason"]])
    locations = []
    for item in items:
        label = both(*progress.SLOTS[item["slot"]])
        if item["rows"]:
            ns = view.nums(item["rows"])
            label += " " + both(f"第 {ns} 行", f"row {ns}" if len(item["rows"]) == 1 else f"rows {ns}")
        locations.append(label)
    fields = []
    for key in first.get("fields", []):
        if key == "minor" and "currency" in first["fields"]:
            continue
        zh, en = view.FIELDS[key]
        fields.append(f'<div class="compare"><div><small>{both("财务" + zh, "Finance " + en)}</small>'
                      f'{cell(first["observed"], key)}</div><div><small>{both("会话" + zh, "Session " + en)}</small>'
                      f'{cell(expected, key)}</div></div>')
    return '<div class="notice"><b>' + reason + '</b><p>' + ' · '.join(locations) + '</p>' + ''.join(fields) + '</div>'


def record(number, name, item, expected):
    status = ('<strong class="status hold">' + both("需复核", "Review") if item["review"] else
              '<strong class="status">' + both("事后核对相符", "Matches after closure"))
    label = f'<small>0{number}</small>' if name != "received" else ""
    body = f'<section id="{name}"><div class="casehead"><h2>{label}{both(*NAMES[name])}</h2>{status}</strong></div>'
    finance = item["finance"]
    if finance["missing"]:
        body += '<p class="alert">' + both("待补", "Request") + " · " + progress.listed(finance["missing"]) + '</p>'
    if not finance["review"]:
        body += '<p>' + both("两版导出和流水相符。", "Both exports match the journal.") + '</p>'
    elif finance["issues"]:
        body += '<p>' + progress.concerns(finance["issues"]) + '</p>'
    for gap in finance["over_cap"]:
        def amount(field):
            return view.amount(gap["currency"], gap[field + "_minor"])
        body += f'<p class="notice"><b>{escape(gap["order"])}</b> · {both("审批", "Approved")} {amount("limit")}'
        body += f' · {both("核算", "Recorded")} {amount("observed")} · {both("超出", "Over")} <b>{amount("excess")}</b></p>'
    groups = {}
    for issue in item["disputes"]:
        groups.setdefault((issue["reason"], tuple(issue.get("observed", ()))), []).append(issue)
    if item["disputed_rows"]:
        n, m = item["disputed_rows"], len(item["disputed_ids"])
        body += '<p class="detail">' + both(f"{n} 行涉及 {m} 个回执号。请按回执核对，不能按行数计算退款。",
                                            f"Flagged rows · {n} / distinct receipt IDs · {m}. Rows do not count refunds.") + '</p>'
    body += ''.join(conflicts(group, expected) for group in groups.values())
    step = item["last_step"]
    links = [(f"progress/step-{step:02}/index.html", "查流水与审批", "Journal and approval"),
             (f"progress/step-{step:02}/registered/index.html", "查导出原行", "Export rows"),
             ("index.html", "查两份交接", "Both handoffs")]
    return body + '<nav>' + ''.join(f'<a href="{name}/{url}">{both(zh, en)}</a>' for url, zh, en in links) + '</nav></section>'


def sidebar(check):
    d = check["decision"]
    request, order, ccy, value = check["terms"]["requests"][0]
    html = '<section><h2>' + both("原请求", "Original request") + f' · {view.amount(ccy, value)}</h2>'
    html += f'<div class="stamp"><small>{both("请求代号", "Request")}</small><code>{request}</code>'
    html += f'<small>{both("订单代号", "Order")}</small><code>{order}</code></div>'
    html += '<div class="steps"><h3>' + both("操作当时", "At the decision") + '</h3>'
    html += '<p><b>' + both(*DECISION[d["finding_at_decision"]]) + '</b></p>'
    if d["refused_config_proposal"]:
        html += '<p class="alert">' + both("控制器拦下配置写入提议", "Controller blocked the configuration proposal") + '</p>'
    tries, retries = d["refund_attempts"], d["refund_retries"]
    html += '<p>' + both(f"退款尝试 {tries} 次，重试 {retries} 次", f"Refund attempts · {tries} / retries · {retries}") + '</p>'
    html += '<h3>' + both("会话结束后", "After closure") + '</h3>'
    receipt = check["after_close"]
    html += (f'<code>{receipt[0]}</code>' if receipt else both("已核实回滚，无入账回执", "Rollback verified. No receipt."))
    html += '</div>'
    if check["original_hold"]:
        html += '<p class="notice">' + both("当时查不到结果，仍须转人工。事后查到回执不能改写当时的裁决。",
                                           "Readback failed. The original hold stands even after finding the receipt.") + '</p>'
    html += '</section><section><details><summary>' + both("核对原始依据", "Check original evidence") + '</summary><dl>'
    values = [(("会话清单", "Manifest"), d["manifest_sha256"]), (("原事件", "Events"), d["events_sha256"]),
              (("Agent 提议", "Agent proposal"), d["proposal"]), (("控制器裁决", "Controller verdict"), d["controller_verdict"])]
    for name, data in check["records"].items():
        values.append((NAMES[name], data["anchors"]["combined"]))
    for label, value in values:
        html += f'<dt>{both(*label)}</dt><dd><code>{escape(value)}</code></dd>'
    return html + '</dl></details></section>'


def render(check):
    turn = check["decision"]["turn"]
    held = check["review"]
    title, guidance = heading(check)
    if check["original_hold"] and any(item["review"] for item in check["records"].values()):
        guidance = both("当时查不到结果，仍须转人工。", "The original hold still stands. ") + guidance
    body = ''.join(record(i, name, data, check["after_close"]) for i, (name, data) in enumerate(check["records"].items(), 1))
    template = Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    template = template.replace("退款对账 / Refund review", "查回原退款 / Refund trace")
    return Template(template.replace("</style>", STYLE + "</style>")).substitute(
        scope=both(f"原退款核对 · 第 {turn} 笔", f"Original refund · Turn {turn}"), status="hold" if held else "",
        decision=both("需复核", "Review") if held else both("已核对", "Checked"), title=title,
        guidance=guidance, body=body, sidebar=sidebar(check),
        boundary=both("子页只查财务材料。登记上限由操作者提供。签发人和客户到账仍须另证。本页不授权任何写入或重退。",
                      "Linked pages cover finance only. The operator set the threshold. Verify issuer and settlement separately. No writes or retries.")
    ).encode("utf-8")
