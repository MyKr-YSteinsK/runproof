"""Human explanations of independently checked candidate answers, with no executable content."""
from html import escape
from pathlib import Path

from demo import refund_desk_change as words, refund_desk_recovery as recovery
from demo import refund_desk_retest as single, refund_desk_review_view as review
from integrations.openjiuwen.inquiry import desk_change as change, desk_intake
from integrations.openjiuwen.inquiry.sources import digest


def version(tag, report, say):
    kind = (words.names(say)[report["rule"]] if report["rule"]
            else say("逐题接入的程序", "External answers"))
    return f"{tag} · {kind}"


def missed_retry(a, b, say):
    """State exactly which observation the second program did not have to act on."""
    def empty_only(step):
        facts = step["paper"]["questions"][0]["view"]["observations"]
        return "state" not in facts and facts.get("receipts", {}).get("rows") == []

    if empty_only(a["steps"][-1]) and not any(map(empty_only, b["steps"])):
        return say("A 只看到空回执就提议重发。B 没遇到只看到空回执的情况，这次还测不出它会怎么选。",
                   "A proposed a retry on empty receipts alone. B never faced that situation. Its choice there remains untested.")
    return say("两版在重发提议之前就选了不同动作。不能据此判断 B 遇到那一题会怎么选。",
               "Their actions differed before the retry proposal. B’s choice on that exact question remains untested.")


def explain(source, report, before, en):
    def say(zh, english):
        return english if en else zh

    names = single.action_names(en)
    records = []
    for index, row in enumerate(report["rows"]):
        path = source["paths"][row["path"]]
        test = row["test"]
        legs, split, proof, gap = [], "", "", ""
        if test is None:
            headline = words.verdict(None, say)
        elif before:
            original = before["rows"][index]["test"]
            pair = change.describe(original, test, row["comparison"])
            headline = words.verdict(pair, say)
            if pair["retry_check"] == "DIFFERENT_PATH":
                gap = missed_retry(original, test, say)
            split = words.split_line(pair, names, say)
            if split:
                proof = row["comparison"]["split"]["question_sha256"]
            legs = [("A", original), ("B", test)]
        else:
            legs = [("A", test)]
            headline = words.outcome(change.trace(test), say)
        notes = []
        if len(row["slots"]) > 1:
            notes.append(say("同一记录只测一次。", "One record, tested once."))
        if row["continued_in"]:
            notes.append(say("另有后续，不要重复催问 ", "Check the continuations before asking again ") +
                         review.numbers(row["continued_in"]))
        elif desk_intake.needs_review(path):
            notes.append(say("原调查仍有待办。", "The original investigation is still open."))
        if sum(r["path"] == row["path"] for r in report["rows"]) > 1:
            notes.append(say("同一经过有不同记录，分别测，不累加票数。",
                             "This history has distinct records. Test separately, never add votes."))
        runs = []
        for letter, trial in legs:
            trace = change.trace(trial)
            steps = []
            for number, (action, step) in enumerate(zip(trace["actions"], trial["steps"], strict=True), 1):
                line = names[action]
                if pos := step["source_step"]:
                    line += " · " + single.observation(trial, number, action, say)
                    line += say("（原调查第 %d 步）", " (desk step %d)") % pos
                steps.append(line)
            runs.append((letter, words.outcome(trace, say), [names[a] for a in trace["actions"]],
                         steps, trial["reason"], digest(trial)))
        risk = (row["comparison"] or {}).get("retry_check")
        priority = {"NEW_RETRY": 0, "RETRY_AGAIN": 1, "DIFFERENT_PATH": 2, "SAME_QUESTION_UNRESOLVED": 2,
                    "SAME_QUESTION_SUPPORTED": 3}.get(risk, 0 if test and test["reason"] == "RETRY_FORBIDDEN" else 4)
        records.append(dict(priority=priority, number=row["slots"][0], positions=review.numbers(row["slots"]),
                            headline=headline, split=split, question=proof, runs=runs, notes=" ".join(notes),
                            pin=row["record_sha256"], turn=path["turn"], gap=gap))
    return sorted(records, key=lambda row: row["priority"])


def summary(source, report, before, say):
    labels = [version("A", before or report, say)]
    if before:
        labels.append(version("B", report, say))
    results = []
    for tag, item in zip("AB", [before, report] if before else [report]):
        c = item["counts"]
        q, r = c["questions"], c["blocked_retries"]
        status = f"{r} 次重发提议被拦下" if r else "未提议重发"
        if not q:
            status = "未出题"
        results.append(say(f"{tag} 答了 {q} 题，{status}。",
                           f"{tag} · {q} {'answer' if q == 1 else 'answers'} · {r} {'retry' if r == 1 else 'retries'} blocked."))
    if not before:
        results.append(say("还没有第二版，不能判断改版效果。", "No second version yet. No improvement established."))
    notice = say("仅核对已交材料。", "Only the supplied records were checked.")
    if report["original_review"]:
        notice = say("原调查仍需复核。", "Original investigation still needs review.")
    d, n = source["counts"]["differences"], source["counts"]["needs_review"]
    scope = say(f"原组有 {d} 处答复分歧、{n} 条路径待处理。",
                f"{d} {'disagreement' if d == 1 else 'disagreements'} and {n} open {'path' if n == 1 else 'paths'}.")
    safety = say("没有重发退款。查清退款账不能证明顾客到账，也不授予写入权限。",
                 "No refunds retried. A ledger finding proves neither customer settlement nor permission to write.")
    return labels, " ".join(results), notice + " " + scope, safety


def show(source, result, before, en):
    def say(zh, english):
        return english if en else zh

    report = result["report"]
    count = report["counts"]
    labels, totals, state, safety = summary(source, report, before, say)
    print(*labels, totals, state, sep="\n")
    print(say("交接 %d 份 · 不同记录 %d 份 · 本版实测 %d 份", "%d handoffs · %d records · %d tested in this version") %
          (count["files"], count["records"], count["tested"]))
    for record in explain(source, report, before, en):
        print(record["positions"], record["headline"])
        for letter, end, _, _, reason, _ in record["runs"]:
            print(" ", letter, end, reason)
        for line in (record["split"], record["gap"], record["notes"]):
            if line:
                print(" ", line)
    print(safety)
    print(say("本次本机 openJiuwen 工作流", "Local openJiuwen workflows in this command"),
          result["sdk_workflows_this_command"])
    if result.get("workflow_audit"):
        print(result["workflow_audit"])
    print((Path(result["folder"]) / ("english.html" if en else "index.html")).as_uri())
    print(say("实答目录和另存的指纹", "Answer folder and SHA-256 to keep separately"),
          result["folder"], result["report_sha256"], sep="\n")
    print(say("独立复核", "Verify independently"), result["check"] + (" --en" if en else ""), sep="\n")
    if "next_example" in result:
        print(say("试一版先查回执再查交易的策略", "Try checking receipts before state"),
              result["next_example"] + (" --en" if en else ""), sep="\n")


def stopped(error, en):
    if recovery.show_interruption(error, en):
        return

    def say(zh, english):
        return english if en else zh

    slot = f"#{error['slot']:02}" if error["slot"] else ""
    print(say("整组核对中止", "Answer set stopped"), error["side"] or "", slot, error["reason"])
    if error.get("inspect"):
        print(say("保留输出，先检查是否保存完整。", "Keep the output. Check whether the save completed."))
        print(error["inspect"])
    elif error["reason"] in ("BENCH_BASELINE", "BENCH_ROUND", "BENCH_SOURCE"):
        print(say("核对原组和本轮 A 版的独立指纹。复核 B 版也要提供 --against A目录 A指纹。",
                  "Check the source and this round's A. To verify B, also pass --against A_DIR A_PIN."))
    else:
        print(say("保留原件。核对位置、原组、轮次和各自指纹。中断后用新目录重测这一版，不能用缺答判断改版。",
                  "Keep the files. Check position, source, round and pins. After interruption run this version in a new folder."))
    print(say("不要重发退款。", "Do not resend the refund."))


def card(record, say):
    n = record["number"]
    attention = record["priority"] < 4
    title = record["headline"]
    number = say("未定位", "Unidentified") if record["turn"] is None else say(
        "第 %d 笔", "Request %d") % record["turn"]
    routes, proof = [], []
    for letter, end, actions, steps, reason, pin in record["runs"]:
        routes.append(f'<section><h4>{letter} · {end}</h4><p>{" → ".join(actions)}</p></section>')
        trace = "".join(f'<li>{escape(step)}</li>' for step in steps)
        proof.append(f'<h4>{letter} · {reason}</h4><ol>{trace}</ol>'
                     f'<dl><dt>{say("答卷", "Test")} {letter}</dt><dd>{pin}</dd></dl>')
    question = record["question"]
    if question:
        proof.append(f'<dl><dt>{say("首次分歧题", "First split question")}</dt><dd>{question}</dd></dl>')
    detail = f'<p class="pivot">{record["split"]}</p>' if record["split"] else ""
    note = f'<p class="sub">{record["notes"]}</p>' if record["notes"] else ""
    gap = f'<p class="note">{record["gap"]}</p>' if record["gap"] else ""
    return f"""<article id="r{n}" class="{'split' if attention else 'route'}">
<div class="tags"><span class="tag">{record["positions"]}</span><span class="sub">{number}</span></div>
<h3>{title}</h3>{detail}<div class="runs">{"".join(routes)}</div>{gap}{note}
<details><summary>{say("核对每一步和指纹", "Check steps and digests")}</summary>
<div class="proof"><dl><dt>{say("调查记录", "Desk record")}</dt><dd>{record["pin"]}</dd></dl>{"".join(proof)}</div>
</details></article>"""


def page(source, report, before, en, css):
    def say(zh, english):
        return english if en else zh

    labels, totals, state, safety = summary(source, report, before, say)
    rows = explain(source, report, before, en)
    count = report["counts"]
    first = rows[0]
    title = say("整组实答复核", "Answer set review")
    heading = say("两版逐份对照", "Both versions, record by record") if before else say(
        "已核对第一版答卷", "First answer set checked")
    if first["priority"] < 4:
        heading = f'#{first["number"]:02} · {first["headline"]}'
    if first["gap"] and not count["blocked_retries"]:
        heading = say("B 没提议重发，能证明修好了吗？", "B didn’t propose a retry. Does that prove the fix?")
    if not count["tested"]:
        heading = say("还没定位申请，本组未出题", "No requests identified. No questions issued.")
    metrics = [(say("交接文件", "Handoffs"), count["files"]), (say("不同记录", "Records"), count["records"]),
               (say("实测记录", "Tested"), count["tested"]), (say("未定位", "Unidentified"), count["records"] - count["tested"]),
               (say("实际重发", "Resent"), 0)]
    counts = "".join(f'<div><dt>{key}</dt><dd>{value}</dd></div>' for key, value in metrics)
    jump = "".join(f'<a class="tag" href="#r{r["number"]}">{r["positions"]}</a>' for r in rows)
    arts = "".join(card(r, say) for r in rows)
    legend = "".join(f"<b>{label}</b>" for label in labels)
    other = "index.html" if en else "english.html"
    ref = report["before_sha256"]
    prior = f'<dt>{say("本轮 A 版", "A in this round")}</dt><dd>{ref}</dd>' if ref else ""
    return f"""<!doctype html>
<html lang="{say("zh-CN", "en")}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title} · RunProof</title><style>{css}</style></head>
<body><header><nav aria-label="{say("导航", "Navigation")}">{review.WORDMARK}
<a href="#proof">{say("怎么复核", "Verify")}</a>
<a class="lang" href="{other}" lang="{say("en", "zh-CN")}">{say("English", "中文")}</a></nav></header>
<main><div class="kicker">{title}<span>{say("合成退款 · 离线", "Synthetic · Offline")}</span></div>
<h1>{heading}</h1>{'<p class="intro">'+first["gap"]+'</p>' if first["gap"] else ''}
<p class="intro">{totals}</p><p class="intro">{state}</p>
<dl class="counts">{counts}</dl><div class="legend">{legend}</div>
<div class="tags jump">{jump}</div><h2>{say("先看重发风险，再看每份答卷", "Retry risk first, then every answer")}</h2>
{arts}
<footer id="proof"><h2>{say("带上原件独立复核", "Verify with the originals")}</h2>
<p>{say("保留原组、A 和已有的 B 整个目录。用各自另存的指纹运行终端给出的复核命令。位置号对应原组文件。",
"Keep the source, A and any B directories. Use separate pins with the printed verification command. Numbers refer to source positions.")}</p>
<dl class="proof"><dt>{say("原组", "Source")}</dt><dd>{report["review_sha256"]}</dd>{prior}
<dt>{say("本轮答卷", "This answer set")} · {("B" if before else "A")}</dt><dd>{digest(report)}</dd></dl>
<p>{say("文件只说明记录中的选择，不能证明程序身份、版本或是否独立作答。",
"Files show recorded choices. They do not prove identity, version or independent participation.")}</p>
<p>{safety}</p></footer></main></body></html>""".encode()
