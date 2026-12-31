"""One private view for the live desk, the portable page and the terminal."""
from pathlib import Path

from demo import refund_desk_coach_view, refund_desk_lab_view, refund_desk_recovery as recovery, refund_desk_retest
from integrations.openjiuwen.inquiry import desk_coach_compare
from integrations.openjiuwen.inquiry.sources import digest


def detail(data, source, reports, selected):
    target = reports[selected]["target"]
    # Compare actual decisions and the evidence seen before them. Session IDs differ across programs.
    rows = [next(r for r in p["rows"] if target["at"][0] in r["slots"]) for p in source["programs"]]
    original = rows[target["program"] - 1]
    return {"parent": refund_desk_coach_view.detail(data, source), "selected": selected,
            "shared": [desk_coach_compare.compare(original, row)["shared_through"] for row in rows],
            "reports": reports, "pins": [digest(report) for report in reports]}


def asset(name):
    return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf-8")


def script():
    return asset("context.js") + "\n" + asset("context_check.js")


def page(data, source, report):
    css = asset("lab.css") + "\n" + asset("context.css")
    js = script() + (
        '\nmountContext(document.getElementById("context"), JSON.parse(document.getElementById("trace").textContent),'
        ' location.hash === "#en");')
    return refund_desk_lab_view.document("前文复测", "context", css, js, detail(data, source, [report], 0))


def show(result, en):
    def say(zh, english):
        return english if en else zh

    report = result["report"]
    target = report["target"]
    action = refund_desk_retest.action_names(en)
    print({"CONTEXT_CHECKED": say("已复核前文复测", "Context report checked"),
           "CONTEXT_RESTORED": say("已还原网页所选的那一轮", "Restored the selected desk round"),
           "CONTEXT_SAVED": say("前文复测完成", "Context replay complete")}[result["status"]])
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("原程序 %d，交接 #%02d，第 %d 步。整场%s，换号单问%s。",
              "Source program %d · handoff #%02d · step %d. In context: %s. Alternate session: %s.")
          % (target["program"], *target["at"], action[target["original"]], action[target["isolated"]]))
    print(say("每组按三个条件各问两次，第二轮倒序。", "Three conditions twice each. The second pass runs in reverse."))
    findings = {
        "HISTORY": ("去掉前文后改答", "Answer changed without history"),
        "SESSION": ("换会话编号后改答", "Answer changed with the session ID"),
        "BOTH": ("去掉前文和换号都改答", "Both comparisons changed"),
        "FIRST": ("第一步没有前文", "First step has no history"),
        "SAME": ("三个条件选择相同", "Same choice in all three conditions"),
        "UNSTABLE": ("同样输入有不同回答，先查波动", "Repeated inputs disagree. Check variability first."),
        "EARLIER": ("之前已改道，整场没有走到原题", "Earlier divergence. The full path did not reach this step."),
    }
    for i, run in enumerate(report["measurements"], 1):
        summary = run["summary"]
        participant = run["participant"]
        print(i, run["rule"] if run["rule"] != "external" else
              say("外接程序自报", "Self-reported") + " " + participant["engine"], findings[summary["finding"]][en])
        for label, left, right in zip((("从头", "History"), ("原题", "Exact"), ("换号", "Alternate")),
                                      run["runs"][:3], reversed(run["runs"][3:]), strict=True):
            def answer(item):
                prefix = "" if item["reached"] else say("第 %d 步改道停测 ", "Replay stopped at step %d ") % item["at"]
                return prefix + action[item["action"]] + " (" + item["status"] + ")"
            print(" ", label[en], answer(left), "/", answer(right))
        if summary["reproduced"]:
            print(say("复现原来的两次选择", "Matched both original choices"))
        elif summary["finding"] == "EARLIER":
            print(say("没到原题，单问结果另算。", "Target not reached. Isolated questions are separate."))
        elif not summary["unstable"] and run["runs"][0]["reached"]:
            print(say("重复测试结果稳定，选择与原答不同", "Repeat answers agreed and differed from the saved choices"))
    if report["comparison"] and report["comparison"]["retry_removed_here"]:
        print(say("后者在本题没再提议重发。仍须核对新选择是否有依据，以及后续怎么做。",
                  "No retry from the second candidate here. Check the new choice and later steps."))
    if report["review"]:
        print(say("仍须复核，保留原调查的疑点。", "Review remains open. Keep the original findings."))
    print(say("复测没有重发退款。只说明所给输入下的选择，无法证明程序的内部原因。",
              "No refunds retried. Choices on these inputs do not establish internal causes."))
    print(say("另存这份指纹，再用同版可信源码核验整个目录。",
              "Keep the digest separately. Verify the whole folder with the same trusted source."))
    print(recovery.desk_command(result["check"], en))


def stopped(result, en):
    if recovery.show_interruption(result, en):
        return
    print("Context replay stopped" if en else "前文复测已中止", result["reason"])
    if result["component"]:
        print("Check this component" if en else "请核对这一项", result["component"])
    for field, zh, english in (("slot", "交接", "Handoff"), ("attempt", "第几次测试", "Test"),
                               ("turn", "步骤", "Step")):
        if result[field]:
            print(english if en else zh, result[field])
    if result.get("inspect") or result.get("recovery"):
        recovery.explain(result, en)
    guidance = {
        "CONTEXT_CHOOSE_PARTICIPANT": ("原答来自外部。请明确指定 --rule 或连接 --stdio，不能代答。",
                                       "External source. Choose --rule or connect --stdio explicitly."),
        "CONTEXT_DIFFERENT_SOURCE": ("用 --reuse 指向同一份前文复测，再比较两个单份结果。",
                                     "Use --reuse on the same context and compare two single results."),
        "CONTEXT_HANDOFF": ("使用保存本题时的完整交接和独立指纹，不能换成其他进度。",
                            "Use the exact handoff from that step and its separate digest."),
        "CONTEXT_NOT_REACHED": ("请选原程序实际走到的一步，先定位这笔退款。",
                                "Locate the refund and choose a step reached by the original program."),
        "OUTPUT_EXISTS": ("保留已有目录，用原指纹复核。", "Keep the existing folder and check its original digest."),
        "MISSING_FILE": ("缺少文件。保留残件，从原始交接恢复到新目录，不要再次退款。",
                          "Incomplete folder. Preserve it. Use the original handoff in a new directory. Do not retry."),
    }
    print(guidance.get(result["reason"], ("核对原件、指纹和答复顺序，保留日志。不要再次退款。",
                                         "Check originals, pins and reply order. Keep logs. Do not retry."))[en])
