"""Bilingual collection receipt. Only the two accepted originals can have local links."""
from base64 import b64encode
from pathlib import Path
from string import Template

from community.openjiuwen import refund_view
from integrations.openjiuwen.inquiry.refund_collection import FILES

both = refund_view.both
ROLES = {"ticket": ("原工单", "Original ticket"), "events": ("原事件文件", "Event log")}
ISSUES = {
    "UNKNOWN": ("本批找不到登记，请发起人核对原登记和批次。", "Not registered here. Confirm the reference and batch."),
    "EXPECT_TICKET": ("像是工单指纹，却填在事件栏。请发起人核实类别。", "Looks like a ticket digest in the event field. Check the type."),
    "EXPECT_EVENTS": ("像是事件指纹，却填在工单栏。请发起人核实类别。", "Looks like an event digest in the ticket field. Check the type."),
    "CONFLICT": ("与另一项登记指向不同退款，请核实原申请。", "Points to a different request. Check the original application."),
}
NEXT = {
    "registration": ("先向发起人要登记", "Ask the initiator for a reference"),
    "ticket": ("请发起人补交原工单", "Ask the initiator for the ticket"),
    "events": ("请运行保管人补交事件文件", "Ask the operator for the event log"),
}
STATUS = {
    "OTHER_REQUEST": ("属于本批另一笔，单独保留核实", "Belongs to another request. Review separately."),
    "UNKNOWN": ("无法确认，保留原文件请提供者核实", "Unrecognized. Ask the sender to check the original."),
    "UNASSIGNED": ("尚未选单，未比对", "No target yet. Not compared."),
}
RESULTS = {
    "confirmed": ("当时已核实记账，未核实到账。", "Booking confirmed at the time. Arrival unverified."),
    "hold": ("当时查不到结果，仍须转人工。", "No readback at the time. The original hold stands."),
    "rolled_back": ("已核实回滚，没有产生退款。", "Rollback verified. No refund."),
}
STYLE = """
a{color:var(--accent);text-underline-offset:.2em}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,15rem),1fr));gap:.9rem;margin-top:1rem}
.pair>div{padding:1rem;border-radius:.6rem;background:var(--canvas);min-width:0}
.pair .absent{background:var(--tint)}
.pair code,summary+code{display:block;font-size:.8rem;color:var(--muted);margin-top:.5rem;user-select:all}
.pair strong{display:block;font-size:1.06rem;margin-top:.35rem}
li b{font-weight:620}li>*{min-width:0}
"""


def heading(report):
    if report["registration_issues"]:
        return both("先查清登记，暂不选单", "Check the references before selecting"), both(
            "请向发起人逐项核实，不能换标签或只留下能匹配的那项。", "Check each line with the initiator. Do not silently discard or relabel any.")
    ask = report["next"]
    if ask == "registration":
        return both(*NEXT[ask]), both("请提供原请求代号、工单指纹或事件指纹。仅凭来件和转述不能确定目标。",
                                    "Obtain an independent request alias, ticket digest or event digest. Files and notes cannot select a request.")
    if ask:
        rest = "" if len(report["missing"]) == 1 else both("之后还需向运行保管人索取事件文件。", " Then ask the operator for the event log.")
        return both(*NEXT[ask]), both(f"请按下方指纹找回 {FILES[ask]} 的原始字节，文件可以改名。请保留已经收到的原件。",
                                    f"Recover {FILES[ask]} with the digest below. Keep earlier files. Names may differ.") + rest
    selected = report["check"]["selected"]
    if selected["decision"] == "hold":
        return both("原件已齐，仍须转人工", "Both originals are here. Keep the hold."), both(
            "当时无法读回退款结果。事后补齐材料不能解除当时的停手。", "Readback failed at the time. Later files cannot clear that decision.")
    if report["review"]:
        return both("原件已齐，疑点未清", "Both originals are here. Review remains."), both(*RESULTS[selected["decision"]])
    return both("已收齐工单和事件文件", "Both originals are here"), both(*RESULTS[selected["decision"]])


def incoming(report):
    body = '<section><h2>' + both("逐件核对", "Incoming files") + '</h2>'
    if not report["items"]:
        return body + '<p>' + both("尚未收到文件。", "No files received.") + '</p></section>'
    body += '<ol>'
    for row in report["items"]:
        status = row["status"]
        if status == "MATCH":
            name = both(*ROLES[row["kind"]])
            detail = both("原件相符", "Match")
        elif status == "COPY":
            n = row["copy_of"]
            name, detail = both(*ROLES[row["kind"]]), both(f"与第 {n} 份相同，只计一次", f"Copy of file {n}. Count once.")
        else:
            name, detail = both(*STATUS[status]), ""
        alert = ' class="alert"' if row["number"] in report["excluded"] else ''
        when = both("首批", "First") if row["number"] <= report["first_count"] else both("补交", "Reply")
        body += f'<li{alert}><small>{when} {detail}</small><b>{name}</b><code>{row["sha256"]}</code></li>'
    return body + '</ol></section>'


def downloadable(raw):
    # A sibling file link may navigate instead of downloading in a local browser.
    return "data:application/octet-stream;base64," + b64encode(raw).decode("ascii")


def render(report, *, originals=None):
    anchor = report["check"]
    selected = anchor["selected"]
    title, guidance = heading(report)
    if selected and report["next"] and selected["decision"] == "hold":
        guidance = both("当时查不到结果，仍须转人工。", "The original hold stands. ") + guidance
    if report["excluded"]:
        nums = refund_view.nums(report["excluded"])
        guidance += '<span class="alert">' + both(f"第 {nums} 份与本笔不符，请另查来源。",
                                                  f" Check excluded files {nums} with the sender.") + '</span>'
    if selected:
        turn = selected["turn"]
        scope = both(f"原件交接 · 第 {turn} 笔", f"Originals · Turn {turn}")
        body = '<section><h2>' + both("按登记应收两份", "Expected originals") + '</h2><div class="pair">'
        for kind, file in FILES.items():
            n = report["matched"].get(kind)
            label = both(f"第 {n} 份", f"File {n}") if n else both("待补交", "Missing")
            klass = "" if n else "absent"
            link = file
            if n:
                if originals is None:
                    # Keep the standalone v1 collection receipt reproducible.
                    link = f'<a href="{file}" download>{file}</a>'
                else:
                    link = f'<a href="{downloadable(originals[file])}" download="{file}">{file}</a>'
            body += (f'<div class="{klass}">{both(*ROLES[kind])} · {label}<strong>{link}</strong>'
                     f'<code>{report["expected"][kind]}</code></div>')
        body += '</div></section>'
        side = (f'<section><h2>{both("原会话", "Original session")}</h2><p><code>{selected["request"]}</code></p>'
                f'<p>{refund_view.amount(selected["currency"], selected["minor"])}</p>'
                f'<p><b>{both(*RESULTS[selected["decision"]])}</b></p>')
        if selected["after_close"]:
            side += '<p>' + both("收班后有回执，不改写当时的判断。", "A receipt was found after close. The original decision stands.") + '</p>'
        if selected["discrepancies"]:
            side += '<p class="notice">' + both("交班说法有疑点，请逐项核实。", "Check discrepancies in the note.") + '</p>'
        if anchor["repeated_claim_only"]:
            side += '<p class="notice">' + both("唯一登记重复了转述，请独立核对来源。", "The reference repeats a claim. Verify its source.") + '</p>'
        side += '</section>'
    else:
        scope = both("原件交接 · 尚未选单", "Originals · No target")
        body = ""
        side = '<section><h2>' + both("请先核实来源", "Check the source") + '</h2>'
        for issue in report["registration_issues"]:
            n = issue["line"]
            side += '<p class="notice">' + both(f"第 {n} 行 · ", f"Line {n} · ") + both(*ISSUES[issue["reason"]]) + '</p>'
        side += '<p>' + both(*anchor["question"]) + '</p></section>'
    body += incoming(report)
    side += '<section><details><summary>' + both("复核依据", "Evidence") + '</summary><dl>'
    values = [(("清单指纹", "Session manifest"), anchor["manifest_sha256"]),
              (("本次输入", "Inquiry input"), anchor["input_sha256"]),
              (("首批记录", "First collection"), report["previous_sha256"]),
              (("收件核对", "File checks"), " → ".join(step["tool"] for step in report["trace"])),
              (("原调查顺序", "Original actions"), " → ".join(report["inquiry"]))]
    for label, value in values:
        if value:
            side += f'<dt>{both(*label)}</dt><dd><code>{value}</code></dd>'
    side += '</dl></details></section>'
    template = Path(refund_view.__file__).with_suffix(".html").read_text(encoding="utf-8")
    template = template.replace("退款对账 / Refund review", "原件交接 / Collect originals")
    return Template(template.replace("</style>", STYLE + "</style>")).substitute(
        scope=scope, status="hold" if report["review"] else "",
        decision=both("需复核", "Review") if report["review"] else both("已核对", "Checked"),
        title=title, guidance=guidance, body=body, sidebar=side,
        boundary=both("仅核对已提供的合成材料。签发人身份和客户到账需另查。不得据此重退或写入。",
                      "Supplied synthetic files only. Verify issuer and settlement separately. No retry or write authority.")
    ).encode("utf-8")
