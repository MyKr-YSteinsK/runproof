"""Operational wording shared by the terminal and the private, bilingual shift page."""
from pathlib import Path

from demo import refund_desk_lab_view, refund_desk_recovery as recovery
from demo import refund_desk_reply_notes as notes, refund_desk_review_view as view
from integrations.openjiuwen.inquiry.sources import digest

STATES = {
    "CHECK": ("先查账", "Check ledger"), "TRACE": ("追查异常", "Trace issue"), "KNOWN": ("已查清", "Checked"),
    "LOCATE": ("先定位", "Locate"), "EARLIER": ("早期登记", "Earlier intake"),
}
LEDGER = {
    "UNKNOWN": ("商家交易结果未知", "Merchant outcome unknown"),
    "confirmed": ("商家已入账", "Posted by merchant"),
    "rolled_back": ("商家交易已回滚", "Merchant transaction rolled back"),
    "CONFLICT": ("交易证据冲突", "Conflicting merchant evidence"),
}
WORK = {
    "START": ("原程序未查到这里，从头补查", "Not reached. Check from the start"),
    "RECHECK": ("从先前停步处另查", "Revisit an earlier stop"),
    "RESUME": ("从未答的调查问题接手", "Resume at the unanswered question"),
    "STOP": ("已有停步依据，保留原缺口", "Keep the earlier stop"),
    "KEEP": ("已有核验结论，沿用", "Keep the checked conclusion"),
    "ARCHIVE": ("只核对原调查", "Original investigation only"),
    "LOCATE": ("尚未定位，不查账", "Not located. No ledger check"),
}
OWNERS = {
    "registration": ("登记人", "Registrar"), "initiator": ("工单发起人", "Ticket owner"),
    "operator": ("事件文件维护者", "Event log owner"), "ledger": ("交易系统值班人", "Ledger operator"),
    "receipts": ("回执保管人", "Receipt custodian"), "maintainer": ("调查负责人", "Investigator"),
}
TASKS = {
    "STATE": ("交易状态读不到。按申请号核对当时的交易记录，未查清前停止退款操作。",
              "State was unavailable. Check the original transaction by request ID. Keep the refund on hold."),
    "RECEIPTS": ("回执列表读不到。核对原始回执，不能当成零张。",
                 "Receipt list unavailable. Check the original receipts. A failed read is not an empty list."),
    "DECLINED": ("对方拒绝交件。保留答复，停止催交，转人工复核。",
                 "Holder declined. Preserve the refusal, stop asking and refer for review."),
    "UNAVAILABLE": ("对方无法交件。保留答复，转人工查原件去向。",
                    "Holder could not supply the file. Escalate to trace the original."),
    "WAITING": ("原件还没收到。先核对此次取件的答复。", "File pending. Check the response to this request."),
    "MISSING": ("缺登记原件。核对来源，不沿用其他申请的材料。", "Missing original. Check its source, not a different request."),
    "MISMATCH": ("交过不符文件。隔离错件，追查来源。补对后仍须保留原经过。",
                 "File mismatch. Isolate it and trace its origin. Keep the history after correction."),
    "DIFFERENCE": ("同一问有不同答复。逐份核对，不猜哪份更晚。", "Different answers to one question. Verify each source."),
    "NONCE": ("多次调查复用标识。核对每次的起点。", "Reused investigation ID. Verify each opening."),
    "CONFLICT": ("对同一申请的结论相反。保留双方依据，核对原账。", "Opposing findings. Check each source against the ledger."),
    "REGISTER": ("登记曾有不符。核对原登记和顾客联。", "Registration discrepancy. Check the register and customer copy."),
    "LOCATE": ("先用独立的原始登记定位申请。", "Locate the request using an independent original registration."),
    "APPLICANT": ("仍缺定位线索。核对保管人的原问题。", "A clue is missing. Check the holder's original question."),
    "PICKUP": ("取件已停。核对所选原件和登记位置。", "Pickup stopped. Check the file and its registered location."),
    "CHECK_ACCOUNT": ("未能确认交易。对照原账和回执，不要重发。", "Unconfirmed. Compare ledger and receipts. Do not retry."),
    "PROGRAM": ("调查中的提议曾被拦截。核对当时的问题和程序版本。", "A proposal was blocked. Inspect the question and program version."),
    "CONTROL": ("对照试验有未通过的路径。另查试验规则和停步原因。",
                "A test did not reach a supported decision. Inspect its rule and stop separately."),
    "REVIEW": ("保留完整记录，转人工核对。", "Keep the full record for manual review."),
}


def page(source, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    data = {"report": report, "report_sha256": digest(report), "entries": source["entries"],
            "paths": source["paths"], "follow": [notes.follow_up(r["next_check"]) for r in report["rows"]],
            "words": {**LEDGER, **TASKS, **OWNERS}, "states": STATES, "work": WORK}
    script = asset("lab_proof.js") + f'\nconst shiftDigest = "{digest(data)}";\n' + asset("shift.js")
    return refund_desk_lab_view.document("退款交接", "shift", asset("lab.css") + "\n" + asset("shift.css"),
                                         script, data)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    if result["status"] == "SHIFT_STOPPED":
        print(say("已停止核对", "Shift check stopped"), result["reason"])
        if result["reason"] == "UNEXPECTED_FILE":
            print(say("目录中有清单外的文件，请核对目录", "Unexpected entry. Check directory"), result["component"])
        elif result["component"] == "received":
            print(say("请核对 --received 提供的交接文件和独立指纹。保留已有副本，不要重复交件。",
                      "Check the --received file and independent digest. Keep any saved copy. Do not resend."))
        elif result["component"]:
            print(say("请检查", "Check"), result["component"])
        if source := result.get("preview_source"):
            print(say("预览页不同。版本变化或文件被改都可能导致差异。不要打开旧页。",
                      "The preview differs. The version or the file may have changed. Do not open the old page."))
            print(say("先独立核对原清单，确认指纹可信。", "Verify the source shift and its trusted digest first."))
            print(recovery.desk_command(source["check"], en))
            print(say("核对相符后另建预览。不会取件。", "After verification, rebuild a separate preview. No pickup."))
            print(recovery.desk_command(source["rebuild"], en))
        if result["reason"] in ("BRANCH_READ_ONLY", "BRANCH_NEEDS_SHIFT"):
            print(say("用 --new、--example-case 或 --next 原清单及指纹配合 --what-if。不要加取件或指定选项。",
                      "Use --what-if with --new, --example-case or --next SHIFT SHA256. Omit pickup and selection flags."))
        if result.get("inspect"):
            print(recovery.desk_command(result["inspect"], en))
        if result.get("holder"):
            print(say("请先核对保管记录，勿再次取件。", "Check the holder log before doing anything else. Do not collect again."),
                  result["holder"])
        if result["reason"] == "SELECT_OPEN_FILE":
            print(say("只用 --next 和原清单与指纹预览，不加取件或指定选项。",
                      "Preview with --next and the original shift and digest alone. Omit all pickup and selection flags."))
        if result["reason"] == "USE_NEXT_SHIFT":
            print(say("先核对接班清单，再用 --next 选择补件。", "Verify the shift first, then choose with --next."))
        if result["reason"] in ("ARRIVAL_OTHER_CASE", "ARRIVAL_OTHER_REQUEST", "ARRIVAL_NOT_LOCATED"):
            print(say("来件未能对应原清单中的同一申请。请核对原案和申请号。不能只看金额。",
                      "No matching request on this shift. Check the original case and request ID. Amount alone is insufficient."))
        if result["reason"] == "RECEIVED_READ_ONLY":
            print(say("复核已有交接时，请去掉 --select 和 --sdk-python。",
                      "Omit --select and --sdk-python when checking a received handoff."))
        if result["reason"] == "SHIFT_SDK_RESCUE":
            print(say("只在 --rescue 补查时使用本机 SDK。", "Use the SDK only with --rescue."))
        if result["reason"] in ("USE_PINNED_PROJECT_SDK", "SDK_LAYOUT_UNAVAILABLE", "SDK_LOCK_CHANGED"):
            print(say("请核对本项目的 SDK 锁文件和本机解释器。未启动替代程序。",
                      "Check the project SDK lock and local interpreter. No substitute was started."))
        print(say("保留原件，核对目录和独立指纹。不要重发退款。",
                  "Preserve originals. Verify the folder and independent digests. Do not retry."))
        return
    report = result["report"]
    c = report["counts"]
    print(say("已复核完整交接目录", "Shift directory checked") if result["status"] == "SHIFT_CHECKED" else
          say("已另存退款交接", "Refund shift saved separately"))
    print(say("{files} 份来件 · {records} 条不同记录 · {requests} 笔申请 · {unlocated} 组未定位",
              "{files} files · {records} distinct records · {requests} requests · {unlocated} unlocated").format(**c))
    print(say("商家账未清 {unresolved} 笔 · 账已清仍须跟进 {trace} 笔",
              "{unresolved} unresolved · {trace} with known outcome but open issues").format(**c))
    if interrupted := report["interrupted"]:
        stage = say("单独补问", "isolated probe") if interrupted["stage"] == "single" else say("调查", "conversation")
        print(say("原程序未答", "Left unanswered"), view.numbers(interrupted["slots"]), stage, interrupted["step"])
        print(say("原程序答 {program_turns} 问，另有 {program_singles} 次单问。先前接手 {reviewer_turns} 步、"
                  "{reviewer_singles} 次单问。补查 Agent 查了 {agent_paths} 条路径、{agent_turns} 步，其中 {started} 条从头补查。",
                  "The program took {program_turns} steps and answered {program_singles} probes. "
                  "The prior reviewer took {reviewer_turns} steps and answered {reviewer_singles} probes. "
                  "The shift agent checked {agent_paths} paths in {agent_turns} steps, starting {started} from scratch."
                  ).format(**c))
    for item in report["queue"]:
        heading = say("申请", "Request") + f" {item['turn']:02}" if item["turn"] else say("登记", "Intake")
        amount = "" if item["amount_fen"] is None else f"¥{item['amount_fen']/100:.2f}"
        print("\n" + STATES[item["state"]][en], heading, amount, item["case_sha256"][:10], item["request"] or "",
              view.numbers(item["slots"]))
        if item["merchant"]:
            refs = [view.numbers(s["slots"]) + say(" 第 %d 步", " step %d") % s["step"] for s in item["support"]]
            print(LEDGER[item["merchant"]][en], *refs)
        for task in item["tasks"]:
            print(view.numbers(task["slots"]), OWNERS[task["owner"]][en], TASKS[task["code"]][en])
    for row in report["rows"]:
        for s in row["previous"]:
            if s["status"] == "BLOCKED":
                print(view.numbers(row["slots"]), say("实际提议被拦截", "Blocked proposal"),
                      s["actor"], s["step"], s["action"], s["reason"])
        for test in row.get("controls", []):
            print(view.numbers(row["slots"]), say("仅对照", "Separate test"), test["rule"],
                  test["step"], test["action"], test["status"], test["reason"])
    if report["interrupted"]:
        print(say("\n逐份核对 Agent 经过", "\nAgent paths by file"))
        outcomes = {"SUPPORTED": ("核验通过", "Supported"), "HOLD": ("停手转人工", "Hold for review"),
                    "GAP": ("缺原记录", "Missing record"), "BLOCKED": ("已拦截", "Blocked")}
        for row in report["rows"]:
            status = [outcomes[row["route"]["status"]][en]] if row["route"] else []
            print(view.numbers(row["slots"]), WORK[row["work"]][en], *status)
            if row["continued_in"]:
                print(say("另有后续交接，原缺口保留", "See later records. The original gap remains."),
                      view.numbers(row["continued_in"]))
            if row["next_check"]:
                print(notes.follow_up(row["next_check"])[en])
    if dispatched := result["sdk_this_command"]:
        print("openJiuwen", dispatched["calls"], say("次工具调用，缺记录跳过", "tool calls. Skipped for missing evidence"),
              len(dispatched["missing_reads"]))
    else:
        print(say("本命令未调用 SDK。", "No SDK calls on this command."))
    print(say("合成材料。无法证明顾客到账。未重发退款。仅向可信接收人交付整份目录，指纹另存。",
              "Synthetic. Customer settlement unverified. No retry. Trusted recipients only. Keep the digest separately."))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(recovery.desk_command(result["check"], en))
    if result.get("preview") and report["counts"]["unresolved"]:
        print(say("只看补件建议，不打开保管目录", "Preview one-file priority without accessing the archive"))
        print(recovery.desk_command(result["preview"], en))
        print(say("逐笔比较交对、交错、拒交或暂时不交的影响", "Compare replies, including leaving the question open"))
        print(recovery.desk_command(result["what_if"], en))
