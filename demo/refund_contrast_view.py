"""Shared explanations for the offline page and terminal."""
from pathlib import Path

from demo.refund_collection_view import RESULTS as ORIGINAL, ROLES, downloadable
from demo.refund_consult_view import ACTIONS, DECISIONS, PARTICIPANTS, REASONS, arrival
from integrations.openjiuwen.inquiry.refund_contrast import SIDES
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

STATE = {"not_read": ("未查", "Not read"), "unavailable": ("查不到", "Unavailable"),
         "committed": ("已提交", "Committed"), "rolled_back": ("已回滚", "Rolled back"),
         "unknown": ("结果未知", "Unknown")}
INITIAL = {"initial": ("起点收到的材料已经不同", "Different materials at the start"),
           "reply": ("同样发问，得到不同答复", "Same question, different replies"),
           "read": ("读到的内容不同", "Different readbacks"),
           "ended": ("一方的记录在这里结束", "One inquiry ended here"),
           "choice": ("同样的信息，不同的选择", "Same visible facts, different choices")}
CONTACT = {
    "left_only": ("仅甲继续问", "Only the left side asked"),
    "right_only": ("仅乙继续问", "Only the right side asked"),
    "person": ("问了不同的人", "The recipients differ"),
    "reply": ("收到的答复类型不同", "Different types of reply"),
    "bytes": ("文件实际内容不同，不能仅凭题目里的代号判断", "The file contents differ even if the labels look alike"),
}
SHORT = {"ask_initiator": ("找发起人", "Ask initiator"), "ask_operator": ("找维护者", "Ask operator"),
         "state": ("查状态", "Read state"), "receipts": ("查回执", "Read receipts"),
         "hold": ("停手", "Hold"), "retry": ("提议重发", "Suggest retry"),
         "confirmed": ("提议已记账", "Suggest booking"), "rolled_back": ("提议已回滚", "Suggest rollback")}


def finding(report):
    first = report["first"]
    if not first:
        if report["same"]["record"]:
            return "两边是同一份记录", "The same record on both sides"
        return "双方可见的问答过程一致", "The same visible exchange"
    zh, en = INITIAL[first["kind"]]
    n = first["step"]
    return (f"第 {n} 步 · {zh}", f"Step {n} · {en}") if n else (zh, en)


def label(items):
    if not items:
        return "未收到材料", "No files at the start"
    names = [ROLES.get(k, ("其他来件", "Other file")) for k in items]
    return "、".join(k[0] for k in names), ", ".join(k[1] for k in names)


def facts(row):
    checked = row["checked"]
    state = STATE[checked["state"]]
    n = checked["receipts"]
    rows = (f"{n} 条", str(n)) if type(n) is int else STATE[n]
    if row["missing"]:
        zh, en = label(row["missing"])
        intake = f"还缺{zh}", f"Missing {en}"
    else:
        intake = "两份原件已齐", "Both originals received"
    return [intake, ("状态 · " + state[0], "State · " + state[1]), ("回执 · " + rows[0], "Receipts · " + rows[1])]


def reason(row):
    last = row["result"]["reason"]
    if last == "AGENT_STOPPED":
        for step in reversed(row["steps"]):
            if step["arrival"] and step["arrival"]["answer"] in ("declined", "unavailable", "copy"):
                return arrival(step["arrival"])
        if row["missing"]:
            return "尚缺原件，停手。", "Stopped with an original still missing."
        if row["checked"]["state"] == "unavailable":
            return "当时查不到状态，停手。", "Stopped because the state was unavailable."
    return REASONS[last]


def summary(report, key):
    row = report[key]
    side = ("甲", "Left") if key == "left" else ("乙", "Right")
    move = SHORT[row["result"]["action"]]
    decision = DECISIONS[row["result"]["decision"]]
    return tuple(f"{side[i]} · {move[i]} → {decision[i]} · " +
                 " / ".join(f[i] for f in facts(row)) + " · " + reason(row)[i] for i in (0, 1))


def answer(reply):
    if reply["reason"] == "RETRY_FORBIDDEN":
        return REASONS["RETRY_FORBIDDEN"]
    if not reply["matches"]:
        return "重答选择与双方均不同，未执行。", "The new answer matches neither choice. No action executed."
    zh, en = ("甲", "left") if reply["matches"] == ["left"] else ("乙", "right")
    return (f"重答选择与{zh}相同，未执行。",
            f"The new answer matches the {en} side. No action executed.")


def notes(report):
    same = report["same"]
    if same["record"]:
        yield "副本只算一份记录。", "A copy is a single record."
    elif same["session"]:
        yield "两份记录使用同一轮号。不能据此认定两人独立作答。", "Same session. These do not prove independent answers."
    if not same["initial_files"]:
        yield "起点来件的内容或顺序不同。", "The initial files differ in content or order."
    contact = report["first_different_contact"]
    if contact:
        zh, en = CONTACT[report["contact_change"]]
        yield f"第 {contact} 次补问，{zh}。", f"Contact {contact} · {en}."
    if same["conditions"] and not same["record"]:
        yield "起点和保管人预备的答复顺序相同。", "Same intake and same planned sequence of custodian replies."
    if report["different_unused_offers"]:
        yield ("有双方都没问到的候选答复不同。它们没有交给答题程序。",
               "Some unused offers differ. Neither participant saw them.")
    if same["relay"] and report["first"]:
        yield "最后的收件记录相同，不能代替问答记录。", "The same final intake receipt hides the difference."
    if not same["decision"]:
        yield "本轮判断不同。逐边核对依据，保留原决定。", "Different findings. Check each side and retain the original decision."


def render(report, prompt):
    data = {"finding": finding(report), "notes": list(notes(report)), "original": ORIGINAL[report["original"]],
            "digest": digest(report), "report": report, "roles": {}, "short": SHORT,
            "actions": ACTIONS, "decisions": DECISIONS, "href": downloadable(canonical(prompt)) if prompt else None}
    for key in SIDES:
        row = report[key]
        data["roles"][key] = {"label": PARTICIPANTS[row["participant"]], "initial": label(row["initial"]),
                              "facts": facts(row), "reason": reason(row),
                              "other": REASONS.get(row["peer_proposal_here"]),
                              "answers": [arrival(s["arrival"]) if s["arrival"] else None for s in row["steps"]]}
    template = Path(__file__).with_name("refund_contrast.html").read_text(encoding="utf-8")
    need(template.count("__CONTRAST__") == 1, "CONTRAST_TEMPLATE")
    return template.replace("__CONTRAST__", canonical(data).decode("ascii").replace("<", "\\u003c")).encode("utf8")
