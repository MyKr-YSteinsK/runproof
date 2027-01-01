"""Readable retest results. The private page embeds the checked conversations, not an input path."""
from pathlib import Path

from demo import refund_desk_coach_view as coach, refund_desk_lab_view as lab
from demo import refund_desk_recovery as recovery, refund_desk_retest as single
from integrations.openjiuwen.inquiry.sources import digest

CHANGE = {
    "STILL_SUPPORTED": ("两版整场结论都有依据", "Both full runs ended with supported conclusions"),
    "GAINED_SUPPORT": ("新版查清了", "Now supported"),
    "LOST_SUPPORT": ("原来能查清，新版未查清", "Lost a supported result"),
    "NEW_BLOCK": ("新版提议被拦", "Newly blocked"),
    "SHARED_BLOCK": ("原处仍被拦", "Still blocked at the same step"),
    "LATER_RETRY": ("改答后仍提议重发", "Retry proposed later"),
    "CHANGED_BLOCK": ("改答后仍被拦", "Different proposal still blocked"),
    "OTHER_BLOCK": ("换路后仍被拦", "Blocked on another path"),
    "REACHED_SUPPORTED": ("走到原处，改答后查清", "Reached the old stop and resolved it"),
    "AVOIDED_SUPPORTED": ("换路查清，原处未复测", "Resolved on a different path"),
    "BLOCK_TO_WAIT": ("未再被拦，仍未查清", "No block, still unresolved"),
    "PENDING": ("仍需核对", "Review needed"),
    "NEW_GAP": ("新路线缺少记录", "Missing record on new path"),
    "UNLOCATED": ("尚未定位申请", "Request not located"),
}
ISSUE = {
    "NEW_BLOCK": ("同一单问，新版被拦", "New rejection on a shared question"),
    "UNOBSERVED_BEFORE": ("新版被拦，原版没答过这题", "Blocked, no matching old answer"),
    "SHARED_BLOCK": ("同一答复仍被拦", "Same blocked answer"),
    "CHANGED_BLOCK": ("换了答复仍被拦", "Changed answer still blocked"),
    "NOT_RETESTED": ("原单问被拦，新版缺答", "Missing retest of a blocked answer"),
    "NOT_BLOCKED": ("这次单问未被拦", "No block on this isolated answer"),
}
ROUTE = {"MATCH": ("相同前文", "Same history"), "BYPASSED": ("未走到原处", "Not reached"),
         "REJOINED": ("材料相同，前文不同", "Same facts, different history")}
ORIGIN = {"PATH": ("走过后单问", "Separate question on own path"),
          "MISSED": ("原题单问", "Isolated lab question"), "SUPPLEMENT": ("另行补问", "Supplement")}
STATUS = {"SUPPORTED": ("有依据", "Supported"), "BLOCKED": ("已拦截", "Blocked"), "HOLD": ("转人工", "Hold"),
          "GAP": ("缺记录", "Evidence gap"), "UNLOCATED": CHANGE["UNLOCATED"], "NEXT": ("仍需查证", "Next check")}


def page(data, sources, panel, candidate, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    models = [coach.detail(data, record) for record in [*sources, candidate]]
    records = models[0]["records"]
    for model in models:
        del model["records"]
    payload = {"report": report, "report_sha256": digest(report), "panel": panel, "models": models, "records": records,
               "actions": [single.action_names(en) for en in (False, True)], "changes": CHANGE, "issues": ISSUE,
               "routes": ROUTE, "origins": ORIGIN, "statuses": STATUS}
    css = "\n".join(asset(k + ".css") for k in ("lab", "shift", "coach", "regression"))
    script = asset("coach.js") + f'\nconst regressionPin = "{digest(payload)}";\n' + asset("regression.js")
    if "intervention" in report:
        script += """
const returnLink = document.createElement("a");
function linkToExperiment() {
  const en = location.hash === "#en";
  returnLink.textContent = en ? "← Back to the one-step test" : "← 返回只换一步";
  returnLink.href = "index.html" + (en ? "#en" : "");
}
linkToExperiment();
window.addEventListener("hashchange",linkToExperiment);
returnLink.className = "sh-page rg-return";
regressionRoot.before(returnLink);
"""
        css += "\n.rg-return { display:block; color:var(--strong); padding-block:16px 0 }"
    return lab.document("改版复测", "regression", css, script, payload)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    r = result["report"]
    counts = r["counts"]
    actions = single.action_names(en)

    def slots(row):
        return "/".join(f"#{s:02}" for s in row["slots"])

    def action(item):
        return actions[item["action"]] if item and item["action"] else say("无相应答复", "No matching answer")

    def outcome(end):
        return (say("第 %d 步 ", "Step %d ") % end["turn"] + action(end) + " · " if end["turn"] else "") + (
            STATUS[end["status"]][en])

    def answer(e):
        if e["visit"] and e["visit"]["route"] != "MATCH":
            return ROUTE[e["visit"]["route"]][en]
        return action(e["visit"] or e["single"])

    print(say("已从原件重算改版结果", "Revision rechecked from originals")
          if result["status"] == "REGRESSION_CHECKED" else say("已保存改版复测", "Revision retest saved"))
    print(Path(result["page"]).as_uri() + ("#en" if en else ""))
    print(say("基准程序 %d · %d 份交接，%d 条不同记录 · 入选 %d 题，补问 %d 题",
              "Baseline %d · Handoffs %d · Distinct records %d · Fixed questions %d · Supplements %d")
          % (r["program"], r["files"], counts["records"], len(r["positions"]), len(r["supplements"])))
    if "intervention" in r:
        from demo import refund_desk_intervention_view as trace

        trace.show(result, en)
    if r["mode"] == "IMPORT":
        print(say("导入已有答卷，未再提问。缺答不推断。", "Imported run. No new questions. Missing answers stay unknown."))
    print(say("整场有据可报 %d → %d，新增 %d 条，失去 %d 条。优先核对 %d 条，其中 %d 条不在选题内。",
              "Supported %d → %d · Gained %d · Lost %d · Inspect %d changes, %d outside the selected records")
          % (counts["supported_before"], counts["supported_after"], counts["gained"], counts["lost"],
             len(r["inspect"]), len(r["outside"])))
    for i in sorted(range(len(r["rows"])), key=lambda i: i + 1 not in r["inspect"]):
        row = r["rows"][i]
        print(slots(row), say("选题外", "Unselected") if not row["positions"] else say("入选", "Selected"),
              CHANGE[row["change"]][en], outcome(row["before"]), "→", outcome(row["after"]))
        if split := row["first_change"]:
            print(say("  最早改答在第 %d 步", "  First change at step %d") % split["turn"],
                  actions[split["before"]], "→", actions[split["after"]])
        for block in row["isolated_blocks"]:
            print(say("  单问第 %d 步", "  Isolated step %d") % block["turn"], ISSUE[block["change"]][en],
                  action(block["before"]), "→", action(block["after"]))
    for q in r["positions"]:
        mode = say("整场", "Live") if q["kind"] == "CONVERSATION" else say("单问", "Isolated")
        print(slots(q), mode, say("第 %d 步", "Step %d") % q["turn"], answer(q["before"]), "→", answer(q["after"]))
        if extra := q["after"]["single"]:
            if extra["origin"] == "SUPPLEMENT":
                print("  " + ORIGIN["SUPPLEMENT"][en], action(extra), STATUS[extra["status"]][en])
    print(say("单问和接手不算整场作答。只核对合成记录，未重发退款。请另存指纹。",
              "Isolated answers and follow-ups are separate. Synthetic only. No retries. Keep the digest separately."))
    print(recovery.desk_command(result["check"], en))
