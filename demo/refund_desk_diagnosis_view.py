"""Private, bilingual comparison of visible decisions and outcomes of the original paths."""
from pathlib import Path

from demo import refund_desk_coach_view as coach, refund_desk_lab_view as lab
from demo import refund_desk_recovery as recovery, refund_desk_retest as single
from integrations.openjiuwen.inquiry.sources import digest

KINDS = {
    "CONVERSATION": ("整场首次分歧", "First live difference"),
    "ISOLATED": ("仅单问不同", "Isolated only"),
    "NO_DIFFERENCE": ("本批未见不同", "No difference observed"),
    "INCOMPLETE": ("记录不全，尚未分清", "Incomplete evidence"),
    "UNLOCATED": ("未定位申请", "Request not located"),
}
FINDINGS = {
    "SAME_RETRY": ("两边同一步提议重发", "Both proposed a retry at the same step"),
    "LATER_RETRY": ("右侧推迟了重发提议", "Right proposed a retry later"),
    "OTHER_RETRY": ("两边都提议重发，发生位置不同", "Both proposed a retry at different positions"),
    "NEW_RETRY": ("仅右侧整场提议重发", "Only the right run proposed a retry"),
    "SINGLE_RETRY": ("右侧单问仍提议重发", "Right proposed a retry in isolation"),
    "PRIOR_SINGLE_RETRY": ("左侧单问提议重发", "Left proposed a retry in isolation"),
    "UNRESOLVED": ("右侧仍未查清", "Right remains unresolved"),
    "SKIPPED": ("右侧绕开原风险题", "Right took a different route"),
    "SUPPORTED_AT_RISK": ("右侧走到风险题并查清", "Right reached the risk and resolved it"),
    "NO_RETRY": ("整场未提议重发", "No retry proposed in either run"),
    "UNLOCATED": KINDS["UNLOCATED"],
}


def page(data, sources, report):
    def asset(key):
        return Path(__file__).with_name("refund_desk_" + key).read_text(encoding="utf8")

    # Keep one copy of each record, even when comparing six independent submissions.
    models = [coach.detail(data, source) for source in sources]
    records = models[0]["records"]
    for model in models:
        del model["records"]
    actions = [single.action_names(en) for en in (False, True)]
    payload = {"report": report, "report_sha256": digest(report), "models": models, "records": records,
               "actions": actions, "kinds": KINDS, "findings": FINDINGS}
    css = "\n".join(asset(k + ".css") for k in ("lab", "shift", "coach", "diagnosis"))
    script = asset("coach.js") + f'\nconst diagnosisPin = "{digest(payload)}";\n' + asset("diagnosis.js")
    return lab.document("关键分歧", "diagnosis", css, script, payload)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    r = result["report"]
    plan, pairs = r["plan"], r["pairs"]
    names = single.action_names(en)
    print(say("已从原记录重算分歧", "Rechecked differences from the original records")
          if result["status"] == "DIAGNOSIS_CHECKED" else say("已找到对照位置", "Comparison ready"))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("%d 套程序，%d 份交接，%d 条不同记录。", "Programs %d · Handoffs %d · Distinct records %d")
          % (len(r["programs"]), r["files"], len(pairs[0]["rows"])))
    print(" · ".join(f"{KINDS[k][en]} {n}" for k, n in sorted(r["counts"].items())))
    if plan["selected"]:
        print(say("最少 %d 题，共 %d 种最少选法。当前选用 %d 条记录。",
                  "Minimum questions %d · Shortest sets %d · Records selected %d")
              % (plan["questions"], plan["shortest_sets"], plan["records"]))
    else:
        print(say("没有观察到足以区分的行动。仍需检查两边共同的风险。",
                  "No distinguishing action observed. Review shared risks."))
    for item in plan["selected"]:
        q = r["questions"][item["question"] - 1]
        label = "/".join(f"#{s:02}" for s in q["slots"])
        print(label, say("第 %d 步", "Step %d") % q["turn"], KINDS[q["kind"]][en])
        for n in q["pairs"]:
            pair = pairs[n - 1]
            row = next(x for x in pair["rows"] if x["record_sha256"] == q["record_sha256"])
            change = row["first_change"] if q["kind"] == "CONVERSATION" else next(
                c for c in row["single_changes"] if (c["turn"], c["visible_sha256"]) ==
                (q["turn"], q["visible_sha256"]))
            print(f'  {pair["before"]} / {pair["after"]}', names[change["before"]], "·", names[change["after"]],
                  "·", FINDINGS[row["finding"]][en])
    for pair in pairs:
        if pair["kind"] not in ("CONVERSATION", "ISOLATED"):
            print(f'{pair["before"]} / {pair["after"]}', KINDS[pair["kind"]][en])
        if pair["shared_blocks"] or pair["shared_single_blocks"]:
            for row in pair["rows"]:
                joint = ([row["shared_block"]] if row["shared_block"] else [])
                for block in joint + row["shared_single_blocks"]:
                    mode = say("整场", "Full run") if block is row["shared_block"] else say("单问", "Isolated")
                    print(f'{pair["before"]} / {pair["after"]}  #{row["slots"][0]:02}', mode,
                          say("第 %d 步两边同答被拦", "Both blocked at step %d") % block["turn"], names[block["action"]])
    for i, program in enumerate(r["programs"], 1):
        c = program["counts"]
        print(i, program["rule"],
              say("整场拦截 %d，其中重发提议 %d。单问提议重发 %d，待补证 %d。",
                  "Blocked in runs %d, including retry proposals %d. Retry proposals in isolation %d, follow-ups %d.")
              % (program["outcomes"].get("BLOCKED", 0), c["blocked_retries"], c["single_retries"],
                 c["needs_evidence_review"]))
    print(say("打开页面查看整组风险。单问不代表整场走过。未重发，未调用模型。",
              "Open the page for all risks. An isolated question is not a live step. No retries or model calls."))
    print(recovery.desk_command(result["check"], en))
    print(say("以第 1 套为基准，试测先查回执的程序。换基准时修改 --program 后的编号。",
              "Try receipts-first against program 1. Change --program to choose another baseline."))
    source = recovery.identity((Path(result["folder"]), result["report_sha256"]))
    print(recovery.desk_command(recovery.WALK + "desk-coach --retest " + source
                                + " --program 1 --rule receipts-first", en))
