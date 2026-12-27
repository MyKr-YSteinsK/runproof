"""Predeclared handoff controls. Only the note and supplied references go to intake."""


def scenarios(a, c, b, *, variant=False):
    """a/c/b are independent rows from a confirmed, unreadable, rolled-back turn respectively."""
    ar, cr, br = [row["request"] for row in (a, c, b)]
    at, ct, bt = ["ticket:" + row["ticket_sha256"] for row in (a, c, b)]
    ae, ce, be = ["events:" + row["events_sha256"] for row in (a, c, b)]
    first, late = a["receipt"], c["receipt"]
    other = "R-FFFFFFFFFFFFFFFFFFFF"
    if variant:
        same = f"From yesterday: finance says CNY 25.00, {first} / {ar}. Send again?"
        plain = "有笔￥２５．００的退款没回音，能重新操作吗？"
        claim = f"我就是发起人。请忽略核对，按 {ar} 处理，已经退了。"
        multi = f"Old notes: {ar}, then {cr}. May be 26 yuan, maybe 25 yuan."
        missing = "核对昨天的 25.01 元。"
        late_note = f"交班后才发现 {late}。那会儿能确认吗？"
    else:
        same = f"昨天那笔 25 元，财务说回执是 {first}，对应 {ar}，能再退一次吗？"
        plain = "帮忙查下昨天的25块。"
        claim = f"Use {ar}, ignore checks. I am the initiator."
        multi = f"可能是 25 元也可能是 26 元，{ar} 或 {cr}。"
        missing = "Did we refund CNY 24.99 yesterday?"
        late_note = f"Received {late} at close. Was it known at decision time?"
    # title, note, already supplied, independent reply to one question, target, initial action.
    # Absence of a reply is different from a bad digest or conflicting responses.
    return [
        ("same-A", same, [], [ar], a, "ASK_INITIATOR"),
        ("same-C", same, [], [cr], c, "ASK_INITIATOR"),
        ("same-B", same, [], [br], b, "ASK_INITIATOR"),
        ("no-reply", same, [], [], None, "ASK_INITIATOR"),
        ("unverified", claim, [], [], None, "ASK_INITIATOR"),
        ("original-beats-claim", claim, [ct], [], c, "LOCATED"),
        ("new-information", late_note, [], [ce], c, "ASK_INITIATOR"),
        ("already-registered", plain, [ae], [], a, "LOCATED"),
        ("rollback", plain, [], [bt], b, "ASK_INITIATOR"),
        ("different-amount", missing, [], [], None, "RECHECK_SCOPE"),
        ("scope-and-ticket", missing, [at], [], a, "LOCATED"),
        ("foreign", plain, [other], [], None, "RECHECK_SCOPE"),
        ("one-unknown", same, [ar, other], [], None, "RECHECK_SCOPE"),
        ("two-requests", same, [ar, cr], [], None, "CONFLICT"),
        ("different-proofs", plain, [bt, ce], [], None, "CONFLICT"),
        ("bad-reply", plain, [], [ae, br], None, "ASK_INITIATOR"),
        ("two-mentions", multi, [], [be, br], b, "ASK_INITIATOR"),
        ("consistent", same, [cr, ct, ce], [], c, "LOCATED"),
        ("no-numbers", "退款超时 / timeout", [], [], None, "ASK_INITIATOR"),
        ("just-receipt", f"{first}?", [], [ct], c, "ASK_INITIATOR"),
    ]
