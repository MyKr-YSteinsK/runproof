"""One current suggestion and clearly labelled comparisons, in the terminal and the portable page."""
from pathlib import Path

from demo import refund_desk_lab_view, refund_desk_pickup_view as pickup, refund_desk_recovery as recovery
from demo.refund_desk_review_view import numbers
from integrations.openjiuwen.inquiry.sources import digest

WORDS = {**pickup.WORDS,
         "MATCHED": ("交回登记原件", "Matching original returned"),
         "NO_SELECTION": ("未选件", "No file selected"),
         "UNCONFIRMED": ("只见选件，取件经过待核", "Selection only. Access unknown"),
         "CHECK_HOLDER": ("请保管人先核对记录，勿重复取件。", "Check the holder log first. Do not collect again."),
         "TIE": ("多笔只差一件，无法唯一推荐", "Several need one file. No unique choice"),
         "NO_CANDIDATE": ("没有可直接推荐的补件", "No eligible file to suggest")}

STOPS = {
    "JOIN_COUNT": ("请用 --join 分别给出 2 至 12 份补件目录和独立指纹。",
                   "Use --join for each of 2 to 12 pickup folders and their independent digests."),
    "JOIN_PARENT": ("原清单不同，请分批核对。", "Different original shifts. Review separately."),
    "JOIN_PICKUP": ("请给出单份补件报告目录。", "Use a single pickup report folder for each input."),
    "JOIN_READ_ONLY": ("合并时不能指定、取件或追加文件。", "No selection, pickup or extra handoff during reconciliation."),
    "JOIN_REPORT": ("合并结论无法复现。", "Cannot reproduce the combined finding."),
    "JOIN_ORDER": ("补件报告清单有重复或顺序不符。", "Duplicate or out-of-order report in the bundle."),
}


def effect(part, en):
    """Describe the changed evidence for this request, even if the global recommendation is unchanged."""
    impact = part["impact"]
    if not impact:
        return ("这份报告没有选定文件。", "This report selected no file.")[en]
    left, right = impact["without"], impact["with"]

    def describe(state):
        if state["merchant"] != "UNKNOWN":
            return WORDS[state["merchant"]][en]
        if state["reason"] == "CHECK_HOLDER":
            return ("先核对保管记录", "Check the holder log first")[en]
        if state["missing"]:
            files = {"events": ("事件文件", "event log"), "ticket": ("工单", "ticket")}
            names = ("和", " and ")[en].join(files[k][en] for k in state["missing"])
            return ("缺", "Missing ")[en] + names
        if "STATE" in state["tasks"]:
            return ("交易状态读不到", "State unavailable")[en]
        if "RECEIPTS" in state["tasks"]:
            return ("回执列表读不到", "Receipt list unavailable")[en]
        return WORDS["UNKNOWN"][en]

    a, b = describe(left), describe(right)
    if a != b:
        return ("漏看时显示「%s」，看全后显示「%s」。",
                "Without this report you see “%s”. With all reports you see “%s”.")[en] % (a, b)
    if "WAITING" in left["tasks"] and "WAITING" not in right["tasks"]:
        return ("商家结果不变。漏看时，原调查还有问题待答。",
                "Same merchant outcome. An original question remains open without this report.")[en]
    if "DIFFERENCE" not in left["tasks"] and "DIFFERENCE" in right["tasks"]:
        return ("漏看会掩盖同一问题的不同答复。", "Omitting this report hides a disagreement.")[en]
    return ("两种情况下都显示「%s」。", "Both views show “%s”.")[en] % a


def page(before, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    model = {"before": before, "report": report, "report_sha256": digest(report), "words": WORDS,
             "effects": [[effect(p, False), effect(p, True)] for p in report["receipts"]]}
    style = "\n".join(asset(key + ".css") for key in ("lab", "shift", "join"))
    script = asset("lab_proof.js") + f'\nconst joinDigest = "{digest(model)}";\n' + asset("join.js")
    return refund_desk_lab_view.document("合并交接", "join", style, script, model)


def stopped(result, en):
    if n := result.get("join_number"):
        print(("Check contribution %02d. Do not rely on a partial result." if en else
               "请检查第 %02d 份报告。不要采信部分结果。") % n)
    if explanation := STOPS.get(result["reason"]):
        print(explanation[en])


def next_receipt(result, en):
    pair = Path(result["folder"]), result["report_sha256"]
    print(("For a later handoff, replace HANDOFF and SHA256 with the file and independent digest." if en else
           "收到后续完整交接时，将 HANDOFF 和 SHA256 换成文件路径和单独保留的指纹。"))
    print(recovery.desk_command(recovery.WALK + "desk-shift --next " + recovery.identity(pair)
                                + " --received HANDOFF SHA256", en))
    print("Verify this folder" if en else "复核本次目录")


def show(result, en):
    def say(zh, english):
        return english if en else zh

    def request(item):
        if not item["turn"]:
            return say("原登记", "Original intake")
        return say("申请 %02d", "Request %02d") % item["turn"] + " · " + item["request"] + " · " + item["case_sha256"][:10]

    def describe(title, data):
        counts = data["priority"]["input"]
        question = data["suggestion"]
        decision = (request(question) + " · " + WORDS[question["owner"]][en]
                    + say(" · 第 %d 步", " · Step %d") % question["step"] if question else
                    WORDS[data["priority"]["proposal"]][en])
        print(title, "·", decision)
        print(" ", say("商家待查 %d · 异常待追 %d · 同问不同答 %d · 取件待核 %d",
                       "Unresolved %d · Trace %d · Divergent answers %d · Held %d")
              % (data["unresolved"], data["trace"], data["differences"], data["held"]),
              say("· 候选中差一件 %d / 差两件 %d", "· Eligible with one missing %d / two missing %d")
              % (counts["one"], counts["two"]))

    report = result["report"]
    if result["status"] == "JOIN_SAVED":
        print(say("合并交接 · 已逐份检查", "Reconciled shift · Submissions checked"), result["submitted"])
    else:
        print(say("已独立复核合并交接", "Combined shift independently checked"))
    print(say("不同报告", "Distinct reports"), len(report["receipts"]),
          say("· 调查经过", "· Histories"), report["histories"])
    describe(say("本次 Agent 建议", "Current agent suggestion"), report["outlook"])
    if "suggestion_check" in result:
        print(say("只读复查建议依据", "Read-only check of suggested file"), numbers([report["suggested_slot"]]))
        print(recovery.desk_command(result["suggestion_check"], en))
    if stop := report["interrupted"]:
        print(say("原程序未答，仍保留", "Original unanswered question retained"), numbers(stop["slots"]),
              say("第 %d 步", "Step %d") % stop["step"])
    for group, option in zip(report["queue"], report["options"], strict=True):
        print(request(group), numbers(group["slots"]), WORDS[group["merchant"] or group["state"]][en])
        if option["reason"] in ("CHECK_HOLDER", "MULTIPLE_PATHS", "NO_OPEN_QUESTION"):
            print(" ", WORDS[option["reason"]][en])
        for task in group["tasks"]:
            print(" ", numbers(task["slots"]), WORDS[task["owner"]][en], WORDS[task["code"]][en])
    print(say("以下为对照，不改变建议", "Comparisons only. The current suggestion stays in effect."))
    describe(say("原清单", "Original shift"), report["original"])
    for i, (part, data) in enumerate(zip(report["receipts"], report["without"], strict=True), 1):
        print(say("报告 %02d", "Report %02d") % i, part["report_sha256"][:12],
              request(part) if part["turn"] else "", WORDS[part["kind"]][en])
        print(" ", effect(part, en))
        if part["slot"]:
            print(" ", numbers([part["slot"]]), say("答复了原问题", "Answered original") + " " +
                  numbers(part["answered_slots"]) if part["answered_slots"] else
                  say("未补答原问题", "No original question answered"))
        describe(say("若漏看报告 %02d", "Without report %02d") % i, data)
    print(say("本机 openJiuwen 固定策略调度 1 次。", "One scripted local openJiuwen dispatch.")
          if result["sdk_this_command"] else say("本次未运行 SDK。", "No SDK on this command."))
    print(say("合成材料。未取件，未重发。不能确认顾客到账或此前取件经过。请将指纹与目录分开保存。",
              "Synthetic. No pickup or retry. Customer settlement and prior access unverified. Pin separately."))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    next_receipt(result, en)
    print(recovery.desk_command(result["check"], en))
