"""Bilingual, offline comparison of two readings of the same descriptions."""
from pathlib import Path

from demo.reading_practice import REASONS
from integrations.openjiuwen.inquiry import offer_citation as deck, offer_citation_replay as replay, offer_policy
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

REFERENCE = "4a97671aff153e5898ce0d0f28f05a3a123edfd0246b90b558a84f24c7d73797"
TEMPLATE = Path(__file__).with_suffix(".html")


def page(report):
    data = {"report": report, "pin": digest(report), "receipt": replay.RECEIPT,
            "reference": report["record_sha256"] == REFERENCE, "reasons": REASONS, "targets": offer_policy.TARGETS,
            "questions": {p.slot: p.ask for p in deck.PAIRS}}
    value = canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    return template.replace("@@DATA@@", value).encode("utf-8")


def check(item, report):
    """A stay-closed result can be identical on two menus. Bind both questions and the actual choice."""
    core = item.copy()
    anchor = core.pop("selection_sha256", None)
    checked = replay.check(core, report)
    readings = report["rows"][checked["number"] - 1]["readings"]
    selection = [item["report_sha256"], readings["quote"]["wire"], readings["source"]["wire"],
                 checked["proposal"], checked["method"], checked["at"]]
    need(anchor == digest(selection), "OTHER_SELECTION")
    return {**checked, "selection_sha256": anchor}


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)

    if choice := result["choice"]:
        scene = deck.scenes()[choice["number"] - 1]
        print(f'#{scene.number} · {offer_policy.TARGETS[scene.slot][int(en)]}')
        print(choice["proposal"], choice["method"], choice["outcome"], choice["status"])
        say(*REASONS[choice["reason"]])
        if choice["marked_clue"] is False:
            say("所选这段没有本题标注的关键字。", "Your passage misses the marked clue.")
        if choice["marks"]:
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
