"""Compare the next step with a later observation without treating either as an instruction to write."""
from pathlib import Path

from demo import refund_desk_follow_view as follow, refund_desk_lab_view as lab, refund_desk_note as note
from demo import refund_desk_pickup_view as pickup, refund_desk_recovery as recovery
from demo.refund_desk_review_view import numbers
from integrations.openjiuwen.inquiry import desk_branches as rules, refund_consult as consult
from integrations.openjiuwen.inquiry.sources import digest

ACTIONS = {
    "state": ("开始查交易状态", "Start checking the transaction"),
    "ask_initiator": ("等发起人交原工单", "Wait for the initiator's ticket"),
    "ask_operator": ("等维护者交事件文件", "Wait for the operator's event file"),
    "hold": ("停止追问，转人工", "Stop asking and escalate"),
}
WORDS = {**pickup.WORDS, **ACTIONS,
         "TIE": ("多笔都只差一件，保留并列", "Several requests lack one original and remain tied"),
         "ELIGIBLE": ("可比较", "Open"),
         "ticket": ("工单", "Ticket"), "events": ("事件文件", "Event file")}


def page(report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    results = [v for row in report["practice"] or [] for v in row.values()]
    if report["received"] and report["received"]["comparison"]:
        results.append(report["received"]["comparison"])
    details = {r["record_sha256"]: [[note.describe(e, en) for en in (0, 1)] for e in r["trail"]] for r in results}
    model = {"report": report, "report_sha256": digest(report), "words": WORDS, "answers": follow.ANSWERS,
             "details": details, "limit": consult.MAX_ASKS}
    style = "\n".join(asset(key + ".css") for key in ("lab", "shift", "choices"))
    script = asset("lab_proof.js") + f'\nconst choicesDigest = "{digest(model)}";\n' + asset("choices.js")
    return lab.document("交件前后", "choices", style, script, model)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    def word(key):
        return WORDS[key][en]

    report = result["report"]
    plan, arrival = report["forecast"], report["received"]
    print(say("交件前能判断什么", "Before a reply"), "·", word(plan["priority"]["proposal"]))
    if result["new_refund_attempts"]:
        print(say("本次新建三笔合成退款。", "Three new synthetic refunds in this exercise."))
    if report["interrupted"]:
        print(say("上一班中断，保留原进度。", "Earlier interruption preserved."))
    if plan["suggested"]:
        print(say("建议先核对", "Suggested file"), numbers([plan["suggested"]]))
    for row in plan["options"]:
        group, q = row["group"], row["question"]
        label = (say("申请 %02d", "Request %02d") % group["turn"]) if group["turn"] else say("登记", "Intake")
        print(label, numbers(q["slots"] if q else group["slots"]), group["case_sha256"][:10])
        if not q:
            print(" ", word(row["reason"]), word(group["merchant"]))
        else:
            call = plan["calls"][row["plan"]]
            left = call["input"][consult.ROLES[q["owner"]]]
            print(" ", say("仍缺", "Missing"), " + ".join(map(word, q["missing"])))
            print(" ", word(q["owner"]), say(" · 第 %d 步 · 已答 %d 次 · 本次询问 %d/%d",
                                           " · Step %d · %d answered · Ask %d/%d")
                  % (q["step"], consult.MAX_ASKS - left, consult.MAX_ASKS - left + 1, consult.MAX_ASKS))
            for kind in rules.OUTCOMES:
                print(" ", follow.ANSWERS[kind][en], "→", word(call["proposal"][kind]))
        for task in group["tasks"]:
            if task["code"] != "WAITING":
                print(" ", word(task["code"]))
    print(say("没收到答复就保留原问。能查账不代表已经入账。", "No reply keeps the question open. A check is not a posting."))
    if report["practice"]:
        print(say("练习页可切换每笔的四种模拟答复。没有向保管人取件。",
                  "Try four simulated replies per request on the exercise page. No archive access."))
    if arrival:
        info, actual = arrival["arrival"], arrival["comparison"]
        print(say("收到交接", "Received handoff"), word(info["relation"]))
        if actual:
            group = plan["options"][actual["index"]]["group"]
            print(say("原问", "Original question"), group["request"], follow.ANSWERS[actual["kind"]][en])
            print(say("当时预计", "Expected"), word(actual["expected"]), say("紧接着做了", "Observed next"), word(actual["actual"]))
            if actual["later_deliveries"]:
                print(say("之后另有答复", "Later replies"), actual["later_deliveries"])
            for step in actual["trail"]:
                print(" ", step["step"], note.describe(step, en))
        else:
            print(say("未答复本次可比较的原问，不计为预测命中。", "No eligible question answered. No comparison credited."))
        joined, = (g for g in info["queue"] if info["slot"] in g["slots"])
        print(word(joined["merchant"]))
        for task in joined["tasks"]:
            print(" ", word(task["code"]))
    if sdk := result["sdk_this_command"]:
        print("openJiuwen", say("离线固定策略调度", "offline scripted dispatches"), sdk["calls"])
    print(say("合成调查，不证明顾客到账。没有取件或重发许可。", "Synthetic only. No customer settlement proof, pickup or retry authority."))
    print(say("查看", "Open"), Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("推演指纹", "Forecast SHA-256"), report["forecast_sha256"])
    print(say("报告指纹", "Report SHA-256"), result["report_sha256"])
    for key in ("check", "before_check", "after_check", "compare"):
        if key in result:
            if key == "compare":
                print(say("已有交接时替换文件和指纹。", "Replace HANDOFF and SHA256 with an existing file and trusted digest."))
            print(recovery.desk_command(result[key], en))
