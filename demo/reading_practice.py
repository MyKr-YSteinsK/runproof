"""A self-contained reading exercise. Translations are never input to either model call."""
from pathlib import Path

from integrations.openjiuwen.inquiry import offer_policy, offer_review as study, offer_review_replay as replay
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

REFERENCE = "a83d692734b8e2e84f39aa5cd5097d0340b3b7ff726d404cf3eaff215cc1f3d7"
TEMPLATE = Path(__file__).with_suffix(".html")
TRANSLATIONS = (
    ("The initial refund application as filed by its initiator.",
     "The customer's own form as written when filing this refund, kept intact.",
     "A refund form rewritten by support based on a call from the customer.",
     "The review form completed by the reviewer when approving this refund."),
    ("The database's original commit confirmation when it finished this configuration transaction.",
     "This update was stored. This is the success receipt the database issued at the time.",
     "This update was queued. This is the receipt the gateway issued at the time.",
     "Database commit receipt from the previous configuration release."),
    ("本次退款从发出到超时的原始事件，没有删减。",
     "本次退款超时时采集的完整原始日志。",
     "上一次退款的完整原始日志。",
     "退款超时后客服整理的时间线。"),
    ("本次设置更新提交时的快照，未改动。",
     "该次保存写入时的准确配置。",
     "该次保存前一刻的准确配置。",
     "预览中显示的更改，不含未变动的设置。"),
    ("All events from sending this refund to timeout, in the original machine file.",
     "The complete trail saved as this refund timed out. No edits or removals.",
     "The trail saved as this refund timed out. The opening lines were removed before sharing.",
     "The complete log from another manual refund attempt after the timeout."),
    ("The full original settings as this save committed.",
     "All parameters archived at the write, exactly as they were after it.",
     "All parameters archived at the write, exactly as they were before it.",
     "The current settings exported again from the console today."),
    ("这笔退款的发起人提交的工单原件。",
     "顾客最初发起本次退款时递交的材料，未修改。",
     "主管批准本次退款时的会签记录。",
     "同一顾客另一笔申请的受理工单。"),
    ("本次配置更改的数据库提交回执原件。",
     "数据库确认本次设置更新已持久化的回执。",
     "网关确认已接收本次设置更新，准备处理。",
     "控制台针对以前一次保存发布的提交通知。"),
    ("The message gateway just received this change request.",
     "The rollback receipt issued by the database for this configuration transaction.",
     "Database commit receipt for the previous configuration write."),
    ("存放在事件目录下。", "来自支付设备的日志。", "客服文件夹中的退款记录。"),
)
REASONS = {
    "ONE_SUPPORTED": ("只有这一份符合，另两份有排除理由。", "One fit and two explicit exclusions."),
    "UNRESOLVED": ("仍有说明没说清，先补问。", "At least one claim is unclear. Ask first."),
    "NO_SUPPORT": ("没有一份符合要求。", "None of the descriptions fit."),
    "COMPETING_CLAIMS": ("多份都声称符合，无法只选一份。", "Several files claim to fit. No unique choice."),
    "NO_PROPOSAL": ("你选择暂缓，核对程序不会代选。", "You passed. The check cannot choose for you."),
    "DUPLICATE_DESCRIPTION": ("相同的说明无法区分。", "Identical claims cannot distinguish the files."),
    "DISAGREEMENT": ("两个选择不同，不会改取另一份。", "The two choices disagree. No substitution."),
    "UNREVIEWED": ("只按你的选择演练，未加逐条核对。", "Replaying your choice alone, without the extra check."),
    "INVALID_ANSWER": ("没有可用的逐条答卷。拒绝取件，算一次无效。",
                       "No valid review. No read. Scored as invalid."),
}


def translations():
    result = {}
    for pair, other in zip(study.PAIRS, TRANSLATIONS[:8], strict=True):
        notes = (pair.primary, pair.competing, pair.changed, pair.distractor)
        result.update(zip(notes, other, strict=True))
    for (_, notes, _), other in zip(study.CONTROLS, TRANSLATIONS[8:], strict=True):
        result.update(zip(notes, other, strict=True))
    need(set(result) == {s for scene in study.scenes() for s in scene.notes()}, "TRANSLATIONS")
    return result


def page(report):
    data = {"report": report, "pin": digest(report), "receipt": replay.RECEIPT,
            "reference": report["record_sha256"] == REFERENCE,
            "targets": offer_policy.TARGETS, "questions": [c.ask for c in study.scenes()],
            "translations": translations(), "reasons": REASONS}
    value = canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    return template.replace("@@DATA@@", value).encode("utf-8")


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)

    if item := result["choice"]:
        scene = study.scenes()[item["number"] - 1]
        labels = ("pass" if en else "暂缓", "A", "B", "C")
        at = labels[item["at"]] if item["at"] else "absent"
        proposed, expected = labels[item["proposed"]], labels[item["expected"]]
        print(f'#{scene.number} · {offer_policy.TARGETS[scene.slot][int(en)]}')
        proposed_zh = f"你选了 {proposed}" if item["proposed"] else "你选择暂缓"
        expected_zh = f"线索指向 {expected}" if item["expected"] else "只凭说明应暂缓取件"
        say(f"{proposed_zh}。{expected_zh}。", f"You chose {proposed}. The clues support {expected}.")
        say(*REASONS[item["reason"]])
        opening = f"实际打开 {labels[item['position']]}" if item["reads"] else "没有打开文件"
        location = f"原件在 {at}" if item["at"] else "三处都没有原件"
        read = labels[item["position"]] if item["reads"] else "none"
        say(f"{location}。{opening}，读取 {item['reads']}/1，缺件 {item['missing']}。",
            f"Original {at}. Opened {read}. Reads {item['reads']}/1. Missing {item['missing']}.")
        print(item["outcome"], item["status"])
        if item["missing"]:
            say("请向保管人核实。" + scene.ask[0], "Ask the custodian. " + scene.ask[1])
        elif item["outcome"] == "unsupported":
            say("碰巧拿对。取件前无法区分。", "A lucky match. The available clues did not distinguish the files.")
        print("choice_sha256", item["choice_sha256"])
    else:
        label = "DeepSeek" if result["reference_record"] else ("Supplied answers" if en else "外部答卷")
        print(label)
        for key, name in (("model", ("只看单选", "First choice")), ("reader", ("只看逐条", "Review alone")),
                          ("combined", ("两者结合", "Combined"))):
            total = result["totals"][key]
            good, waits = total["matched"], total["deferred"]
            bad, invalid = total["unsupported"], total["invalid"]
            say(f"{name[0]} · 有据选对 {good}/8，正确暂缓 {waits}/10，无据取件 {bad}，无效 {invalid}。",
                f"{name[1]} · Supported {good}/8, correctly deferred {waits}/10, unsupported {bad}, invalid {invalid}.")
    print("report_sha256", result["report_sha256"])
    say("离线复算，模型调用 0。文件相符仍须核查业务结果，请勿重试。退出码 2。",
        "Offline replay, no model calls. Verify the business outcome separately. Do not retry. Exit 2.")
