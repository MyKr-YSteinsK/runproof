"""A portable private desk view. Only questions.json is for the answering program."""
from pathlib import Path

from demo import refund_desk_lab_view, refund_desk_note as note, refund_desk_recovery as recovery
from integrations.openjiuwen.inquiry.sources import digest

STATUS = {**note.LABELS, "MISSING_STEP": ("未引步骤", "No citation"),
          "WRONG_STEP": ("引错步骤", "Wrong citation"), "OMITTED": ("漏说", "Omitted")}
CLAIMS = {**note.QUESTIONS, "receipt": ("当时查到一张本单退款回执", "One matching receipt was found")}


def detail(items, report, paper, responses):
    records = {digest(item.record): item.record for item in items}
    return {"report": report, "report_sha256": digest(report), "records": records,
            "paper": paper, "responses": responses, "status": STATUS, "claims": CLAIMS,
            "events": [[tuple(note.describe(p["event"], i) for i in range(2)) for p in row["points"]]
                       for row in report["rows"]]}


def page(items, report, paper, responses):
    def source(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf-8")

    css = source("lab.css") + "\n" + source("reply.css")
    script = source("reply.js") + (
        '\nmountReply(document.getElementById("reply"), JSON.parse(document.getElementById("trace").textContent),'
        ' location.hash === "#en");')
    return refund_desk_lab_view.document("答复核对", "reply", css, script, detail(items, report, paper, responses))


def show(result, en):
    report = result["report"]
    counts = report["counts"]

    def say(zh, english):
        return english if en else zh

    print(say("已复核答复核对页", "Reply review checked") if result["status"] == "REPLY_CHECKED"
          else say("已生成答复核对页", "Reply review created"))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("%d 份交接，%d 条不同记录，未定位 %d 条。共 %d 步，本轮选出 %d 题。",
              "Handoffs %d · Distinct records %d · Unlocated %d · Steps %d · Selected questions %d")
          % tuple(counts[k] for k in ("files", "records", "unlocated", "steps", "questions")))
    if report["at"]:
        print(say("仅问第 %02d 份的第 %d 步。", "Only handoff #%02d, step %d.") % tuple(report["at"]))
    if report["received"]:
        for side, sheet in enumerate(report["received"], 1):
            summary = sheet["counts"]
            print(say("答卷 %d · 有据且引对 %d 句，缺证、相反或越权 %d 句，引用有误 %d 句，漏说 %d 句，未作陈述 %d 题。",
                      "Sheet %d · Backed %d · Unsupported %d · Citation issues %d · Omitted %d · Silent questions %d")
                  % (side, *(summary[k] for k in ("supported", "unsupported", "citations", "omitted", "silent_questions"))))
            for row in report["rows"]:
                for point in row["points"]:
                    if point.get("number") in sheet["flagged"]:
                        for finding in sheet["findings"][point["number"] - 1]:
                            if finding["status"] != "SUPPORTED":
                                slot = (report["at"] or row["slots"])[0]
                                key = finding["claim"]
                                line = [say("第 %d 题 · #%02d 第 %d 步", "Question %d · #%02d step %d")
                                        % (point["number"], slot, point["event"]["step"]),
                                        CLAIMS[key][en], STATUS[finding["status"]][en]]
                                if finding["cited"]:
                                    line.append(say("引用第 %d 步", "cited step %d") % finding["cited"])
                                if proof := point["checks"][key]["step"]:
                                    line.append(say("依据在第 %d 步", "see step %d") % proof)
                                print(" · ".join(line))
        if diff := report["comparison"]:
            print(say("说法或引用变化的题号", "Changed statements or citations at questions"),
                  ", ".join(map(str, diff["changed"])) or say("无", "None"))
    elif result.get("questions"):
        print(say("尚未收答。仅把此题单与另传的指纹交给程序。整组会包含不同时点，需要隔离时另用 --at 单独出题。",
                  "No answers yet. Share only this handout and a separate digest. Use --at for one isolated step."))
        print(result["questions"], report["questions_sha256"], sep="\n")
        print(say("可先让本机示例按证据作答，另存新文件。", "Run the local example to create a separate answer file."))
        print(result["answer"])
        print(say("换成答卷路径和指纹，比较两版时重复 --answers。", "Supply the answer path and digest. Repeat --answers to compare."))
        print(recovery.desk_command(result["attach"], en))
    else:
        print(say("没有已定位的退款。先核对申请号与批次。", "No located request. Check the request and batch first."))
    if report["original_review"]:
        print(say("原调查仍需复核。", "The original investigation still needs review."))
    print(say("账上记录不能证明顾客到账。未发消息，未重发退款，模型请求 0 次。",
              "The ledger does not prove settlement. No messages, retries or model requests."))
    print(say("保留整份目录，另存以下核对命令。收件后先核对再打开页面。",
              "Keep the full private folder. Save this command separately. Verify before opening a received page."))
    print(recovery.desk_command(result["check"], en))


def stopped(outcome, en):
    print("Check stopped" if en else "核对中止", outcome["reason"])
    for key, zh in (("file", "文件"), ("side", "答卷序号"), ("answer", "题号"), ("slot", "交接位置"), ("step", "步骤")):
        if outcome[key]:
            print(key if en else zh, outcome[key])
    if outcome.get("inspect") or outcome.get("recovery"):
        recovery.explain(outcome, en)
    elif outcome["reason"] == "REPLY_POSITION":
        print("Use --at SLOT STEP on an existing source. Count from 1." if en else
              "从已有原案、交接、整组或实验台出题时使用 --at 位置 步骤。两者都从 1 开始。")
    elif outcome["reason"] == "OUTPUT_EXISTS":
        print("Keep the existing folder. Choose a new destination." if en else "保留原目录，另选新的输出位置。")
    elif outcome["file"]:
        print("Keep the originals. Check the named file against the full folder and its independent digest. "
              "Do not mix files from different rounds." if en else
              "保留原件。请用完整目录和另行取得的指纹核对上面的文件，不要从其他轮次拼补。")
    elif outcome["stage"] == "reply" or outcome["reason"].startswith("REPLY_"):
        print("Use the unanswered folder, its original handout and one or two complete sheets in order." if en else
              "保留原件。核对未收答的原目录、本轮题单和一至两份完整有序答卷。")
    else:
        print("Check the originals and the independent digests. Do not retry." if en else
              "请核对原目录、原件和另行取得的指纹。勿重发退款。")
