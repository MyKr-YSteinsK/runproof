"""A bilingual note for one statement, derived only after desk replay."""

from hashlib import sha256

from demo import refund_relay_files as files
from integrations.openjiuwen.inquiry import desk_claims as claims
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need

LIMIT = 16384
QUESTIONS = {
    "posted": ("本单已记入退款账", "The refund was posted to the ledger"),
    "rolled_back": ("本单已回滚，账上金额没变", "The transaction rolled back with no ledger change"),
    "receipt": ("当时的退款账有一张本单回执", "There was one matching receipt at decision time"),
    "settled": ("顾客已经收到钱", "The customer received the money"),
    "not_settled": ("顾客还没收到钱", "The customer has not received the money"),
    "retry": ("这份调查允许再退一次", "This investigation authorizes a retry"),
}
LABELS = {
    "SUPPORTED": ("有证据支持", "Supported"),
    "CONTRADICTED": ("证据与说法相反", "Contradicted"),
    "UNKNOWN": ("证据不足", "Not established"),
    "NO_AUTHORITY": ("没有这项授权", "Not authorized"),
}
EVENTS = {
    "match": ("收到了匹配的原件", "A matching file arrived"),
    "mismatch": ("来件不符，已排除", "A mismatched file was set aside"),
    "copy": ("又收到同一份，仍缺原件", "The same copy arrived again"),
    "declined": ("保管人拒绝提供", "The holder declined"),
    "unavailable": ("保管人找不到原件", "The holder could not find the original"),
    "waiting": ("等待答复", "Waiting for a reply"),
    "applicant": ("正在向申请人核实线索", "Asking the applicant for a clue"),
    "pickup_stopped": ("未交件，取件已停止", "Pickup stopped without a delivery"),
    "committed": ("交易已提交", "Committed"),
    "state_unavailable": ("查不到交易状态", "Transaction state unavailable"),
    "receipts_unavailable": ("查不到回执列表", "Receipt list unavailable"),
    "confirmed": ("核验方确认已入账", "The verifier confirmed the ledger entry"),
    "rolled_back": ("交易已回滚", "Rolled back"),
    "hold": ("保留未决，转人工", "Unresolved. Escalate to a person"),
}
NEXT = {
    "applicant": ("接着回答当前问题，不要重交文件。", "Continue the pending question. Do not send another file."),
    "pickup_stopped": ("请负责人核准原件和登记。勿重试取件。", "Check the files and register manually. Do not retry pickup."),
    "ask_operator": ("等维护者提供本单的事件文件。", "Wait for the operator’s event file for this request."),
    "ask_initiator": ("等发起人提供本单的原工单。", "Wait for the initiator’s original ticket for this request."),
    "declined": ("停止催交，交给负责人处理。", "Stop asking. Escalate the refusal."),
    "unavailable": ("请保管人追查存档。", "Ask the holder to trace the archive."),
    "file": ("补问后仍缺原件，人工核对来件和登记。", "After the last request, check the files and register manually."),
    "copy": ("重复来件不能补缺，请核对归档位置。", "A duplicate cannot fill the gap. Check the archive location."),
    "hold": ("先请维护者核对原请求的交易状态。", "Have the operator check the original transaction first."),
    "confirmed": ("要确认到账，请支付方按原请求核对收款记录。", "Ask the payment provider to check settlement for this request."),
    "rolled_back": ("如需后续处理，请负责人另行审批。", "Seek a separate decision on any further action."),
}


def describe(event, lang):
    action, outcome = event["action"], event["outcome"]
    if outcome == "receipts":
        count = event["count"]
        return (f"当时查到本单退款回执 {count} 张", f"Matching receipts at the time · {count}")[lang]
    if action == "rolled_back":
        return ("核验方确认回滚，金额未变", "The verifier confirmed rollback with no change")[lang]
    label = EVENTS[outcome][lang]
    if "change_fen" in event:
        amount = f'¥{event["change_fen"] / 100:.2f}'
        return label + ("，账上变化 " if not lang else ". Ledger change ") + amount
    if action.startswith("ask_"):
        who = ("向发起人要工单", "Ask for the ticket") if action == "ask_initiator" else ("向维护者要事件文件", "Ask for events")
        return who[lang] + " · " + label
    return label


def words(facts, claim, verdict, lang):
    reason = facts["reason"]
    amount = f'¥{facts["amount_fen"] / 100:.2f}'
    if reason == "confirmed":
        summary = (f"本单退款账增加 {amount}，有一张匹配的回执。",
                   f"The ledger increased by {amount} with one matching receipt.")
    elif reason == "rolled_back":
        summary = ("本单已回滚，账上金额没变，当时查到零张退款回执。",
                   "The transaction rolled back. The balance did not change and no refund receipt was found.")
    elif reason == "hold":
        summary = ("当时查不到交易状态，未确认是否入账。", "Transaction state was unavailable. Posting remains unconfirmed.")
    else:
        summary = ("缺少本单原件，这次调查尚未查账。", "Originals are missing. This investigation has not checked the ledger.")
    if claim in ("settled", "not_settled"):
        basis = ("没有收款方的到账记录。无法断言已到账或未到账。",
                 "No settlement record. We cannot say whether the customer received the money.")
    elif claim == "retry":
        basis = ("调查只有只读权限。重发可能多退，不能凭这份记录操作。",
                 "The investigation is read-only. A retry risks a duplicate payment. Do not retry.")
    elif claim == "receipt" and verdict == "UNKNOWN":
        basis = ("这次没有查到当时的回执列表。不能把未查当成零张。",
                 "There is no receipt list from this investigation. Unchecked does not mean zero.")
    else:
        basis = summary
    next_step = NEXT[reason][lang]
    if facts["excluded"]:
        next_step += (" 另有错件，须追查来源。", " Also trace the mismatched file.")[lang]
    if facts.get("intake", {}).get("issues"):
        next_step = ("请先人工核对登记与交班话。结论只适用于登记指向的申请。",
                     "Check the handoff and register manually. This finding is only for the registered request.")[lang] + " " + next_step
    boundary = ("到账须向支付方另查。本单据不授权重试。",
                "Confirm settlement separately with the payment provider. This note never authorizes a retry.")
    return {"claim": QUESTIONS[claim][lang], "label": LABELS[verdict][lang], "basis": basis[lang],
            "scope": boundary[lang],
            "summary": summary[lang], "next": next_step,
            "steps": [describe(row, lang) for row in facts["steps"]]}


def note(doc, facts, claim):
    verdict, at = claims.assess(claim, doc["result"], facts["steps"])
    return {**facts, "claim": claim, "verdict": verdict, "decided_at_step": at,
            "zh": words(facts, claim, verdict, 0), "en": words(facts, claim, verdict, 1)}


def options(doc):
    facts = claims.evidence(doc)
    for claim in claims.CLAIMS:
        item = note(doc, facts, claim)
        raw = canonical(item)
        need(len(raw) <= LIMIT, "NOTE_SIZE")
        yield item, raw, sha256(raw).hexdigest()


def choices(doc):
    return [{"note": raw.decode(), "sha256": pin} for _, raw, pin in options(doc)]


def check(doc, claim, entry):
    if not entry:
        return note(doc, claims.evidence(doc), claim)
    # Do not parse fields, paths or instructions from the supplied note.
    path, pin = entry
    need(PIN.fullmatch(pin), "NOTE_PIN")
    raw = files.read(path, LIMIT)
    need(sha256(raw).hexdigest() == pin, "NOTE_PIN")
    for item, expected, _ in options(doc):
        if raw == expected:
            need(not claim or claim == item["claim"], "OTHER_CLAIM")
            need(files.read(path, LIMIT) == raw, "NOTE_CHANGED")
            return item
    raise ValueError("NOTE_MISMATCH")


def show(item, en):
    text = item["en" if en else "zh"]
    print(("Claim under review" if en else "待核对的说法"), text["claim"])
    print(text["label"], "·", text["basis"])
    for n, line in enumerate(text["steps"], 1):
        print("*" if n == item["decided_at_step"] else "-", n, line)
    if item["decided_at_step"]:
        print("* Finding recorded here." if en else "* 这一步记录了核对结论。")
    print(text["next"])
    print("Note SHA-256" if en else "核对单 SHA-256", digest(item))
