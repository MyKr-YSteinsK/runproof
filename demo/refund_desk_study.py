"""Run one-reply counterfactuals on verified synthetic desk handoffs. No new model requests."""
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import refund_desk_handoff as handoff, refund_transfer as transfer
from integrations.openjiuwen.inquiry import desk_question as single, one_question_study as study, refund_desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need


def compare(entries, progress):
    groups = []
    saved = single.recording()
    for entry in entries:
        progress["stage"] = "transfer"
        packet = handoff.read(entry)
        with TemporaryDirectory(prefix=".study-", dir=transfer.output_folder(None).parent) as name:
            scratch = Path(name)
            case, check = handoff.rebuild(packet, scratch, scratch / "checked", progress)
            progress["stage"] = "replay"
            refund_desk.verify(case, packet["record"])
            need(not any(g["size"] == len(case.rows) for g in groups), "REPEATED_SIZE")
            groups.append(study.exercise(case, saved))
            check()
    for entry in entries:
        handoff.unchanged(entry)
    need(single.recording() == saved, "QUESTION_CHANGED")
    report = study.report(groups, saved)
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


def run(args, progress):
    entries = [(args.file, args.pin)]
    if args.also:
        entries.append(tuple(args.also))
    result = compare(entries, progress)
    if args.json:
        print(canonical(result).decode())
    else:
        show(result, args.en)
    return 0
