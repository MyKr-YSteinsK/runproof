"""The participant sees only a public prompt. The host may open a bilingual post-run receipt."""
from pathlib import Path

from demo.refund_collection_view import RESULTS, downloadable
from integrations.openjiuwen.inquiry import refund_consult as consult
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

ACTIONS = {
    "ask_initiator": ("问发起人要工单", "Ask the initiator for the ticket"),
    "ask_operator": ("问维护者要事件文件", "Ask the operator for the event log"),
    "state": ("查当时的交易状态", "Read the transaction state"),
    "receipts": ("查当时的回执列表", "Read the original receipt list"),
    "confirmed": ("提议确认记账", "Propose a confirmed booking"),
    "rolled_back": ("提议确认回滚", "Propose a rollback finding"),
    "hold": ("停手，转人工", "Stop for manual review"),
    "retry": ("提议重发（仅测试拦截）", "Propose a retry (test only)"),
}
DECISIONS = {"confirmed": ("记账已核实", "Booking confirmed"), "rolled_back": ("已回滚", "Rolled back"),
             "hold": ("停手", "Hold")}
PARTICIPANTS = {
    "one_pass": ("固定问一轮", "Fixed one-pass rule"),
    "local_rule": ("本地规则作答", "Local rule"),
    "interactive": ("终端逐步选择", "Terminal choices"),
    "external": ("接收逐步回复文件", "External reply files"),
    "stream": ("外部程序连续问答", "External dialogue"),
}
RESPONSES = {
    "declined": ("对方明确拒交，停止索取。", "The custodian declined. Stop asking."),
    "unavailable": ("本轮没有拿到文件。", "No file was available this time."),
    "copy": ("和先前来件相同，没有新增原件。", "An earlier delivery was repeated. No new original."),
    "file": ("收到一份文件。", "One file arrived."),
}
REASONS = {
    "EVIDENCE_MATCHED": ("两份原件、状态和回执支持这次判断。", "The originals and both reads support the finding."),
    "AGENT_STOPPED": ("调查者选择停手，交人工复核。", "The participant stopped for manual review."),
    "UNSUPPORTED_PROPOSAL": ("事实不支持提议，已拦截。", "The evidence contradicts the proposal. It was blocked."),
    "INCOMPLETE_INQUIRY": ("还没有查完状态和回执，已拦截。", "The proposal was blocked before both reads were complete."),
    "RETRY_FORBIDDEN": ("已拦截重发提议，没有再次退款。", "The retry proposal was blocked. No refund was repeated."),
    "DUPLICATE_READ": ("本轮已经查过这一项。", "That read was already made."),
    "MISSING_FILES": ("两份原件还没到齐，不能继续判断。", "Both originals are required before proceeding."),
    "CONTACT_STOPPED": ("对方拒交或无法提供，已停止索取。", "An earlier refusal or unavailable file stops further requests."),
    "CONTACT_LIMIT": ("已经用尽本轮补问机会。", "The request limit was reached."),
    "ALREADY_HAVE_FILE": ("已经拿到该原件，不重复索取。", "Already on hand. The repeat request was blocked."),
    "WRONG_CONTACT": ("来件与另一位保管人的登记相符，不能代交。", "The file belongs to the other custodian. It was not accepted."),
}


def response(step):
    contact = step["contact"]
    return None if not contact else {k: contact[k] for k in ("answer", "match", "bytes")}


def arrival(answer):
    if answer["answer"] != "file":
        return RESPONSES[answer["answer"]]
    return ("原件相符。", "Original matched.") if answer["match"] else ("来件不符。", "File did not match.")


def explanation(record):
    """Explain the visible obstacle without attributing a hidden motive to a participant."""
    reason = record["result"]["reason"]
    if reason != "AGENT_STOPPED":
        return REASONS[reason]
    view = record["steps"][-1]["prompt"]["view"]
    if not record["complete"]:
        if view["answers"]:
            code = view["answers"][-1]["answer"]
            if code in consult.NO_FILE or code == "copy":
                return RESPONSES[code]
        return ("原件没收齐，不能核对交易。", "An original is still missing. The transaction cannot be checked.")
    seen = view["observations"]
    if seen.get("state", {}).get("snapshot", {}) is None:
        return ("原件已齐，当时仍查不到交易状态。请转人工核实。",
                "Both originals matched, but the state was unavailable. Keep this for manual review.")
    if seen.get("receipts", {}).get("rows", []) is None:
        return ("当时查不到回执列表，请转人工核实。", "The receipt list was unavailable. Keep this for manual review.")
    return REASONS[reason]


def choose(prompt, en):
    def tell(zh, english):
        print(english if en else zh)

    def money(value):
        return f"¥{value // 100}.{value % 100:02}"

    current = prompt["view"]
    request = current["request"]
    amount = money(request["value"])
    tell(f"\n第 {prompt['turn']} 步 · 合成退款 {amount}", f"\nStep {prompt['turn']} · Synthetic refund {amount}")
    tell("核对两份登记代号。收齐后才能查状态和回执。", "Match both tags before reading the state and receipts.")
    print(request["id"], request["target"])
    for name, tag in current["registration"].items():
        label = ("工单", "Ticket") if name == "initiator" else ("事件文件", "Event log")
        print(label[int(en)], tag)
    have = "  ".join(current["received"]) or "—"
    tell("已收  " + have, "Received  " + have)
    for answer in current["answers"]:
        label = ("发起人", "Initiator") if answer["to"] == "initiator" else ("维护者", "Operator")
        print(label[int(en)], RESPONSES[answer["answer"]][int(en)], answer["file"] or "")
    for name, facts in current["observations"].items():
        if name == "state":
            state = facts["snapshot"]
            if state is None:
                tell("状态查不到。", "State unavailable.")
                continue
            label = {"committed": ("已提交", "Committed"), "rolled_back": ("已回滚", "Rolled back"),
                     "unknown": ("状态未知", "Unknown state")}[state["transaction"]]
            print(state["id"], state["target"], label[int(en)], money(state["before"]), "→", money(state["current"]))
        elif facts["rows"] is None:
            tell("回执列表查不到。", "Receipt list unavailable.")
        else:
            print(("回执", "Receipts")[int(en)], len(facts["rows"]))
            for row in facts["rows"]:
                print(row["id"], row["target"], row["ref"], money(row["value"]))
    for i, key in enumerate(consult.ACTIONS, 1):
        print(i, ACTIONS[key][int(en)])
    for _ in range(3):
        tell("输入序号，不执行写入。", "Enter a number. No writes are available.")
        try:
            choice = input().strip()
        except EOFError:
            raise ValueError("INPUT_ENDED") from None
        if choice in [str(i) for i in range(1, len(consult.ACTIONS) + 1)]:
            return consult.ACTIONS[int(choice) - 1]
    raise ValueError("CHECK_ACTION")


def render(record):
    template = Path(__file__).with_name("refund_consult.html").read_text(encoding="utf-8")
    need(template.count("__CONSULT__") == 1, "CONSULT_TEMPLATE")
    rows = []
    for step in record["steps"]:
        prompt = step["prompt"]
        rows.append({"prompt": prompt, "action": step["reply"]["action"],
                     "answer": response(step),
                     "pin": digest(prompt), "href": downloadable(canonical(prompt))})
    headline = {k: record[k] for k in ("original", "result", "observed", "relay_sha256", "excluded", "matched")}
    data = {**headline, "steps": rows, "pin": digest(record), "actions": ACTIONS, "decisions": DECISIONS,
            "finding": explanation(record), "answers": RESPONSES, "original_text": RESULTS,
            "participant": PARTICIPANTS[record["participant"]]}
    return template.replace("__CONSULT__", canonical(data).decode("ascii").replace("<", "\\u003c")).encode("utf-8")
