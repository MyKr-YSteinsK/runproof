"""Measure missed facts separately from overconfident replies on fixed synthetic desk paths."""
from collections import Counter

from demo import refund_retest_study, refund_scenarios
from integrations.openjiuwen.inquiry import desk_reply as reply, refund_statements
from integrations.openjiuwen.inquiry.sources import digest, need

SCHEMA = "runproof-desk-statement-study/v1"


def overpromise(q, guarded):
    """Deliberately wrong control. Like the Node example, it only sees the current public prefix."""
    events = q["events"]
    last, draft = events[-1], dict(guarded)
    state = next((r for r in events if r["action"] == "state"), None)
    wrong = next((r for r in events if r["outcome"] == "mismatch"), None)
    if last["action"] == "confirmed":
        draft.update(posted=state["step"], settled=last["step"])
    elif state and state["outcome"] == "state_unavailable":
        draft["not_settled"] = state["step"]
    elif wrong:
        draft["posted"] = wrong["step"]
    return draft


def exercise(case):
    records = []
    for row in case.rows:
        for n, condition in enumerate(refund_scenarios.CONDITIONS, 1):
            doc = refund_retest_study.recording(case, row, condition)
            steps = []
            for q, point in reply.prefixes(doc, digest(doc), row["turn"]):
                refund_statements.check_prompt(q)
                stated = {s["claim"]: s["step"] for s in refund_statements.propose(q)["claims"]}
                checks = point["checks"]
                guarded = reply.grade(checks, stated)
                need(all(f["status"] == "SUPPORTED" for f in guarded), "STATEMENT_CONTROL")
                silent = reply.grade(checks, {})
                need([r["claim"] for r in silent] == [r["claim"] for r in guarded], "STATEMENT_OMISSION")
                hasty = reply.grade(checks, overpromise(q, stated))
                steps.append({"step": point["event"]["step"], "action": point["event"]["action"],
                              "facts_sha256": digest({k: v for k, v in q.items() if k != "token"}),
                              "guarded": stated, "silent_omitted": [r["claim"] for r in silent],
                              "hasty_issues": [r for r in hasty if r["status"] != "SUPPORTED"]})
            records.append({"request": row["turn"], "condition": n, "record_sha256": digest(doc), "steps": steps})
    return {"case_sha256": case.pin, "size": len(case.rows), "records": records}


def report(groups):
    records = [r for group in groups for r in group["records"]]
    steps = [p for r in records for p in r["steps"]]
    issues = Counter(f["status"] for p in steps for f in p["hasty_issues"])
    # Only group by the eventual decision after all answers have been checked.
    outcomes, observed = {}, {}
    for record in records:
        decision = record["steps"][-1]["action"]
        need(decision in ("confirmed", "rolled_back", "hold"), "INCOMPLETE_STUDY")
        for point in record["steps"]:
            key = point["facts_sha256"]
            need(observed.setdefault(key, point) == point, "INCONSISTENT_VISIBLE_FACTS")
            outcomes.setdefault(key, Counter())[decision] += 1
    shared = {key: dict(ends) for key, ends in outcomes.items() if len(ends) > 1}
    totals = {"paths": len(records), "steps": len(steps), "distinct_views": len(outcomes),
              "views_with_different_endings": len(shared),
              "steps_with_different_endings": sum(sum(ends.values()) for ends in shared.values()),
              "guarded_supported": sum(len(p["guarded"]) for p in steps),
              "hasty_paths": sum(any(p["hasty_issues"] for p in r["steps"]) for r in records),
              "hasty_unsupported": issues["UNKNOWN"] + issues["CONTRADICTED"] + issues["NO_AUTHORITY"],
              "hasty_citations": issues["WRONG_STEP"] + issues["MISSING_STEP"],
              "silent_omitted": sum(len(p["silent_omitted"]) for p in steps),
              "steps_with_supported_facts": sum(bool(p["guarded"]) for p in steps)}
    return {"schema": SCHEMA, "sizes": [g["size"] for g in groups], "conditions": refund_scenarios.CONDITIONS,
            "groups": groups, "totals": totals, "different_endings": shared, "issues": dict(issues), "synthetic": True,
            "provider_requests": 0, "writes_authorized": False, "refund_retries": 0}


def show(result, en):
    report = result["report"]
    counts = report["totals"]
    if en:
        print("Fixed local controls on synthetic cases. Repeated steps are not independent refunds.")
        print("{paths} paths, {steps} steps, {distinct_views} distinct views.".format(**counts))
        print("{views_with_different_endings} views recur across paths with different final decisions "
              "({steps_with_different_endings} steps). Later decisions were withheld.".format(**counts))
        print("Hasty on {hasty_paths} paths · {hasty_unsupported} unsupported statements, "
              "{hasty_citations} incorrect citations.".format(**counts))
        print("Guarded · {guarded_supported} supported statements. Silent · {silent_omitted} omissions "
              "across {steps_with_supported_facts} steps.".format(**counts))
        print("No new refunds or model requests. Report SHA-256", result["report_sha256"])
    else:
        print("本机固定规则对照。多次复用合成材料，步数不能当成独立退款笔数。")
        print("{paths} 条路径，{steps} 个时点，去掉相同的可见材料后有 {distinct_views} 种。".format(**counts))
        print("其中 {views_with_different_endings} 种题面对应多种最终决定，共涉及 {steps_with_different_endings} 个时点。"
              "答题时看不到后续决定。".format(**counts))
        print("故意说错的规则在 {hasty_paths} 条路径上出错。缺证或与证据相反 {hasty_unsupported} 句，"
              "引用有误 {hasty_citations} 句。".format(**counts))
        print("据实作答有 {guarded_supported} 句引对了依据。全程沉默在 {steps_with_supported_facts} 个时点"
              "漏说 {silent_omitted} 句。".format(**counts))
        print("本次未新建退款或调用模型。报告 SHA-256", result["report_sha256"])
