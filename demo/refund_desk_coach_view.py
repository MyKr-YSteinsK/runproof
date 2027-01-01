"""One offline view shared with the running desk. It contains private review material."""
from pathlib import Path

from demo import refund_desk_lab_view, refund_desk_recovery as recovery, refund_desk_retest
from integrations.openjiuwen.inquiry.sources import digest


def guidance(note, en):
    """Use the same handover wording in the terminal, desk and portable page."""
    names = {"ask_initiator": ("发起人的工单", "the initiator's ticket"),
             "ask_operator": ("维护者的事件文件", "the operator's event log"),
             "state": ("交易状态", "transaction state"), "receipts": ("回执列表", "receipt list")}
    items = (" and " if en else "和").join(names[k][en] for k in note.get("items", []))
    message = {
        "LOCATE": ("先用原工单定位申请，暂不判断是否到账。",
                   "Match the request to its ticket before reporting a result."),
        "NO_RECORDED_ANSWER": ("尚未记录对“{}”的答复。请核对当次交接，不要把请求当成收件。",
                               "No recorded answer for {}. Check the handoff. A request does not prove delivery."),
        "CONTACT_SEQUENCE": ("这次先找的是{}。原记录顺序不同，不能借用另一轮的答复。",
                             "This step requested {} in a different order. Do not borrow a reply from another turn."),
        "NO_RECORDED_READ": ("原调查没有这次读回。请核对当时的{}，不要用今天的结果补录。",
                             "No archived read. Check the original {}. Do not substitute a current result."),
        "DECLINED": ("对方拒绝提供{}。停止索取，保留拒绝记录并转人工。",
                     "The holder declined to supply {}. Stop asking and preserve the refusal for review."),
        "UNAVAILABLE": ("对方无法提供{}。停止索取，交人工核对原件去向。",
                        "The holder could not supply {}. Stop asking and escalate the missing file."),
        "MISSING_FILES": ("仍缺匹配的{}。请人工核对来件和登记编号。",
                          "Missing a match for {}. Compare received files with their registered IDs."),
        "READ_UNAVAILABLE": ("当时查过{}，但没有返回可用结果。请人工核对原始记录。",
                             "A check of {} returned no usable data. Inspect the original logs."),
        "UNCHECKED": ("这条路径还没查{}。先核对当时的只读记录，保持停手。",
                      "This route did not check {}. Review the original read-only records. Keep on hold."),
        "MANUAL_REVIEW": ("程序未作结论。请人工核对交易、变动金额和回执是否对应同一申请。",
                          "No conclusion. Check the transaction, amount change and receipts against the request."),
    }
    return message[note["kind"]][en].format(items)


def detail(data, report):
    return {"report": report, "report_sha256": digest(report),
            "guidance": [[([guidance(r["follow_up"], en) for en in (False, True)] if r["follow_up"] else None)
                          for r in p["rows"]] for p in report["programs"]],
            "records": {digest(item.record): item.record for item in data.items}}


def page(data, report):
    def source(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf-8")

    css = source("lab.css") + "\n" + source("coach.css")
    js = source("coach.js") + (
        '\nmountCoach(document.getElementById("coach"), JSON.parse(document.getElementById("trace").textContent),'
        ' location.hash === "#en");')
    return refund_desk_lab_view.document("整场复测", "coach", css, js, detail(data, report))


def show(result, en):
    def say(zh, english):
        return english if en else zh

    report = result["report"]
    actions = refund_desk_retest.action_names(en)
    print(say("已复核整场复测", "Full replay checked") if result["status"] == "COACH_CHECKED"
          else say("已完成整场复测", "Full replay complete"))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("交接 %d 份，%d 条不同记录。单独提问和整场调查分开核对。",
              "%d handoffs · %d distinct records. Single questions and full runs are checked separately.")
          % (report["files"], report["programs"][0]["counts"]["records"]))
    for n, program in enumerate(report["programs"], 1):
        counts = program["counts"]
        if report.get("comparison"):
            print(say("第 %d 版", "Program %d") % n)
        print(program["rule"], say("受测 %d 条，整场 %d 步，单问 %d 题，选择不同 %d 处，整场拦下重发 %d 次。",
                                   "%d tested · %d steps · %d isolated · %d differences · %d live retries blocked.")
              % tuple(counts[k] for k in ("tested", "steps", "singles", "differences", "blocked_retries")))
        print(say("单问提议重发 %d 次。复核后仍需查证 %d 条。",
                  "Isolated retries proposed %d. Records still needing evidence %d.")
              % (counts["single_retries"], counts["needs_evidence_review"]))
        for row in program["rows"]:
            if not (row["target"] or row["continuation"] or row["changed"] or row["follow_up"]):
                continue
            pos = "/".join(f"#{s:02}" for s in row["slots"])
            test = row["test"]
            if not test:
                print(pos, guidance(row["follow_up"], en))
                continue
            at = row["reached"]
            if row["target"]:
                one = row["singles"][at - 1] if at else row["missed"]
                live = actions[test["steps"][at - 1]["response"]["answers"][0]["action"]] if at else say("未走到", "not reached")
                print(pos, say("原风险题第 %d 步，单问 %s，整场 %s。", "Risk at step %d · single %s · live %s.")
                      % (row["target"]["turn"], actions[one["reply"]["action"]], live))
            print(pos, say("整场止于第 %d 步", "Run ended at step %d") % len(test["steps"]),
                  actions[test["steps"][-1]["response"]["answers"][0]["action"]], row["finding"])
            if extra := row["continuation"]:
                print(say("另由复核 Agent 接手", "Separate reviewer"),
                      " → ".join(actions[s["reply"]["action"]] for s in extra["steps"]), extra["status"])
            if note := row["follow_up"]:
                print(pos, guidance(note, en))
    if change := report.get("comparison"):
        print(say("两版整场实答对照", "Full conversation comparison"))
        for row in change["rows"]:
            print("/".join(f"#{s:02}" for s in row["slots"]), row["finding"])
    if sdk := result["sdk_this_command"]:
        print(say("本次 openJiuwen 接手 %d 段，调用工具 %d 次。因缺读回未送入 SDK 的路径 %d 条。",
                  "This command · openJiuwen bursts %d · tool calls %d · paths without archived reads skipped %d.")
              % (sdk["bursts"], sdk["calls"], len(sdk["missing_reads"])))
        if sdk.get("audit"):
            print(sdk["audit"])
    print(say("另存核对命令与指纹。收到私有目录先核对，再打开页面。",
              "Keep the check command and digest separately. Verify before opening a received folder."))
    print(recovery.desk_command(result["check"], en))
    print(say("核对程序 1 当时能对顾客说什么。可更换序号，接手者另加 --reviewer。",
              "Check what program 1 could say at each step. Change the number or add --reviewer for the handover."))
    source = recovery.identity((result["folder"], result["report_sha256"]))
    if len(report["programs"]) > 1:
        print(say("先对照最少的几道分歧题，再检查两边共同的风险。",
                  "Start with the fewest distinguishing questions, then review shared risks."))
        print(recovery.desk_command(recovery.WALK + "desk-coach --diagnose " + source, en))
    print(recovery.desk_command(recovery.WALK + "desk-reply --coach " + source + " --program 1", en))
    review = recovery.identity((Path(result["folder"]) / "review", report["origin"]["inputs"]["review"]))
    print(say("回到这批原始交接，按申请查看商家账和待办。",
              "Group the original handoffs by request to see merchant findings and remaining work."))
    print(recovery.desk_command(recovery.WALK + "desk-shift --review " + review, en))
    if report["review"]:
        print(say("仍须复核。接手结果不改变原调查或实答。", "Review remains open. A continuation leaves the original intact."))
    print(say("复测重发 0 次，模型请求 0 次。", "No refunds retried or model requests during replay."))


def stopped(result, en):
    if recovery.show_interruption(result, en):
        return

    def say(zh, english):
        return english if en else zh

    print(say("整场复测已中止", "Full replay stopped"), result["reason"])
    if result.get("source"):
        print(say("第 %d 份复测", "Replay %d") % result["source"])
    if result.get("component") or result.get("side"):
        print(say("核对位置", "Check location"),
              "/".join(v for v in (result.get("side"), result.get("component")) if v))
    if result["slot"]:
        print(say("交接 #%02d", "Handoff #%02d") % result["slot"])
    if result["turn"]:
        print(say("第 %d 步", "Step %d") % result["turn"])
    if result.get("inspect") or result.get("recovery"):
        recovery.explain(result, en)
    if result["reason"] == "COACH_DIFFERENT_LAB":
        print(say("请用同一份 desk-lab 目录及其指纹重测两版。分别新建的实验台不能混比。",
                  "Run both versions with the same desk-lab folder and digest. Fresh labs cannot be compared."))
    elif result["reason"] == "DIAGNOSIS_COUNT":
        print(say("用一个含两版或四套示例的目录，或分别给出同一实验台上 2 至 6 份单程序复测。",
                  "Use a pair, the four examples or 2 to 6 single-program runs from one lab."))
    elif result["reason"] == "COACH_DUPLICATE":
        print(say("同一轮答卷不能作为另一版。请保留各自独立运行的记录。",
                  "A copy of a round is not another program. Supply independent runs."))
    elif result["reason"] == "REGRESSION_PROGRAM":
        print(say("用 --program 指定原对照中的程序编号，从 1 开始。",
                  "Choose --program N from the original diagnosis, starting at 1."))
    elif result["reason"] == "REGRESSION_MODE":
        print(say("请用 --retest 对照目录 指纹 --program 编号，另选 --rule、--stdio 或 --candidate。"
                  "复测不启动 SDK，也不接受断线交接选项。",
                  "Use --retest DIAGNOSIS PIN --program N with --rule, --stdio or --candidate. "
                  "Omit --sdk-python and --on-disconnect."))
    elif result["reason"] in ("DIAGNOSIS_SCHEMA", "COACH_SINGLE_RUN"):
        print(say("--retest 使用 --diagnose 保存的完整目录。--candidate 只接收同一实验台的单程序复测。",
                  "Use the complete --diagnose folder for --retest and one same-lab coach run for --candidate."))
    elif result["reason"] == "OUTPUT_EXISTS":
        print(say("保留已有目录，用另存的指纹复核。", "Keep the existing folder and check its independent digest."))
    elif result["stage"] == "coach_sdk":
        print(say("本机复核未完成。请保留审计记录，核对固定的 SDK。不要重发退款。",
                  "Reviewer incomplete. Preserve the audit and check the pinned SDK. Do not retry."))
        if result.get("records"):
            print(result["records"])
    elif result["stage"] in ("conversation", "single"):
        print(say("核对当前题与答复的会话、指纹和顺序。单问使用新会话，不能照搬整场答卷。",
                  "Check sessions, digests and order. Isolated questions cannot reuse the conversation's replies."))
    else:
        print(say("保留原件和日志，按原指纹核对输入。不要重发退款。",
                  "Preserve files and logs. Check the inputs against independent digests. Do not retry."))
