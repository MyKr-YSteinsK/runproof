"""One-file choices and their limits, shared by the terminal and the self-contained page."""
from pathlib import Path

from demo import refund_desk_holder_view as private, refund_desk_lab_view
from demo import refund_desk_recovery as recovery, refund_desk_shift_view as shift
from integrations.openjiuwen.inquiry.sources import digest

CHOICES = {
    "LAST_FILE": ("有一笔只差最后一件", "One request is a single file away"),
    "TIE": ("多笔只差一件，请指定当前文件", "Several requests need one file. Choose a current file"),
    "PARTIAL_ONLY": ("一次补件还不够查账", "One file cannot unlock a ledger check"),
    "NO_CANDIDATE": ("没有可以补件的当前问题", "No open request is eligible"),
    "MULTIPLE_PATHS": ("有多条不同进度，先核对每条经过。", "Several paths remain. Reconcile them first."),
    "NO_OPEN_QUESTION": ("没有可直接补件的问题，先核对原进度。", "No direct pickup. Inspect the original path."),
}
ARRIVALS = {
    "COPY": ("重复交件，原结论不变", "Duplicate. No change to the finding"),
    "SAME_HISTORY": ("相同经过，未增加新依据", "Same history. No additional evidence"),
    "EARLIER": ("更早的进度，保留已有后续", "Earlier progress. Keep later evidence"),
    "CONTINUATION": ("同一调查的后续", "Continuation of the same investigation"),
    "BRANCH": ("同一调查的另一条路径", "Another path in the same investigation"),
    "SEPARATE": ("同一申请的独立调查", "Separate investigation of the same request"),
}
WORDS = {**shift.LEDGER, **shift.TASKS, **shift.OWNERS, **shift.STATES, **CHOICES, **ARRIVALS}


def page(before, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    model = {"before": before, "report": report, "report_sha256": digest(report), "words": WORDS}
    style = "\n".join(asset(key + ".css") for key in ("lab", "shift", "pickup"))
    script = asset("lab_proof.js") + f'\nconst pickupDigest = "{digest(model)}";\n' + asset("pickup.js")
    return refund_desk_lab_view.document("单次补件", "pickup", style, script, model)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    report = result["report"]
    choice, after = report["choice"], report["after"]
    arrival = report.get("arrival")
    review = result.get("holder_review")
    if review:
        private.review(review, WORDS[review["owner"]][en], en)
    elif arrival:
        print(say("收到完整交接", "Received handoff"), "·", ARRIVALS[arrival["relation"]][en])
    else:
        print(say("单次补件", "One original"), "·", CHOICES[choice["priority"]["proposal"]][en])
    if result["new_refund_attempts"]:
        print(say("已新建三笔合成退款。", "Created three synthetic refunds."))
    if choice["suggested"] and not (arrival or review):
        print(say("Agent 建议", "Agent suggestion"), f'#{choice["suggested"]:02}')
    if choice["explicit"] and not review:
        print(say("本次明确指定", "Explicit choice"), f'#{choice["explicit"]:02}')
    for row in ([] if arrival or review else choice["options"]):
        if question := row["question"]:
            print(shift.view.numbers(question["slots"]), WORDS[question["owner"]][en],
                  say("仍缺", "Missing"), len(question["missing"]))
    if access := result["holder_this_command"]:
        log = access["collection"]
        print(say("样例建档读取", "Sample setup reads"), access["archive"]["setup_reads"],
              say("登记读取", "Index reads"), log["metadata_reads"],
              say("尝试打开", "Open attempts"), log["attempts"], say("完整读回", "Complete reads"), log["reads"])
        if log["reason"] != "MATCH":
            print(private.FINDING[log["reason"]][en], say("已停手，先核对保管记录。", "Stopped. Check the holder log first."))
        print(say("另存保管记录，勿交出", "Keep private holder log separately"), access["folder"])
    elif not review:
        print(say("本次未从保管目录取件。", "No archive pickup on this command."))
        if result["status"] == "PICKUP_CHECKED" and not arrival and choice["selected"]:
            print(say("单看报告无法核实此前取件经过。保管人可另用 --holder-log 和独立指纹核对。",
                      "This report alone cannot verify earlier access. Holders can add --holder-log with an independent digest."))
    if arrival:
        group, = [g for g in arrival["queue"] if arrival["slot"] in g["slots"]]
        print(say("归入原申请", "Matched original request"), shift.view.numbers(arrival["before_slots"]),
              shift.LEDGER[group["merchant"]][en])
        if arrival["support_steps"]:
            print(say("来件的商家依据在第几步", "Ledger evidence in received file at step"), *arrival["support_steps"])
        if arrival["answered_slots"]:
            print(say("补答原调查的问题", "Answered a pending file question in"),
                  shift.view.numbers(arrival["answered_slots"]))
        else:
            print(say("未补答原调查的问题。", "No original file question answered."))
        for task in group["tasks"]:
            print(WORDS[task["owner"]][en], WORDS[task["code"]][en])
        print(recovery.desk_command(result["after_check"], en))
    elif after:
        print(say("相符原件已交回", "Matching original in handoff"), f'#{choice["selected"]["slot"]:02}',
              WORDS[after["merchant"]][en])
        for task in after["tasks"]:
            print(WORDS[task["owner"]][en], WORDS[task["code"]][en])
        print(recovery.desk_command(result["after_check"], en))
    else:
        print(say("未附新进度，保留原调查。", "No new record. Keep the original investigation."))
    print(say("商家交易待查", "Unresolved merchant outcomes"), result["before_counts"]["unresolved"],
          "→", report["unresolved"], say("仍须跟进", "Follow up"), report["follow_requests"])
    if audit := result["sdk_this_command"]:
        print(say("本机 openJiuwen 固定策略，工具调用", "Scripted local openJiuwen tool calls"), audit["calls"])
    else:
        print(say("本次未运行 SDK。", "No SDK on this command."))
    print(say("合成材料。不能确认顾客到账或据此重发。整套目录仅交可信接收人，另存指纹。",
              "Synthetic. No proof of customer settlement or permission to retry. Keep the folder private and pin separately."))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(recovery.desk_command(result["check"], en))
    if access:
        print(say("保管人私存结果指纹", "Privately save the holder result digest"), access["result_sha256"])
        print(say("仅供保管人复核，勿转发下条命令。", "Private holder check. Do not forward the next command."))
        print(recovery.desk_command(access["check"], en))
    if "practice" in result:
        print(say("用同批合成材料另建练习归档，最多取一件", "Same batch, separate sample deposit, at most one pickup"))
        print(recovery.desk_command(result["practice"], en))
