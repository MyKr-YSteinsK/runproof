"""One private reading surface for an interrupted exchange and a separate read-only review."""
from pathlib import Path

from demo import refund_desk_coach_view as coach, refund_desk_lab_view as lab
from demo import refund_desk_recovery as recovery, refund_desk_retest as single
from integrations.openjiuwen.inquiry import desk_rescue
from integrations.openjiuwen.inquiry.sources import digest


def observations(inputs, report):
    """Include only readbacks actually reached. Do not embed the original final ruling in a partial view."""
    records = {digest(item.record): item.record for item in inputs.items}

    def returned(entry, step):
        if entry["stage"] == "single" or step["source_step"] is None:
            return None
        return desk_rescue.observation(records[entry["record_sha256"]], step["source_step"])

    results = [returned(event, event["result"]) for event in report["accepted"]]
    if review := report["reviewer"]:
        if review["mode"] == "conversation":
            results.extend(returned(report["pending"], step) for step in review["route"]["steps"])
    return results


def page(inputs, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf-8")

    def translate(note):
        return [coach.guidance(note, en) for en in (False, True)] if note else None

    reviewer = report["reviewer"]
    model = {"report": report, "pin": digest(report), "observations": observations(inputs, report),
             "earlier": [translate(s["follow_up"]) for s in report["earlier_stops"]],
             "next": translate(reviewer and reviewer.get("follow_up"))}
    css = asset("lab.css") + "\n" + asset("rescue.css")
    script = asset("lab_proof.js") + f'\nconst rescueDigest = "{digest(model)}";\n' + asset("rescue.js")
    return lab.document("断线交接", "rescue", css, script, model)


def show(info, en):
    def say(zh, english):
        return english if en else zh

    if info.get("status") == "RESCUE_STOPPED":
        print(say("交接核对已停下", "Handoff stopped"), info["reason"])
        messages = {
            "RESCUE_SINGLE_ONLY": ("这里是单独补问。不能当成调查进度交给 SDK。",
                                   "An isolated question cannot start a live SDK route."),
            "NO_RECORDED_READ": ("缺少这次查询的原始记录，未启动 SDK。请核对当时的读回。",
                                 "Missing archived read. The SDK did not start. Locate the original readback."),
            "RESCUE_ALREADY_REVIEWED": ("已另有接手记录。请核对中断原件，不要接在另一人的结论后。",
                                        "Already reviewed. Use the original stop, not a later opinion."),
            "USE_PINNED_PROJECT_SDK": ("只能使用已核对的项目 SDK。未用其他程序代答。",
                                       "Use the pinned project SDK. No substitute was run."),
            "OUTPUT_EXISTS": ("输出已存在，请保留并先核对。", "Preserve and check the existing output."),
        }
        if info["reason"].startswith("SDK_"):
            print(say("无法核对项目 SDK，未保存接手结果。请检查依赖锁和本机环境，保留原交接。",
                      "Could not verify the project SDK. No review saved. Check the lock and local setup."))
            return
        print(messages.get(info["reason"], ("保留文件。检查目录、同版源码和单独收到的指纹，不要重发退款。",
                                            "Check the folder, matching source and independent digest. Do not retry."))[en])
        if info.get("inspect"):
            print(info["inspect"])
        return

    if info.get("status") == "RESCUE_CHECKED":
        print(say("已从原件复算。未联系原程序或调用 SDK。", "Recomputed from originals. No participant or SDK called."))
    elif info.get("status") == "RESCUE_REVIEWED":
        print(say("已另存只读接手记录。", "Read-only review saved separately."))
    else:
        print(say("答复流已结束。只保存了中断交接，没有完整报告。",
                  "Answer stream ended. An interruption was saved, with no complete report."))
    position = "/".join(f"#{s:02}" for s in info["slots"])
    phase = say("单独补问", "isolated") if info["stage"] == "single" else say("连续调查", "conversation")
    print(say("共核对 %d 答。%s · %s · 第 %d 步，原程序未答。",
              "%d answers checked. %s · %s · step %d unanswered by the original.")
          % (info["answered"], position, phase, info["turn"]))
    if info["earlier_stops"]:
        print(say("此前另有 %d 场调查停下，逐项见交接页。", "%d earlier conversations need review. See the handoff.")
              % info["earlier_stops"])
    if info["original_review"]:
        print(say("原调查仍有待办。", "The original investigation still needs review."))
    if report := info.get("report"):
        visible = report["pending"]["question"]["view"]
        facts = []
        for action, name in (("receipts", say("回执", "Receipts")), ("state", say("交易", "Transaction"))):
            seen = action in visible["observations"]
            value = single.describe_observation(visible, action, say) if seen else say("未查", "Not checked")
            facts.append(name + " " + value)
        print(say("断线时", "At interruption"), " · ".join(facts))
    if reviewer := info.get("report", {}).get("reviewer"):
        labels = single.action_names(en)
        if reviewer["mode"] == "single":
            print(say("仅补问，没有推进调查。", "Isolated answer only. No route advanced."), labels[reviewer["reply"]["action"]])
        else:
            steps = reviewer["route"]["steps"]
            print(say("接手者另开会话，只查当时的记录。", "Separate reviewer · Archived evidence only"))
            for i, step in enumerate(steps):
                action = step["reply"]["action"]
                detail = [labels[action]]
                if step["status"] == "NEXT":
                    detail.append(single.describe_observation(steps[i+1]["question"]["view"], action, say))
                    detail.append(say("取自原调查第 %d 步", "From desk step %d") % step["source_step"])
                elif step["status"] == "SUPPORTED":
                    detail.append(say("有证据支持", "Supported by evidence"))
                elif step["status"] == "GAP":
                    detail.append(say("没有对应记录", "Missing record"))
                print(say("第 %d 步", "Step %d") % step["question"]["turn"], " · ".join(detail))
            if reviewer["follow_up"]:
                print(coach.guidance(reviewer["follow_up"], en))
    if audit := info.get("sdk_this_command"):
        print(say("本次 openJiuwen 工具调用", "openJiuwen tool calls this run"), audit["calls"], audit["audit"])
    print(say("未重发退款。只将完整目录交给可信复核人，指纹另存。", "No retry. Keep the folder private and pin separate."))
    print(info["page"], info["report_sha256"], sep="\n")
    print(say("只读复核", "Read-only verification"))
    print(recovery.desk_command(info["check"], en))
    if info.get("take_over"):
        print(say("另开会话接手，保留原题未答", "Review separately, leaving the original question unanswered"))
        print(recovery.desk_command(info["take_over"], en))
    pair = recovery.identity((Path(info["folder"]), info["report_sha256"]))
    print(say("按申请列出待办，让另一个 Agent 只读补查未完成的调查",
              "Group by request and let a separate agent check unfinished paths read-only"))
    print(recovery.desk_command(recovery.WALK + "desk-shift --rescue " + pair, en))
    answer = recovery.WALK + "desk-reply --rescue " + pair
    print(say("原程序当时能向顾客说明什么", "What the original program could tell the customer"))
    print(recovery.desk_command(answer, en))
    if reviewer and reviewer["mode"] == "conversation":
        print(say("另查接手后能补充的说明", "Check the reviewer's new evidence separately"))
        print(recovery.desk_command(answer + " --reviewer", en))
