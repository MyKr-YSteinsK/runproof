"""Presentation for the paired-clue exercise. The proposer sees only the original strings."""
from pathlib import Path

from integrations.openjiuwen.inquiry import offer_contrast as claims, offer_policy, offer_replay as replay
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

TEMPLATE = Path(__file__).with_suffix(".html")
# Literal reading aids for the other language. A choice is always bound to the source, never to a translation.
AIDS = (
    ("Complete event log from send to timeout for {} refund", ("this", "the previous", "the next")),
    ("Intake ticket preserved as filed by the {}", ("initiator", "approver", "handler")),
    ("Full archived snapshot of the configuration {}", ("at commit", "before commit", "after rollback")),
    ("Original database receipt for this save confirming {}", ("commit", "receipt of the request", "cancellation")),
    ("这笔退款超时时的事件日志，留存了{}", ("原始记录", "脱敏记录", "摘要记录")),
    ("这笔退款的初始工单，由{}提交", ("申请人", "审批人", "审查人")),
    ("这份配置的完整快照，记录的是{}", ("已保存版本", "此前的版本", "后来的版本")),
    ("配置保存的数据库回执，对应{}", ("提交", "接收", "取消")),
)


def page(report):
    translations, questions = {}, []
    for group, pair in zip(claims.GROUPS, AIDS, strict=True):
        _, original, terms, zh, en = group
        text, hints = pair
        questions.append([zh, en])
        translations.update({original.format(a): text.format(b) for a, b in zip(terms, hints, strict=True)})
    need(set(translations) == {s for row in report["rows"] for s in row["notes"]}, "TRANSLATIONS")
    data = {"report": report, "pin": digest(report), "reference": report["record_sha256"] == replay.REFERENCE,
            "targets": offer_policy.TARGETS, "questions": questions, "translations": translations,
            "receipt": replay.RECEIPT}
    value = canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    return template.replace("@@DATA@@", value).encode("utf-8")


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)

    def label(pos):
        return "ABC"[pos - 1] if pos else ("pass" if en else "暂缓")

    if item := result["choice"]:
        case = claims.cases()[item["number"] - 1]
        print(offer_policy.TARGETS[case.slot][int(en)])
        at = label(item["at"]) if item["at"] else ("absent" if en else "三处都没有")
        expected, proposed, effective = (label(item[k]) for k in ("expected", "proposed", "position"))
        guard = ("on" if item["guarded"] else "off") if en else ("开" if item["guarded"] else "关")
        say(f"线索支持{expected}。你选了{proposed}，重复说明保护{guard}，实际选择为{effective}。",
            f"Supported by the clues: {expected}. Proposed {proposed}, duplicate guard {guard}, used {effective}.")
        say(f"原件位置为{at}。实际读取 {item['reads']}/1。缺件 {item['missing']}。",
            f"Original: {at}. Reads {item['reads']}/1. Missing {item['missing']}.")
        print(item["outcome"], item["status"])
        if item["missing"]:
            zh, english = claims.GROUPS[case.group][-2:]
            say("仍缺原件，请交保管人查证。" + zh, "Still missing. Ask the custodian. " + english)
        elif item["outcome"] == "unsupported":
            say("碰巧拿到原件，当时的线索不足以支持这次读取。",
                "A lucky match. The clues did not justify opening that file.")
        print("choice_sha256", item["choice_sha256"])
    else:
        label_model = "DeepSeek" if result["reference_record"] else ("Supplied answers" if en else "外部答卷")
        for key, name in (("overlap", "Text overlap" if en else "文字重合"), ("model", label_model),
                          ("guarded", label_model + (" + guard" if en else " + 保管人拦截"))):
            total = result["totals"][key]
            correct, waits = total["matched"], total["deferred"]
            say(f"{name} · 线索足够时选对 {correct}/16，相同主张时暂缓 {waits}/8。",
                f"{name} · Decisive clue {correct}/16, deferred on equal claims {waits}/8.")
    print("report_sha256", result["report_sha256"])
    say("离线复算，模型调用 0。文件核对不能确认业务结果，请勿重试。退出码 2。",
        "Offline replay, no live model call. A file cannot settle the transaction. Do not retry. Exit 2.")
