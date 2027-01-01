"""Read-only evidence for one changed step. A saved dispatch is never counted as a new run."""
from pathlib import Path

from demo import refund_desk_coach_view as coach, refund_desk_lab_view as lab, refund_desk_retest as single
from demo import refund_desk_regression_view as revision
from integrations.openjiuwen.inquiry.sources import digest

KINDS = {
    "LIVE": ("带前文调查", "Full investigation"),
    "CURRENT": ("同号去前文", "Same ID, no history"),
    "SINGLE": ("换号单问", "New ID, isolated"),
    "MISSED": ("未走到的原题", "Unreached lab question"),
    "SUPPLEMENT": ("另行补问", "Supplement"),
    "RESUMED": ("交还原程序", "Returned to policy"),
}


def page(data, candidate, report):
    def asset(name):
        return Path(__file__).with_name("refund_desk_" + name).read_text(encoding="utf8")

    payload = {"candidate": coach.detail(data, candidate), "revision": report, "report_sha256": digest(report),
               "actions": [single.action_names(en) for en in (False, True)], "kinds": KINDS, "statuses": revision.STATUS}
    css = "\n".join(asset(k + ".css") for k in ("lab", "shift", "regression", "intervention"))
    script = asset("coach.js") + f'\nconst tracePin = "{digest(payload)}";\n' + asset("intervention.js")
    return lab.document("只换一步", "intervention", css, script, payload)


def show(result, en):
    def say(zh, english):
        return english if en else zh

    experiment = result["report"]["intervention"]
    counts = experiment["counts"]
    actions = single.action_names(en)
    sdk = result["sdk_this_command"]
    engine = "openJiuwen " + experiment["version"] if experiment["engine"] == "openjiuwen" else "Python"
    if result["status"] == "REGRESSION_CHECKED":
        print(say("按原规则重算，未启动 SDK。以下是保存的记录。", "Recomputed offline. No SDK started. Saved run follows."))
    elif sdk and sdk["started"]:
        print(say("本次命令运行 openJiuwen 工作流。审计目录", "This command ran openJiuwen workflows. Local audit"),
              sdk["audit"])
    elif not counts["calls"]:
        print(say("没有可提问的记录，未启动 SDK。", "No questions available. No SDK started."))
    print(engine, "·", experiment["rule"], "·", say("固定策略", "Fixed policy"))
    print(" · ".join(KINDS[k][en] + " " + str(counts["roles"][k]) for k in KINDS))
    print(say("去掉前文后改答 %d 处，另换会话后改答 %d 处。每条只替换第一处因前文而改答的选择。",
              "History changes %d · ID changes %d. Substitute only the first history-sensitive choice per record.")
          % (counts["history_changes"], counts["session_changes"]))
    for row in experiment["rows"]:
        if not (branch := row["branch"]):
            continue
        turn = branch["turn"]
        old = experiment["calls"][row["points"][turn - 1]["live"] - 1]
        steps = branch["steps"]
        print("/".join(f"#{n:02}" for n in row["slots"]), say("第 %d 步", "Step %d") % turn,
              actions[old["action"]], "→", actions[steps[0]["reply"]["action"]])
        for step in steps[1:]:
            print(say("  交还原程序 · 第 %d 步", "  Same policy · Step %d") % step["prompt"]["turn"],
                  actions[step["reply"]["action"]])
        print(say("  分支结果", "  Alternative outcome"), revision.STATUS[branch["status"]][en])
    print(say("共 %d 条另走，有依据 %d 条，再次提议重发 %d 条。下面仍按原路线统计。",
              "Changed paths %d · Supported %d · Retry proposed again %d. Original results below are unchanged.")
          % (counts["branches"], counts["outcomes"].get("SUPPORTED", 0), counts["retry_again"]))
