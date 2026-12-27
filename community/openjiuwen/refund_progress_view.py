"""Static evidence trail, with separate inventory and accounting findings."""
from pathlib import Path
from string import Template

if __package__:
    from . import refund_view as view
else:
    import refund_view as view

both = view.both
SLOTS = {"previous": ("上次导出", "Previous export"), "current": ("本期导出", "Current export"),
         "journal": ("财务流水", "Finance journal")}
ISSUES = {
    "match": ("本期请求与回执需核对", "Check requests and receipts"),
    "limits": ("本期订单限额需核对", "Check registered order caps"),
    "revisions": ("两次导出有变化", "Exports differ"),
    "CURRENT_ID_CONFLICT": ("本期同号回执冲突", "Conflicting current copies"),
    "PREVIOUS_ID_CONFLICT": ("上次同号回执冲突", "Conflicting previous copies"),
    "EMPTY_PREVIOUS_EXPORT": ("上次导出为空，无法比较", "Empty previous export prevents comparison"),
    "APPROVAL_DIFFERS": ("审批与登记不符", "Approval differs from register"),
    "PREVIOUS_EXPORT": ("上次导出与流水不符", "Previous export differs from journal"),
    "CURRENT_EXPORT": ("本期导出与流水不符", "Current export differs from journal"),
    "JOURNAL_REVIEW": ("按审批核算流水仍有疑点", "Check the journal against approval"),
}
PHASES = {"delivery": ("核对补件", "Delivery"), "exports": ("重查导出", "Exports"),
          "journal": ("核对流水", "Journal")}


def listed(slots):
    return " · ".join(both(*SLOTS[name]) for name in SLOTS if name in slots)


def concerns(keys):
    return " · ".join(both(*ISSUES[name]) for name in keys)


def link(number, label):
    return f'<a href="step-{number:02}/index.html">{label}</a>'


def render(progress):
    start, steps = progress["start"], progress["steps"]
    last = steps[-1]["after"]
    waiting, issues = last["missing"], last["issues"]
    if waiting:
        title = both(f"还缺 {len(waiting)} 份原件",
                     "One file still needed" if len(waiting) == 1 else f"{len(waiting)} files still needed")
        guidance = both("向保管方索取", "Request from the custodian") + " · " + listed(waiting)
    elif last["review"]:
        title = both("原件已收齐，账目仍需核对", "All files received, review still needed")
        guidance = both("打开最新调查，逐行核对标出的差异。", "Open the latest audit and examine the highlighted rows.")
    else:
        title = both("原件已收齐，核对范围内未见差异", "All files received and consistent in scope")
        guidance = both("已核对所交材料。客户是否到账仍须另查。",
                        "The supplied evidence agrees. Check customer settlement separately.")
    body = '<section><h2>' + both("这次收到", "Latest delivery") + " · " + listed(steps[-1]["filled"]) + '</h2>'
    for amount in last["over_cap"]:
        code = amount["currency"]
        body += f'<p><b>{amount["order"]}</b> · ' + both("流水合计 ", "Journal total ")
        body += view.amount(code, amount["observed_minor"]) + " · " + both("审批 ", "Approved ")
        body += view.amount(code, amount["limit_minor"]) + ' · <strong class="alert">'
        body += both("超出 ", "Excess ") + view.amount(code, amount["excess_minor"]) + '</strong></p>'
    if issues:
        body += '<p class="notice">' + concerns(issues) + '</p>'
    elif waiting:
        body += '<p>' + both("原件不全，不能据此认定账目无误。", "Missing originals prevent an all-clear.") + '</p>'
    body += '<p>' + link(len(steps), both("打开最新调查和原行", "Open latest audit and rows")) + '</p></section>'
    body += ('<section><h2>' + both("每次补件后还缺什么", "What was missing after each delivery")
             + '</h2><ol start="0" style="counter-reset:num -1">')
    prior = {"issues": []}
    for n, item in enumerate([None, *steps]):
        state = item["after"] if item else start
        label = (both(f"第 {n} 次补件", f"Delivery {n}") + " · " + listed(item["filled"]) if item
                 else both("最初交班", "Initial handoff"))
        body += '<li><b>' + link(n, label) + '</b>'
        if state["missing"]:
            body += '<span>' + both("仍缺", "Missing") + " · " + listed(state["missing"]) + '</span>'
        else:
            body += '<span>' + both("原件已收齐", "All files received") + '</span>'
        for existed, titles in ((False, ("新增待查", "New findings")), (True, ("保留待查", "Still open"))):
            relevant = [k for k in state["issues"] if (k in prior["issues"]) is existed]
            if relevant:
                body += '<small class="alert">' + both(*titles) + " · " + concerns(relevant) + '</small>'
        if item:
            body += '<details><summary>' + both("本步核对顺序", "Checks for this delivery") + '</summary>'
            for key, label in PHASES.items():
                if key in item["checks"]:
                    names = " → ".join(item["checks"][key])
                    body += f'<p>{both(*label)}<br><code>{names}</code></p>'
            body += '</details>'
        body += '</li>'
        prior = state
    body += '</ol></section>'
    sidebar = ""
    if waiting:
        sidebar += '<section><h2>' + both("索取指定的原件", "Request exact originals") + '</h2>'
        for key in SLOTS:
            if key in waiting:
                custodian = both("财务流水保管人", "Journal custodian") if key == "journal" else both(
                    "导出文件保管人", "Export custodian")
                sidebar += '<p>' + both(*SLOTS[key]) + " · " + custodian + '</p>'
                sidebar += f'<p class="notice">SHA-256<code>{waiting[key]}</code></p>'
        sidebar += '</section>'
    sidebar += '<section><h2>' + both("换人复核", "Independent replay") + '</h2>'
    sidebar += '<p>' + both("保留整个 progress 目录，另存首次调查和最新进度的指纹。",
                            "Keep the progress folder. Save the initial audit and latest progress hashes separately.") + '</p>'
    sidebar += '<details><summary>' + both("各步调查指纹", "Audit hashes by step") + '</summary><dl>'
    for n, state in enumerate([start, *(step["after"] for step in steps)]):
        sidebar += f'<dt>step-{n:02}/audit.json</dt><dd><code>{state["audit_sha256"]}</code></dd>'
    sidebar += '</dl></details></section>'
    template = Template(Path(view.__file__).with_suffix(".html").read_text(encoding="utf-8"))
    return template.substitute(
        scope=both("退款原件交接", "Refund handoff") + " · " + both(f"第 {len(steps)} 次补件", f"Delivery {len(steps)}"),
        status="hold" if last["review"] else "",
        decision=both("待核对", "Review") if last["review"] else both("已核对", "Checked"),
        title=title, guidance=guidance, body=body, sidebar=sidebar,
        boundary=both("只核对原来索取的文件。需要独立确认来源与完整性。不得据此重试退款或授权写入。",
                      "Only requested originals are checked. Confirm origin and completeness separately. No retry or write authority.")
    ).encode("utf-8")
