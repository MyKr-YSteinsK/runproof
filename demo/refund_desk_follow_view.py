"""Tell a late file's effect on the original question separately from the merchant outcome."""
from pathlib import Path

from demo import refund_desk_join_view as joined, refund_desk_lab_view as lab, refund_desk_note as note
from demo import refund_desk_recovery as recovery
from demo.refund_desk_review_view import numbers
from integrations.openjiuwen.inquiry import desk_follow
from integrations.openjiuwen.inquiry.sources import digest

ANSWERS = {
    "MATCH": ("交件相符", "Matching file"),
    "MISMATCH": ("交件不符", "Wrong file"),
    "DECLINED": ("明确拒交", "Declined"),
    "UNAVAILABLE": ("无法提供", "Unavailable"),
    "WAITING": ("原问仍待答", "Still awaiting reply"),
    "DISPUTED": ("同问不同答", "Conflicting replies"),
}
STOPS = {
    "FOLLOW_HANDOFF": ("续查只接收现有交接。请给出 --received 文件 指纹。不能选件或取件。",
                       "Use --received FILE SHA256 with an existing handoff. No selection or pickup."),
    "FOLLOW_COUNT": ("每份合并报告最多续收 12 次。请保留原件并交人工核对。",
                     "At most 12 later receipts per combined shift. Keep originals and review manually."),
    "FOLLOW_PARENT": ("前一份报告与本次经过不符。", "The previous report does not match this history."),
    "FOLLOW_REPORT": ("无法重建续查经过。请重新核对完整目录和独立指纹。",
                      "Cannot reproduce the follow-up. Verify the complete folder and independent digest."),
    "FOLLOW_SIZE": ("内容超过报告上限。保留原件，转人工核对。",
                    "Report size limit reached. Preserve originals for manual review."),
}


def page(report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    labels = {row["record_sha256"]: [[note.describe(e, lang) for lang in (0, 1)] for e in row["evidence"]]
              for row in report["rows"]}
    model = {"report": report, "report_sha256": digest(report), "words": joined.WORDS, "answers": ANSWERS,
             "steps": labels}
    style = "\n".join(asset(key + ".css") for key in ("lab", "shift", "follow"))
    script = asset("lab_proof.js") + f'\nconst followDigest = "{digest(model)}";\n' + asset("follow.js")
    return lab.document("续查交接", "follow", style, script, model)


def stopped(result, en):
    if number := result.get("receipt_number"):
        print(("Check later receipt %02d." if en else "请检查第 %02d 次续收的交接。") % number)
    if text := STOPS.get(result["reason"]):
        print(text[en])


def show(result, en):
    def say(zh, english):
        return english if en else zh

    def word(key):
        return joined.WORDS[key][en]

    def request(row):
        if not row["turn"]:
            return say("登记", "Intake") + " " + numbers(row["slots"])
        return say("申请 %02d", "Request %02d") % row["turn"] + " · " + row["request"] + " · " + row["case_sha256"][:10]

    def suggestion(outlook):
        if q := outlook["suggestion"]:
            return request(q) + " · " + word(q["owner"]) + say(" · 第 %d 步", " · Step %d") % q["step"]
        return word(outlook["priority"]["proposal"])

    report = result["report"]
    print(say("已独立复核续查", "Follow-up independently checked") if result["status"] == "FOLLOW_CHECKED"
          else say("已核对后来交接", "Later handoff checked"))
    previous = report["original"]
    for i, event in enumerate(report["timeline"], 1):
        print(say("收件 %02d", "Receipt %02d") % i, numbers([event["slot"]]), request(event), word(event["relation"]))
        print(" ", word(event["before"]["merchant"]), "→", word(event["after"]["merchant"]))
        row, = (r for r in report["rows"] if event["slot"] in r["slots"])
        for step in row["evidence"]:
            if step["action"] in ("state", "receipts") or step["outcome"] == "copy":
                print(" ", say("第 %d 步", "Step %d") % step["step"], note.describe(step, en))
        if event["answered_slots"]:
            print(" ", say("接上待答问题", "Answered open question"), numbers(event["answered_slots"]))
        for reply in event["replies"]:
            conflict = " · " + ANSWERS["DISPUTED"][en] if reply["status"] == "DISPUTED" else ""
            print(" ", numbers(reply["slots"]), ANSWERS[reply["outcome"]][en] + conflict)
        print(" ", say("收件前建议", "Prior advice"), suggestion(previous))
        previous = event["outlook"]
        print(" ", say("收件后建议", "Advice after receipt"), suggestion(previous))
    print(say("原问的答复", "Replies to earlier questions"))
    for q in report["questions"]:
        print(request(q), numbers(q["slots"]), say("第 %d 步", "Step %d") % q["step"], word(q["owner"]),
              "·", ANSWERS[q["status"]][en])
        for reply in q["answers"]:
            print(" ", numbers(reply["slots"]), ANSWERS[reply["outcome"]][en])
    current = report["outlook"]
    print(say("商家待查 %d · 异常待追 %d", "Unresolved %d · Trace %d") % (current["unresolved"], current["trace"]))
    if q := current["suggestion"]:
        print(say("下一问", "Next question"), request(q), word(q["owner"]), say("第 %d 步", "Step %d") % q["step"])
        print(recovery.desk_command(result["suggestion_check"], en))
    else:
        print(word(current["priority"]["proposal"]))
    if stop := report["interrupted"]:
        print(say("原程序未答", "Agent question still unanswered"), numbers(stop["slots"]),
              say("第 %d 步", "Step %d") % stop["step"])
    for held in report["unconfirmed"]:
        print(say("合并报告中的第 %02d 份", "Contribution %02d") % held["part"],
              numbers([held["origin_slot"]]), word(held["owner"]), word("UNCONFIRMED"))
    for group, option in zip(report["queue"], report["options"], strict=True):
        print(request(group), word(group["merchant"] or group["state"]), numbers(group["slots"]))
        if option["reason"] == "CHECK_HOLDER":
            print(" ", word("CHECK_HOLDER"))
        for task in group["tasks"]:
            print(" ", word(task["owner"]), numbers(task["slots"]), word(task["code"]))
    print(say("合成材料。按收件顺序复算，不能确认时效或顾客到账。未取件，未重发。请另存报告指纹。",
              "Synthetic. Local receipt order only. Freshness and customer settlement unverified. "
              "No pickup or retry. Retain the digest separately."))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    if len(report["timeline"]) < desk_follow.LIMIT:
        joined.next_receipt(result, en)
    else:
        print(STOPS["FOLLOW_COUNT"][en])
    print(recovery.desk_command(result["check"], en))
