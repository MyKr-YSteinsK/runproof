"""One private view for an in-desk rehearsal and its independently checked offline copy."""
from pathlib import Path

from demo import refund_desk_coach_view, refund_desk_lab_view, refund_desk_recovery as recovery
from demo import refund_desk_reply_notes as notes, refund_desk_retest
from integrations.openjiuwen.inquiry import desk_reply
from integrations.openjiuwen.inquiry.sources import digest


def detail(data, report):
    slot, step = report["target"]["at"]
    doc = data.items[slot - 1].record
    edge = {"pending": {"stage": "conversation", "step": step, "follow_up": report["before"]},
            "follow_up": report["after"]}
    row = {"opening": desk_reply.opening(doc), "route": edge, "points": report["points"]}
    body = {"report": report, "report_sha256": digest(report), "turn": doc["route"]["turn"],
            "amount_fen": row["opening"]["amount_fen"], "before": notes.follow_up(report["before"]),
            "after": notes.follow_up(report["after"]),
            "drafts": [notes.draft(row, i) for i in range(len(row["points"]))]}
    return {"data": body, "sha256": digest(body)}


def page(data, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf-8")

    css = asset("lab.css") + "\n" + asset("drill.css")
    js = asset("drill.js") + '\nopenDrill(document.getElementById("drill"), location.hash === "#en");'
    return refund_desk_lab_view.document("中断演练", "drill", css, js, detail(data, report))


def stopped(result, en):
    if recovery.show_interruption(result, en):
        return
    print("Handover drill stopped" if en else "中断演练已停止", result["reason"])
    if result["component"]:
        print("Check this file" if en else "请核对文件", result["component"])
    if result.get("inspect"):
        print(recovery.desk_command(result["inspect"], en))
    if result["reason"] in ("CONTEXT_PROGRAM", "CONTEXT_NOT_REACHED", "CONTEXT_POSITION", "DRILL_POSITION"):
        print("Select a program and a reached step with --program N --at SLOT STEP."
              if en else "用 --program 编号 --at 交接号 步号，选择程序实际答过的一步。")
    elif result["reason"] == "DRILL_HANDOFF":
        print("Use --entry and --snapshot together with their original digests."
              if en else "请同时提供当时的交接 --entry 和演练文件 --snapshot，各用原指纹。")
    else:
        print("Keep the originals and verify both files and digests. Do not retry the refund."
              if en else "保留原件，核对来源文件和各自的指纹。不要重发退款。")


def show(result, en):
    if result["status"] == "DRILL_STOPPED":
        return stopped(result, en)

    def say(zh, english):
        return english if en else zh

    report = result["report"]
    target = report["target"]
    print(say("已复核完整演练目录", "Drill directory verified") if result["status"] == "DRILL_CHECKED"
          else say("已保存中断演练", "Handover drill saved"))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("合成演练 · 程序 %d，交接 #%02d，第 %d 问答复前。不能据此认定发生过断线。",
              "Synthetic exercise · Program %d, handoff #%02d, before answer %d. This does not establish a disconnect.")
          % (target["program"], *target["at"]))
    costs = report["comparison"]
    for key, label in (("resume", say("接手", "Take over")), ("restart", say("从头", "Restart"))):
        route, cost = report[key], costs[key]
        first = route["steps"][0]["reply"]["action"]
        action = refund_desk_retest.action_names(en)[first]
        print(say("%s先%s，共 %d 步，取件 %d 步，查账 %d 步。", "%s · %s first · Steps %d, requests %d, ledger checks %d.")
              % (label, action, cost["steps"], cost["requests"], cost["reads"]))
        print(route["status"], route["reason"])
    if costs["same_verified_basis"] and costs["avoided"]["steps"] == 0:
        print(say("核验结论、来源和步数都相同。", "Same verified finding, sources and number of steps."))
    elif costs["same_verified_basis"]:
        print(say("核验结论与来源相同。接手少做 %d 步。", "Same verified finding and sources. %d steps avoided.")
              % costs["avoided"]["steps"])
    else:
        print(say("未证实同一结论与来源，不计算节省步数。", "No verified match of finding and sources. No savings claimed."))
    if report["after"]:
        print(refund_desk_coach_view.guidance(report["after"], en))
    if audit := result["sdk_this_command"]:
        print(say("本次 openJiuwen 离线调用工具 %d 次，因缺记录跳过 %d 条路径。",
                  "This run made %d offline openJiuwen tool calls. Missing records prevented %d paths.")
              % (audit["calls"], len(audit["missing_reads"])))
    if report["review"]:
        print(say("退出 2 表示有待复核事项，原调查和原提议均保留。",
                  "Exit 2 means review remains open. The original investigation and proposals stand."))
    print(say("未重发退款。另存指纹，用同版可信源码复算。", "No retries. Retain the digest separately and verify with matching source."))
    print(recovery.desk_command(result["check"], en))
