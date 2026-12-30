"""Compare offline policies on verified synthetic desk handoffs. No new model requests."""
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import refund_desk_handoff as handoff, refund_transfer as transfer
from demo.refund_desk_recovery import clue_label
from integrations.openjiuwen.inquiry import desk_question as single, desk_range, refund_desk
from integrations.openjiuwen.inquiry import one_question_study as study, question_range_study as ranges
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def verified_groups(entries, progress, exercise):
    groups = []
    for entry in entries:
        progress["stage"] = "transfer"
        packet = handoff.read(entry)
        with TemporaryDirectory(prefix=".study-", dir=transfer.output_folder(None).parent) as name:
            scratch = Path(name)
            case, check = handoff.rebuild(packet, scratch, scratch / "checked", progress)
            progress["stage"] = "replay"
            refund_desk.verify(case, packet["record"])
            need(not any(g["size"] == len(case.rows) for g in groups), "REPEATED_SIZE")
            groups.append(exercise(case))
            check()
    for entry in entries:
        handoff.unchanged(entry)
    return groups


def compare(entries, progress, *, question_range=False):
    load = desk_range.observations if question_range else single.recording
    experiment = ranges if question_range else study
    saved = load()
    groups = verified_groups(entries, progress, lambda case: experiment.exercise(case, saved))
    need(load() == saved, "QUESTION_CHANGED")
    report = experiment.report(groups, saved)
    return {"status": "QUESTION_STUDY_CHECKED", "handoffs": [p for _, p in entries], "report": report,
            "report_sha256": digest(report), "new_refund_attempts": 0, "provider_requests": 0, "writes_authorized": False}


def show(result, en):
    report = result["report"]
    count = report["messages"]
    targets = sum(report["sizes"])
    print(f"{count} recorded notes × {targets} requests. No new model requests or refunds." if en else
          f"{count} 条留言的既有答卷，每条配 {targets} 笔申请。没有新调用模型或新发起退款。")
    print("First ticket only. These are reused synthetic conditions, not an estimate of real accuracy." if en else
          "这里只看能否取对第一份工单。多次复用相同的合成题，不能推算真实准确率。")
    names = ["Table only", "Keywords", "Recorded", "Declared"] if en else ["只看候选表", "按词判断", "模型记录", "本人明示"]
    for name, key in zip(names, study.MODES, strict=True):
        row = report["totals"][key]
        fmt = ("{matched}/{conditions} matched, {questions} questions, {unanswered} unanswered, "
               "{wrong} wrong reads, {withheld} unresolved") if en else (
            "取对 {matched}/{conditions}，提问 {questions}，答不了或拒答 {unanswered}，取错 {wrong}，未解决 {withheld}")
        print(name, "·", fmt.format(**row))
    for index in report["totals"]["recorded"]["misread"]:
        note = report["notes"][index - 1]
        print(f"#{index}", note["note"])
        if note["advice"]:
            print("Quoted" if en else "模型引文", "·", note["advice"]["quote"])
    print("Substituted files withheld. Ticket matches alone cannot prove a refund." if en else
          "调换原件的对照均已拦住。取对工单仍不能证明退款已到账。")
    print("Report SHA-256" if en else "报告 SHA-256", result["report_sha256"])


def show_range_differences(report, say):
    different = [row for row in report["alternatives"]["by_set"] if row["adaptive"] != row["best_fixed"]]
    if not different:
        print(say("在每种许可范围内，按表选问和最佳固定问法取对的件数相同。",
                  "The table-based choice and the best fixed question matched the same number for every permission set."))
    for row in different:
        allowed = row["allowed"]
        scope = " / ".join(clue_label(field, say) for field in allowed)
        fixed, adaptive = row["best_fixed"], row["adaptive"]
        print(say(f"{scope} · 最佳固定问法取对 {fixed} 份，按表选问取对 {adaptive} 份。",
                  f"{scope} · Best fixed matched {fixed}. Table-based choice matched {adaptive}."))
        for group in report["groups"]:
            decisions = [item["declared"] for item in group["controls"] if item["allowed"] == allowed]
            fields = dict.fromkeys(item["asked"] for item in decisions if item["asked"] is not None)
            asked = " / ".join(clue_label(field, say) for field in fields)
            question = say(f"问{asked}", f"Asked about {asked}") if asked else say("未提问", "No question asked")
            hits = sum(item["status"] == "MATCH" for item in decisions)
            size = group["size"]
            print(say(f"  {size} 笔申请 · {question}，取对 {hits} 份。",
                      f"  {size} requests · {question}. Matched {hits}."))


def show_ranges(result, en):
    def say(zh, english):
        return english if en else zh

    report = result["report"]
    base = report["alternatives"]
    known, allowed = base["existing"], base["declared"]
    print(say("同名文件 · 最多问一次，先看全部 8 种可答范围", "Same file names · one reply across all 8 permission sets"))
    print(say(f"共 {base['conditions']} 个条件。只看表取对 {known['matched']} 份，其中有 {known['unanswered']} 次提问答不了。",
              f"{base['conditions']} conditions. Table only matched {known['matched']} files. "
              f"{known['unanswered']} questions went unanswered."))
    print(say(f"取首个可答项找到 {base['first']} 份。按范围选固定项，事后最好 {base['best_fixed']} 份。",
              f"First permitted field matched {base['first']}. Best fixed field per set in hindsight matched "
              f"{base['best_fixed']}."))
    print(say(f"按当前表在允许范围里选，提问 {allowed['questions']} 次，答不了 {allowed['unanswered']} 次，"
              f"取对 {allowed['matched']} 份。熟悉表格的人手选同一项也能做到。",
              f"Adaptive choice within scope asked {allowed['questions']} times. {allowed['unanswered']} unanswered. "
              f"Matched {allowed['matched']}. Manually choosing the same fields works equally well."))
    show_range_differences(report, say)
    print()
    count, targets = report["messages"], sum(report["sizes"])
    print(say(f"{count} 条合成留言（{count//2} 对中英译文）各配 {targets} 笔申请。只比取首份工单，不能推算真实准确率。",
              f"{count} notes ({count//2} translation pairs) × {targets} reused requests. "
              "First tickets only. No population accuracy estimate."))
    names = ["Table only", "One keyword field", "All keyword fields", "Confirmed set"] if en else [
        "只看表", "按词选一项", "按词选多项", "本人确认范围"]
    for label, mode in zip(names, ranges.MODES, strict=True):
        row = report["totals"][mode]
        details = say("取对 {matched}/{conditions}，问 {questions} 次，答不了 {unanswered} 次，开件 {reads} 份，未解决 {withheld}",
                      "{matched}/{conditions} matched, {questions} questions, {unanswered} unanswered, "
                      "{reads} opened, {withheld} unresolved")
        if mode != "existing":
            details += say("。留言判对 {exact} 条，超范围 {extra} 条，漏项 {missing} 条",
                           ". Exact on {exact} notes, extra fields on {extra}, omissions on {missing}")
        print(label, "·", details.format(**row))
    stopped = report["recorded"]
    print(say("超范围的建议整项拒绝。超范围和漏项可能出现在同一条。换过内容的原件已拦住。",
              "Reject the whole suggestion on excess. Extra and missing fields can overlap. Substitutes withheld."))
    print(say("模型采集中断，整批不评分。前 {settled} 条有用量，逐字引文通过 {literal_quotes} 条。"
              "第 4 条费用未知，余下 {unsent} 条未发。",
              "No model score. Usage known for {settled} replies, {literal_quotes} valid quoted proposal. "
              "Cost of request 4 unknown. {unsent} unsent.").format(**stopped))
    print(say("本次离线复算未调用模型，未发起退款。报告 SHA-256", "No new model requests or refunds. Report SHA-256"),
          result["report_sha256"])


def run(args, progress):
    entries = [(args.file, args.pin)]
    if args.also:
        entries.append(tuple(args.also))
    if args.retest or args.statements:
        if args.statements:
            from demo import refund_reply_study as experiment
            status = "STATEMENT_STUDY_CHECKED"
        else:
            from demo import refund_retest_study as experiment
            status = "RETEST_STUDY_CHECKED"
        report = experiment.report(verified_groups(entries, progress, experiment.exercise))
        result = {"status": status, "handoffs": [p for _, p in entries], "report": report,
                  "report_sha256": digest(report), "new_refund_attempts": 0, "provider_requests": 0,
                  "writes_authorized": False}
        display = experiment.show
    else:
        result = compare(entries, progress, question_range=args.question_range)
        display = show_ranges if args.question_range else show
    if args.json:
        print(canonical(result).decode())
    else:
        display(result, args.en)
    return 0
