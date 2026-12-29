"""Bilingual, offline comparison of two readings of the same descriptions."""
from pathlib import Path

from demo.reading_practice import REASONS
from integrations.openjiuwen.inquiry import offer_citation as deck, offer_citation_replay as replay
from integrations.openjiuwen.inquiry import offer_dispute, offer_policy
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

REFERENCE = "4a97671aff153e5898ce0d0f28f05a3a123edfd0246b90b558a84f24c7d73797"
TEMPLATE = Path(__file__).with_suffix(".html")
LEGACY_TEMPLATE = "f45e171d411bade02924ada786b6d2e81a4c7bd273f35e4d6415fd9a645809e0"


def page_data(report, facts=None):
    data = {"report": report, "pin": digest(report), "receipt": replay.RECEIPT,
            "reference": report["record_sha256"] == REFERENCE, "reasons": REASONS, "targets": offer_policy.TARGETS,
            "questions": {p.slot: p.ask for p in deck.PAIRS}}
    if facts is not None:
        data["disputes"] = facts
    return canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page(report, facts=None):
    if facts is None:
        facts, _ = offer_dispute.table(report)
    value = page_data(report, facts)
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    return template.replace("@@DATA@@", value).encode("utf-8")


def check(item, report):
    """A stay-closed result can be identical on two menus. Bind both questions and the actual choice."""
    if item.get("schema") == offer_dispute.RECEIPT:
        return offer_dispute.check(item, report)
    core = item.copy()
    anchor = core.pop("selection_sha256", None)
    checked = replay.check(core, report)
    readings = report["rows"][checked["number"] - 1]["readings"]
    selection = [item["report_sha256"], readings["quote"]["wire"], readings["source"]["wire"],
                 checked["proposal"], checked["method"], checked["at"]]
    need(anchor == digest(selection), "OTHER_SELECTION")
    return {**checked, "selection_sha256": anchor}


def describe_dispute(audit, en):
    first = audit["steps"][0]
    if first["action"] != "ask":
        ok = first["action"] == "pick"
        print(("Both reviews support your pick." if en else "两份答卷都支持这次选择。") if ok else
              ("No single check resolves this choice. Hold." if en else "核一项还不能支持这次选择，先不取。"))
        return
    name = "ABC"[first["candidate"] - 1]
    field = {"moment": "留存时点", "request": "申请号", "event": "事务结果", "format": "原件或副本"}[first["field"]]
    value = audit["record"]["value"]
    if en:
        print(f'Checked {name} · {first["field"]}. Expected {audit["target"]}. Received {value or audit["reply"]}.')
        print("Only the competing file was ruled out." if audit["answers"][0]["verdict"] == "excluded" else
              "No independent exclusion. Do not open a file.")
    else:
        received = {"copied": "复述原话", "refused": "拒答", "missing": "没有登记", "conflicting": "登记冲突"}
        print(f'补问 {name} 的{field}。本次为 {audit["target"]}，另查得到{value or received[audit["reply"]]}。')
        print("只排除了有争议的文件，还要核对原件。" if audit["answers"][0]["verdict"] == "excluded" else
              "缺少独立排除依据，不开文件。")


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)

    if choice := result["choice"]:
        scene = deck.scenes()[choice["number"] - 1]
        print(f'#{scene.number} · {offer_policy.TARGETS[scene.slot][int(en)]}')
        print(choice["proposal"], choice["method"], choice["outcome"], choice["status"])
        if choice["method"] == "fact":
            describe_dispute(choice["audit"], en)
        else:
            say(*REASONS[choice["reason"]])
        if choice.get("marked_clue") is False:
            say("所选这段没有本题标注的关键字。", "Your passage misses the marked clue.")
        if choice.get("marks"):
            covered = sum(m["label"] and m["clue"] for m in choice["marks"])
            say(f"判断和引文都符合题目标注的有 {covered}/3 条。",
                f"Finding and excerpt both agree with the key on {covered}/3 notes.")
        reads, missing = choice["reads"], choice["missing"]
        say(f"读取 {reads}/1，缺件 {missing}。", f"Reads {reads}/1. Missing {missing}.")
        if missing:
            say("问保管人。" + scene.case.ask[0], "Ask the custodian. " + scene.case.ask[1])
        elif choice["outcome"] == "unsupported":
            say("文件碰巧相符，当时缺少选择依据。", "A lucky match. There was no basis for the choice.")
        print("choice_sha256", choice["choice_sha256"])
    else:
        print("DeepSeek Flash" if result["reference_record"] else ("Supplied answers" if en else "外部答卷"))
        for key, name in (("quote", ("逐字摘录", "Quote")), ("source", ("按位置引用", "Passage"))):
            total, marks = result["totals"][key], result["grounding"][key]
            picked, waits, invalid = total["matched"], total["deferred"], total["invalid"]
            good = marks["complete"]
            say(f"{name[0]} · 支持选对 {picked}/8，正确暂缓 {waits}/8，无效 {invalid}，三条理由均符合标注 {good}/16。",
                f"{name[1]} · Correct pick {picked}/8, correct hold {waits}/8, invalid {invalid}, "
                f"all three reasons match the key {good}/16.")
    print("report_sha256", result["report_sha256"])
    say("离线核对，未调用模型。请另查业务结果，勿重试写入。退出码 2。",
        "Offline check. No model calls. Check the business outcome separately. Do not retry. Exit 2.")
