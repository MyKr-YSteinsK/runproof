"""Describe only verified desk records. The portable pages contain no executable code."""
from html import escape
from pathlib import Path

from demo import refund_desk_change as change, refund_desk_note as notes, refund_desk_recovery as recovery
from integrations.openjiuwen.inquiry import desk_intake as intake, desk_review as review


WORDMARK = ('<b><svg class="rp-mark" width="28" height="28" viewBox="0 0 24 24" aria-hidden="true" fill="#3154d9" stroke="none">'
            '<path d="M2 2.5H14.25C18.63 2.5 22 5.36 22 9.4C22 12.66 19.91 15.1 16.7 15.96L21.6 21.5H15.65L7.74 12.24H14.08C16.12 12.24 17.46 11.13 17.46 9.43C17.46 7.8 16.14 6.7 14.08 6.7H5.56ZM2 8.45L6.52 13.74V21.5H2Z"/></svg>RunProof</b>')


def selected(report, slot, entry):
    row = report["paths"][report["entries"][slot - 1]["path"]]
    commands = recovery.handoff(entry)
    if "change" in report and row["turn"] is not None:
        base = recovery.WALK + "desk-retest " + recovery.identity(entry)
        commands["retest"] = [base + " --rule " + rule for rule in report["change"]["rules"]]
    later = slots(report, row["continued_in"])
    if not row["waiting"] or later or review.stopped(row):
        del commands["resume"]
    return {"slot": slot, "answered_in": later, **commands}


def slots(report, keys):
    return [e["slot"] for e in report["entries"] if e["path"] in keys]


def numbers(ids):
    return ", ".join(f"#{n:02}" for n in ids)


def groups(report):
    def order(item):
        k, path = item
        return (bool(path["continued_in"]), not intake.needs_review(path),
                path["turn"] or 0, slots(report, [k])[0])

    return sorted(report["paths"].items(), key=order)


def result(row, say, legacy=False):
    if row["waiting"]:
        if row["continued_in"]:
            return say("有后续记录", "Continued elsewhere")
        if row["turn"] is None:
            if review.stopped(row):
                return say("未定位，转人工", "Unidentified. Escalate.")
            return say("等发起人登记", "Awaiting registration")
        if review.stopped(row):
            return say("取件已停", "Pickup stopped")
        if row.get("clues") and row["clues"][-1]["field"]:
            return say("等申请人答复", "Waiting for the applicant")
        return say("待补原件", "Waiting for a file")
    return {"confirmed": say("已入账", "Credited" if legacy else "Posted to ledger"),
            "rolled_back": say("已回滚", "Rolled back"),
            "hold": say("仍未查清", "Unresolved")}[row["result"]["decision"]]


def holder(q, say):
    if q["to"] == "registration":
        return say("发起人的登记", "the initiator's register")
    if q["to"] == "operator":
        return say("维护者的事件文件", "the operator’s event file")
    return say("发起人的原工单", "the initiator’s ticket")


def answer(reply, say):
    if reply["answer"] == "declined":
        return say("拒绝提供", "Declined")
    if reply["answer"] == "unavailable":
        return say("找不到原件", "Unavailable")
    if reply["answer"] == "copy":
        return say("又交来相同文件", "Same file again")
    n = reply["item"]
    return (say(f"交来第 {n} 笔的原件", f"File for request {n}") +
            (say("，相符", " · match") if reply["match"] else say("，不符", " · mismatch")))


def advice(row, say, legacy=False):
    if row["continued_in"]:
        return say("此份停在问题发出时。先看同一问已有的答复，避免重复索取。",
                   "This stops at a question. Check the longer records before asking again.")
    parts = []
    if row["turn"] is None:
        return recovery.intake_text(row["intake"], say)
    if review.stopped(row):
        parts.append(say("没有交件，尚未查账。请负责人核对存档，不要催交。",
                         "No delivery for this request. No ledger check. Escalate the archive check."))
    elif row.get("clues") and row["clues"][-1]["field"]:
        field = recovery.clue_label(row["clues"][-1]["field"], say)
        parts.append(say(f"接着核实申请人的{field}。尚未查账。", f"Ask about {field}. No ledger check yet."))
    elif row["waiting"]:
        what = holder(row["waiting"], say)
        parts.append(say(f"核准后只补{what}。尚未查账。", f"After confirmation, obtain only {what}. No ledger check yet."))
    elif row["missing"]:
        reason = row["answers"][-1]["answer"]
        if reason == "declined":
            parts.append(say("拒交，停止催交，转负责人。", "Declined. Stop asking and escalate."))
        elif reason == "unavailable":
            parts.append(say("找不到原件，人工追查存档。", "Original unavailable. Check the archive."))
        else:
            parts.append(say("补件后仍有缺口，人工核准登记。", "Files still missing. Check the register manually."))
        parts.append(say("未查账。", "No ledger check."))
    elif row["result"]["decision"] == "hold":
        parts.append(say("文件相符，交易状态查不到，请人工核实交易。", "Files match. Check the unavailable transaction state manually."))
    elif row["result"]["decision"] == "rolled_back":
        parts.append(say("25 元未入账，余额没变。", "No balance change. The ¥25 refund was rolled back."))
    elif legacy:
        parts.append(say("25 元已入账，勿重复付款。", "¥25 credited. Do not pay again."))
    else:
        parts.append(say("退款账增加 25 元。顾客是否到账仍须向支付方确认。",
                         "The ledger increased by ¥25. Confirm customer settlement separately."))
    if row["excluded"]:
        parts.append(say("排除过错件，仍须追查来源。", "Trace the mismatched file even after correction."))
    if "intake" in row:
        parts.append(recovery.intake_text(row["intake"], say))
    return " ".join(parts)


def choices(report, difference, say):
    for keys in sorted(difference["alternatives"], key=lambda ks: slots(report, ks)[0]):
        row = report["paths"][keys[0]]
        if difference["to"] == "registration":
            reply = row["intake"]["history"][difference["step"] - 1]
            if reply["status"] == "LOCATED":
                label = say("登记指向第 %d 笔" % row["turn"], "Registration for request %d" % row["turn"])
            else:
                label = say("尚未定位", "Unresolved") + " · " + reply["status"] + " · " + reply["reply_sha256"][:12]
        elif "field" in difference:
            event = next(a for a in review.applicant_answers(row) if a["question"] == difference["question"])
            label = recovery.clue_label(event["field"], say) + " · " + recovery.clue_label(event["item"], say)
        else:
            event = next(a for a in row["answers"] if a["question"] == difference["question"])
            label = answer(event, say)
        yield slots(report, keys), label


def statements(checks, say):
    for name, item in checks.items():
        step = item["decided_at_step"]
        line = say(*notes.QUESTIONS[name]) + " · " + say(*notes.LABELS[item["verdict"]])
        yield line + (say(f"（第 {step} 步）", f" (step {step})") if step else "")


def stopped(reason, en, *, slot=None):
    if reason == "EXAMPLE_CASE_DIRECTORY":
        print("Use --example-case with a trusted case directory under .local. For a complete handoff use --entry FILE SHA256."
              if en else "--example-case 要填 .local 下的原案目录。已有完整交接文件，请用 --entry 文件 独立指纹。")
    if reason == "REVIEW_RULES":
        print("Use --retest alone or give two supported rules in order."
              if en else "单独使用 --retest，或按顺序给两个支持的策略名。")
    if reason == "SAVED_RULES":
        print("The check uses the saved rules. To change policies use --from-review FOLDER SHA256 --retest A B."
              if en else "复核时沿用已保存的策略。更换策略请用 --from-review 原目录 独立指纹 --retest 策略A 策略B。")
    if reason == "WRONG_TRANSFER" and slot is not None:
        print(f"Handoff {slot} does not match its digest. Keep the file and check that pair with the sender."
              if en else f"第 {slot} 份交接的指纹不符。保留文件，向交班人核对这一组文件与独立指纹。")
    elif reason == "WRONG_REVIEW":
        print("The saved review report does not match its digest. Use the digest supplied for this folder."
              if en else "保存的复核报告与指纹不符。请用为这份目录另行保存的报告指纹核对。")
    elif reason == "RECORD_NEEDS_CASE":
        print("This is a small record. Recheck it with desk-check and --case, or ask for a full handoff."
              if en else "这是一份单条进度。请用 desk-check 加 --case、原案目录和原案指纹复算，或请交班人提供完整交接。")
    elif reason == "POSITION":
        print("Use an entry number printed by the report with --select."
              if en else "请给 --select 填入报告中已有的来件位置。")
    if reason in ("REVIEW_CHANGED", "UNEXPECTED_FILE", "MISSING_FILE", "REVIEW_MISMATCH"):
        print("Use matching trusted source. Preserve the folder. Recheck each file with its independent pin."
              if en else "请保留目录，使用同版可信源码复核。若仍有差异，按独立指纹逐份核对。")
    if reason == "REVIEW_STYLE":
        print("Restore the trusted review stylesheet before trying again."
              if en else "请从可信源码恢复复核页样式。整组复测还需要 demo/refund_desk_change.css。")


def show(data, en):
    def say(zh, english):
        return english if en else zh

    report = data["report"]
    if "change" in report:
        if "source_review_sha256" in data:
            print(say("本次先复核的原报告", "Source review checked first"), data["source_review_sha256"])
        print(say("整组仍需复核", "Review required for this set") if report["review"]
              else say("整组复算完成，未发现待办", "Checked. No open item in this set."))
        change.show(report, en, say, slots, numbers, answer)
        if report["change"]["review"]:
            print(say("复测中仍有提议被拦或结果未查清。", "Retest includes blocked or unresolved results."))
        print(say("原调查", "Original investigation"))
    if data.get("legacy_wording"):
        print(say("已复核旧版原页。旧页的入账字样只涉及退款账，不能说明顾客已收到钱。",
                  "Legacy pages verified. ‘Credited’ refers only to the ledger. Customer settlement is unknown."))
    c = report["counts"]
    original = report.get("original_review", report["review"])
    print(say("需要复核" if original else "来件中未发现待办",
              "Review required" if original else "No open item in these files"))
    print(say("文件", "Files"), c["files"], say("副本", "Copies"), c["copies"],
          say("独立开始的调查", "Sessions"), c["openings"], say("答复分歧", "Disagreements"), c["differences"],
          say("仍需处理的路径", "Paths needing review"), c["needs_review"])
    if c["reused_nonces"]:
        print(say("不同情境用了同一个调查编号，分别保留，请核实来源。", "Reused opening identifiers. Check sources separately."))
    for diff in report["differences"]:
        print(say("同一问，步骤", "Same question at step"), diff["step"], holder(diff, say))
        for ids, text in choices(report, diff, say):
            print(" ", numbers(ids), text)
    for k, row in groups(report):
        tag = numbers(slots(report, [k]))
        print(tag, say("退款", "Refund"), row["turn"] or "—", row["request"] or "", result(row, say), advice(row, say))
        for clue in row.get("clues", []):
            print("  ", recovery.clue_text(clue, say))
        if row["continued_in"]:
            print("  →", numbers(slots(report, row["continued_in"])))
    for e in report["entries"]:
        if e["copy_of"]:
            print(numbers([e["slot"]]), say("副本，内容同", "Copy of"), numbers([e["copy_of"]]))
    print(say("仅核对收到的材料。不能判定谁签发、是否齐全或最新。禁止据此重发。",
              "Only these files were checked. Issuer, completeness and recency are unknown. No retry authorized."))
    print(say("顾客是否到账仍需支付方确认。", "Customer settlement requires separate confirmation."))
    print(say("本次新建合成退款", "New synthetic refunds"), data["new_refund_attempts"],
          say("复算时新调用 SDK 0 次", "No SDK calls during replay"))
    print(say("复核报告 SHA-256，请另存", "Review SHA-256 · keep separately"), data["review_sha256"])
    if "folder" in data:
        print(Path(data["folder"]) / ("english.html" if en else "index.html"))
        print(say("完整目录含合成原件，只交给可信接收人。以下命令复核整份目录。",
                  "Includes all synthetic originals. Share only with trusted recipients. Recheck the entire folder."))
        print(data["check"] + (" --en" if en else ""))
        print(say("在核对命令末尾加 --select 和位置数字，可查看单份复算或接手命令。",
                  "Append --select and a position number to see commands for that file."))
        pair = recovery.identity((Path(data["folder"]), data["review_sha256"]))
        print(say("按申请查看未查清的交易、错件和分歧", "See unresolved transactions and anomalies by request"))
        print(recovery.desk_command(recovery.WALK + "desk-shift --review " + pair, en))
        print(say("更换策略时，把 --check 换成 --from-review，末尾加 --retest 和两个策略名。",
                  "To change policies replace --check with --from-review and append --retest and two rule names."))
    if "selected" in data:
        chosen = data["selected"]
        flag = " --en" if en else ""
        if "claims" in report:
            path = report["entries"][chosen["slot"] - 1]["path"]
            for line in statements(report["claims"][path], say):
                print(line)
        print(numbers([chosen["slot"]]), chosen["verify"] + flag, sep="\n")
        for test in chosen.get("retest", []):
            print(test + flag)
        if "resume" in chosen:
            print(say("请先确认要跟进的确是这一份，勿混用其他答复。", "Confirm this is the intended path. Keep answers separate."))
            print(chosen["resume"] + flag)
        elif chosen["answered_in"]:
            print(say("先看同一问的已有答复，避免再次索取。", "Review the replies before asking again."),
                  numbers(chosen["answered_in"]))
        else:
            print(say("这条调查已经停止或完成，没有待答问题。", "This path stopped or finished. No pending question."))


def style(name="refund_desk_review.css"):
    path = Path(__file__).with_name(name)
    try:
        css = path.read_text(encoding="utf-8")
    except OSError:
        raise ValueError("REVIEW_STYLE") from None

    if not css.strip():
        raise ValueError("REVIEW_STYLE")
    return css


def page(report, en, css):
    """Reproduce v1 byte for byte only when verifying an independently pinned v1 report."""
    legacy = report["schema"] == review.LEGACY
    def say(zh, english):
        return english if en else zh

    c = report["counts"]
    other = "index.html" if en else "english.html"
    title = say("退款交接复核", "Refund handoff review")
    first = say("有待办，先核对再接班", "Check the open questions") if report["review"] else say(
        "本组未发现待办", "No open item in this set")
    head = say("同一问收到不同答复", "One question, different answers") if c["differences"] else first
    intro = say("请负责人核实各份答复的来源。保留原件，不能用副本数量或保存时间决定。",
                "Ask the owner to confirm each reply. Keep the originals. File counts and dates cannot settle this.")
    if not c["differences"]:
        intro = say("只核对交来的材料。仍须独立确认签发人、来件范围及是否有更新。",
                    "Only supplied files checked. Confirm the issuer, scope and any later updates independently.")
    entries = report["entries"]
    ordered = groups(report)
    openings = {}
    for e in entries:
        key = report["paths"][e["path"]]["opening"]
        openings.setdefault(key, len(openings) + 1)

    def badge(n):
        item = entries[n - 1]
        copied = say("副本", "copy")
        text = copied if item["copy_of"] else result(report["paths"][item["path"]], say, legacy)
        return f'<a class="tag" href="#p{n}">#{n:02} {text}</a>'

    def tags(ids):
        return '<span class="tags">' + "".join(badge(i) for i in ids) + '</span>'

    def code(label, value):
        return f'<div class="proof"><dt>{label}</dt><dd>{escape(str(value))}</dd></div>'

    def event(a):
        if a["to"] == "registration":
            return code(say("登记问题指纹", "Registration question"), a["prompt_sha256"])
        return (code(say("问题指纹", "Question digest"), a["prompt_sha256"]) +
                code(say("取件编号", "Holder reference"), a["reference"]) +
                code(say("预期原件", "Expected file"), a["expected"]))

    def difference(d):
        divisions = []
        for ids, text in choices(report, d, say):
            divisions.append(f'<li><strong>{escape(text)}</strong>{tags(ids)}</li>')
        key = d["alternatives"][0][0]
        item = report["paths"][key]
        return f"""<article class="split">
<div class="meta">{say("调查", "Session")} {openings[item["opening"]]} · {say("第", "Step ")}{d["step"]}{say(" 步", "")}</div>
<h3>{say("核对", "Check ")}{holder(d, say)}</h3>
<ul class="answers">{"".join(divisions)}</ul>
<details><summary>{say("同一问的依据", "Why this is the same question")}</summary>
<p>{say("原案、调查起点和提问前的所有记录相同。不能只凭取件编号合并几次调查。",
        "Same case, opening and prior conversation. The holder reference alone cannot identify the opening.")}</p>
<dl>{event(d)}{code(say("包含前文的问题指纹", "Question with prior history"), d["question"])}</dl></details></article>"""

    def detail(k, row):
        items = [e for e in entries if e["path"] == k]
        marks = []
        for e in items:
            slot = e["slot"]
            if e["copy_of"]:
                marks.append(f'<span id="p{slot}" class="copy">#{slot:02} {say("是副本，同", "copy of ")}#{e["copy_of"]:02}</span>')
            else:
                marks.append(f'<span id="p{slot}" class="tag">#{slot:02}</span>')
        files = []
        for e in items:
            n = e["slot"]
            engine = " → ".join(e["engines"])
            for engines in e.get("clue_engines", []):
                engine += say(" / 线索 ", " / Clues ") + " → ".join(engines)
            files.append(f"""<h4>#{n:02} · handoff-{n:02}.json</h4>
<p>{say("在已核对的整组命令末尾加", "Append to the checked folder command")} <code>--select {n}</code></p>
<dl>{code(say("交接文件", "Handoff"), e["handoff_sha256"])}{code(say("调查进度", "Record"), e["record_sha256"])}
{code(say("各轮执行方式", "Recorded engines"), engine or say("尚未调用", "Not started"))}
{code(say("记录中的 SDK 调用数", "Recorded SDK calls"), e["recorded_sdk_calls"])}</dl>""")
        history = []
        if intake_row := row.get("intake"):
            history.append("<dl>" + code(say("选单过程", "Registration history"), intake_row["intake_sha256"]) + "</dl>")
            for index, reply in enumerate(intake_row["history"], 1):
                history.append(f'<h4>{index} · {say("登记", "Registration")} · {escape(reply["status"])}</h4>'
                               f'<dl>{code(say("问题", "Question"), reply["question_sha256"])}'
                               f'{code(say("答复", "Reply"), reply["reply_sha256"])}</dl>')
        for entry in row.get("clues", []):
            history.append("<p>" + escape(recovery.clue_text(entry, say)) + "</p>")
        for a in row["answers"]:
            title = f'{a["step"]} · {holder(a, say)}'
            received = code(say("实际文件", "Received file"), a["file"]) if a["file"] else ""
            history.append(f'<h4>{title}</h4><p>{escape(answer(a, say))}</p><dl>{event(a)}{received}</dl>')
        if row["waiting"]:
            q = row["waiting"]
            pending = say("未交件", "Not delivered") if review.stopped(row) else say("待答", "Pending")
            history.append(f'<h4>{q["step"]} · {holder(q, say)} · {pending}</h4><dl>{event(q)}</dl>')
        if row["retry_blocked_in_control"]:
            history.append(f'<p>{say("对照程序的重发提议被拦下。", "Retry proposal blocked in the control.")}</p>')
        more = ""
        if row["continued_in"]:
            has_clues = any(report["paths"][p].get("clues") for p in row["continued_in"])
            more = say("后续进度" if has_clues else "已答复的位置", "Continued in") + tags(slots(report, row["continued_in"]))
        if row["reused_nonce"]:
            more += f"""<p class="warn">{say("不同情境用了同一个调查编号。请核实来源，分别处理。",
                                         "Opening identifier reused across contexts. Keep the cases separate.")}</p>"""
        active = not row["continued_in"] and intake.needs_review(row)
        state = "hold" if active else "past" if row["continued_in"] else "done"
        start = {"none": say("起初缺两份", "Both missing at start"), "other": say("先有错件", "Mismatch at start"),
                 "both": say("起初两份都在", "Both present at start"), "ticket": say("起初有工单", "Ticket at start"),
                 "registration": say("待核登记", "Check register"),
                 "events": say("起初有事件文件", "Event file at start")}[row["start"]]
        if not legacy and row["turn"] is not None:
            lines = "".join("<li>" + escape(line) + "</li>" for line in statements(report["claims"][k], say))
            title = say("本次调查能支持哪些说法？", "Which statements does this investigation support?")
            more += f"<details><summary>{title}</summary><ul>{lines}</ul></details>"
        return f"""<article class="route {state}">
<div class="routehead"><div class="tags">{"".join(marks)}</div><span class="state">{result(row, say, legacy)}</span></div>
<h3>{say("退款", "Request")} {row["turn"] or "—"} · {say("调查", "Session")} {openings[row["opening"]]} · {start}</h3>
<p class="mono">{escape(row["request"] or "")}</p><p class="note">{advice(row, say, legacy)}</p>{more}
<details><summary>{say("查看原件、每次答复和复算位置", "Files, replies and replay positions")}</summary>
<p class="steps">{escape(" → ".join(row["steps"]))}</p>
<dl>{code(say("原案", "Case"), row["case_sha256"])}{code(say("调查", "Session"), row["opening"])}</dl>
{"".join(history)}{"".join(files)}</details></article>"""

    open_label = say("原调查待办", "Original open paths") if "change" in report else say("仍需处理", "Open paths")
    metrics = [(c["files"], say("收到文件", "Files")), (c["copies"], say("其中副本", "Copies")),
               (c["openings"], say("调查次数", "Sessions")), (c["differences"], say("答复分歧", "Conflicts")),
               (c["needs_review"], open_label)]
    totals = "".join(f"<div><dt>{label}</dt><dd>{n}</dd></div>" for n, label in metrics)
    routes = "".join(detail(k, row) for k, row in ordered)
    gaps = "".join(difference(d) for d in report["differences"])
    empty = say("未发现同一问有两种答复。分别开始的调查仍需单独核对。",
                "No conflicting replies to one question. Separate openings remain separate.")
    status = say("需复核", "Review") if report["review"] else say("已复算", "Replayed")
    panel = ""
    if "change" in report:
        panel = change.panel(report, en, say, slots, tags, answer)
        title = say("交接复核与 Agent 复测", "Handoff review and agent retest")
        if report["change"]["review"] and not report["original_review"]:
            head = say("原调查已完成，复测仍需核对", "Original clear. Check the retest.")
        elif c["differences"]:
            head = say("同一问收到不同答复，分开复测", "Conflicting replies. Test each path separately.")
    return f"""<!doctype html>
<html lang="{say("zh-CN", "en")}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} · RunProof</title><style>{css}</style></head>
<body><header><nav aria-label="{say("导航", "Navigation")}">{WORDMARK}
<a href="#records">{say("逐份核对", "Files")}</a><a href="#how">{say("如何接班", "Resume")}</a>
<a class="lang" href="{other}" lang="{say("en", "zh-CN")}">{say("English", "中文")}</a></nav></header>
<main><div class="kicker">{title} <span>{status}</span></div>
<h1>{head}</h1><p class="intro">{intro}</p><dl class="counts">{totals}</dl>
{panel}<div class="columns"><div><section id="answers"><h2>{say("先看分歧", "Compare answers")}</h2>
{gaps or '<p>'+empty+'</p>'}</section>
<aside id="how"><h2>{say("如何接班", "How to resume")}</h2>
<ol><li>{say("用独立取得的报告指纹核对整个目录。", "Verify the folder with an independently obtained report digest.")}</li>
<li>{say("找到位置编号。在已核对的命令末尾加上选择参数，例如", "Use a position number with the checked command, for example")} <code>--select 1</code>{say("。", ".")}</li>
<li>{say("先单独复算。只有尚待答复且没有后续记录时才提供接手命令。请负责人确认要沿用哪条记录。",
         "Verify that file first. Only a pending question without a later reply offers a resume command. Confirm the path with its owner.")}</li></ol>
<p>{say("每个位置对应一份完整的合成交接。位置编号不代表先后顺序。", "Each position is a complete synthetic handoff. Positions do not indicate recency.")}</p>
</aside></div>
<section id="records"><h2>{say("各条记录", "Investigation records")}</h2>
<p class="sub">{say("待办在前，末尾保留已有后续的记录。点击位置编号可以跳转。", "Open paths first. Earlier snapshots follow. Follow a position to jump to its record.")}</p>
{routes}</section></div>
<footer><strong>{say("保留原件，禁止据此重发", "Keep the originals. No retry authorized.")}</strong>
<p>{say("仅核对本组材料，不能证明签发人、完整性或最新状态。复算没有运行在线模型或 SDK。",
        "Issuer, completeness and recency are unverified. No online model or SDK was used for replay.")}</p>
<dl>{code(say("去重后调查内容的指纹。核对整个目录请用报告指纹", "History digest, distinct from the report digest"), report["history_sha256"])}</dl></footer>
</main></body></html>
""".encode("utf-8")
