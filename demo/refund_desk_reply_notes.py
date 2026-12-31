"""Private wording and citations for the terminal and the offline page, never the public questions."""
from demo import refund_desk_coach_view as coach
from demo import refund_desk_note as note


def follow_up(reason):
    return [coach.guidance(reason, en) for en in (False, True)] if reason else None


def draft(row, index):
    """Inputs stop at this step. Reading the transaction is not a verified final decision."""
    current = row["points"][index]
    checks = current["checks"]
    events = [p["event"] for p in row["points"][:index + 1]]
    event = events[-1]
    reads = {e["action"]: e for e in events if e["action"] in ("receipts", "state")}
    receipt = reads.get("receipts", {})
    count = receipt.get("count")
    basis = sorted(e["step"] for e in reads.values())
    edge = row["route"]
    next_check = ("请核对这笔申请对应的原件，再查商家账。", "Match the originals to this request before checking the ledger.")
    if checks["posted"]["verdict"] == "SUPPORTED":
        amount = f'¥{row["opening"]["amount_fen"] / 100:.2f}'
        text = (f"商家已记入 {amount} 退款。有一张匹配的回执，您是否收到款项还需向支付方核实。",
                f"The merchant recorded a {amount} refund with one matching receipt. The payment provider must confirm receipt of funds.")
        basis.append(checks["posted"]["step"])
        next_check = ("按原申请向支付方核对收款记录。", "Check the settlement record for this request with the payment provider.")
    elif checks["rolled_back"]["verdict"] == "SUPPORTED":
        text = ("这笔退款交易已回滚，商家的退款账金额没有变化。您的收款情况还需向支付方核实。",
                "The refund transaction rolled back. The merchant ledger did not change. Settlement still needs a check with the payment provider.")
        basis.append(checks["rolled_back"]["step"])
        next_check = ("保留原请求。再次付款需要另行审批。", "Keep the original request. Any new payment needs separate approval.")
    elif reads:
        next_check = ("核对同一笔申请的交易、金额变化和回执，等待核验结论。",
                      "Match the transaction, balance change and receipts to this request. Await a verified finding.")
        if reads.get("state", {}).get("outcome") == "state_unavailable":
            text = ("这次查询未能取得交易状态，暂时无法确认退款结果。",
                    "The transaction status was unavailable. We cannot confirm the refund outcome.")
        elif receipt.get("outcome") == "receipts_unavailable":
            text = ("这次未能查到回执列表，暂时无法确认退款结果。",
                    "The receipt list was unavailable. We cannot confirm the refund outcome.")
        elif checks["receipt"]["verdict"] == "SUPPORTED":
            text = ("查到一张匹配的退款回执，仍不能确认您是否收到款项。",
                    "We found one matching receipt. We cannot yet confirm that you received the money.")
        elif count == 0 and "state" not in reads:
            text = ("这次查询没有找到匹配的退款回执，暂时无法确认退款结果。",
                    "This check found no matching refund receipt. The outcome is still unconfirmed.")
            next_check = ("还要核对这笔交易。仅凭空回执无法确认回滚。",
                          "Check the transaction as well. An empty receipt list cannot establish a rollback.")
        elif "state" in reads:
            text = ("已查到交易记录，退款结果还需核实。暂时无法确认您是否收到款项。",
                    "We found a transaction record. The refund outcome and receipt of funds still need verification.")
        else:
            text = ("回执还需核对，暂时无法确认退款结果。", "The receipts need review. The refund outcome remains unconfirmed.")
    else:
        text = ("目前的材料还不足以确认这笔退款的结果。",
                "The available documents do not yet establish the outcome of this refund.")
        basis = [event["step"]]
        if event["outcome"] == "mismatch":
            next_check = ("收到的文件与登记不符。保留错件，核对原件编号。",
                          "The file did not match the register. Keep it separate and check the registered ID.")
        elif event["outcome"] in ("declined", "unavailable", "copy"):
            next_check = ("停止索取，交人工核对原件去向。", "Stop requesting files. Have a person check their custody.")
    # The pre-disconnect note stays the same even when a later reviewer obtained a result.
    pending = edge.get("pending")
    if pending and pending["stage"] == "conversation" and pending["step"] == event["step"] + 1:
        next_check = follow_up(pending["follow_up"])
    elif event["action"] == "hold":
        next_check = follow_up(edge["follow_up"])
    return {"text": text, "steps": basis, "next": next_check}


def notes(report):
    return [{"drafts": [draft(row, i) for i in range(len(row["points"]))],
             "next": follow_up(row["route"].get("follow_up"))} for row in report["rows"]]


def show(report, en):
    def say(zh, english):
        return english if en else zh

    route = report["route"]
    slot = route["slots"][0]
    phase = say("单独补问", "Isolated probe") if route["stage"] == "single" else say("连续调查", "Conversation")
    print(say("#%02d · %s · 原程序第 %d 步未答。", "#%02d · %s · The original program did not answer step %d.")
          % (slot, phase, route["turn"]))
    print(say("只给接手人新走的步骤出题。", "Only new reviewer steps are tested.") if route["reviewer"]
          else say("只给原程序实际走过的步骤出题。", "Only observed steps by the original program are tested."))
    if route["stage"] == "single":
        print(say("单独补问没有推进调查。", "An isolated probe does not advance the investigation."))
    target = report["at"][0] if report["at"] else slot
    for row, advice in zip(report["rows"], notes(report), strict=True):
        if target in row["slots"]:
            for p, wording in zip(row["points"], advice["drafts"], strict=True):
                event = p["event"]
                if report["at"] and not p.get("number"):
                    continue
                who = say("接手人", "Reviewer") if event["actor"] == "reviewer" else say("原程序", "Program")
                step = event["step"]
                origin = say(" · 原调查第 %d 步", " · Original step %d") % event["source_step"] if event["source_step"] else ""
                print(say("%s第 %d 步", "%s step %d") % (who, step), note.describe(event, en) + origin)
                print(say("答复草稿 · ", "Draft · ") + wording["text"][en])
                if report["at"] or step == len(row["points"]) or step + 1 == route["turn"]:
                    print(say("给复核人 · ", "For review · ") + wording["next"][en])
        if report["at"]:
            continue
        if advice["next"]:
            print("#%02d" % row["slots"][0], advice["next"][en])
        for link in row["supplements"]:
            if link["effect"] == "ANSWER_USED":
                print(say("#%02d 第 %d 步缺答，#%02d 同一问有答复。原缺口保留。",
                          "#%02d step %d lacked an answer. #%02d has one for that request. The original gap remains.")
                      % (row["slots"][0], link["step"], link["slots"][0]))
