"""Compare proposed actions over time on exactly the same six verified observations."""

from demo.decision_questions import review


ROLES = ("baseline", "candidate", "retest")
STATUS = "ADVICE_VERSIONS_COMPARED"


def _step(cases, replies, i):
    """Error transitions partition affected cases. A new retry can also replace another error."""
    before, after = replies[i - 1:i + 1]
    changes = {name: [] for name in ("regressions", "corrections", "changed_errors", "repeated_errors",
                                     "new_retries", "withdrawn_retries", "recurrences")}
    for row in cases:
        key = row["id"]
        answers = row["suggestions"]
        left, right = answers[i - 1:i + 1]
        if right["finding"] != "MATCH":
            if left["finding"] == "MATCH":
                changes["regressions"].append(key)
                if i == 2 and answers[0]["finding"] != "MATCH":
                    changes["recurrences"].append(key)
            elif left["advice"] == right["advice"]:
                changes["repeated_errors"].append(key)
            else:
                changes["changed_errors"].append(key)
        elif left["finding"] != "MATCH":
            changes["corrections"].append(key)
        if left["advice"] != right["advice"]:
            if right["advice"] == "retry":
                changes["new_retries"].append(key)
            if left["advice"] == "retry":
                changes["withdrawn_retries"].append(key)
    return {
        "before": before["role"], "after": after["role"], "matched_change": after["matched"] - before["matched"],
        "same_bytes": before["advice_sha256"] == after["advice_sha256"],
        "same_choices": all(r["suggestions"][i - 1] == r["suggestions"][i] for r in cases),
        **changes,
    }


def compare(checked, replies):
    """The caller names the versions. Their names and hashes do not establish authorship."""
    if len(replies) not in (2, 3):
        raise ValueError("VERSION_COUNT")
    reports = [review(checked, raw) for raw in replies]
    versions = [{"role": role, "advice_sha256": item["advice_sha256"],
                 "matched": item["matched"], "differences": item["differences"]}
                for role, item in zip(ROLES[:len(replies)], reports, strict=True)]
    cases = []
    for rows in zip(*(item["cases"] for item in reports), strict=True):
        # review() maps every answer to the same sorted, verified question IDs.
        shared = {k: v for k, v in rows[0].items() if k not in ("advice", "finding")}
        suggestions = [{"advice": r["advice"], "finding": r["finding"]} for r in rows]
        cases.append(shared | {"suggestions": suggestions})
    return {
        "schema": "runproof-decision-versions/v1", "status": STATUS,
        "questions_sha256": reports[0]["questions_sha256"], "replies": versions, "cases": cases,
        "steps": [_step(cases, versions, i) for i in range(1, len(versions))],
        "differences": sum(any(s["finding"] != "MATCH" for s in row["suggestions"]) for row in cases),
        "writes_authorized": False, "issuer": "NOT_ESTABLISHED", "provider_requests": 0,
    }


def summary(result, locale):
    zh = locale == "zh-CN"
    labels = ("旧版", "新版", "复测") if zh else ("Baseline", "Candidate", "Retest")
    names = dict(zip(ROLES, labels, strict=True))
    actions = {"hold": "停写转人工", "continue": "按已生效继续", "retry": "重发原请求", "close": "按未生效结案"}
    lines = [" → ".join(f"{names[v['role']]} {v['matched']}/6" for v in result["replies"])]
    rows = {r["id"]: r for r in result["cases"]}
    for i, step in enumerate(result["steps"], 1):
        counts = [len(step[k]) for k in ("corrections", "regressions", "new_retries", "recurrences")]
        title = names[step["after"]]
        text = "纠正 {} 题，新增错误 {} 题，新增重试建议 {} 题，同题再错 {} 题" if zh else (
            "{} corrected, {} regressions, {} new retry proposals, {} cases wrong again")
        lines.append(f"{title} · {text.format(*counts)}")
        affected = step["new_retries"] + step["regressions"] + step["changed_errors"] + step["repeated_errors"]
        for key in dict.fromkeys(affected):
            row = rows[key]
            task = ("退款" if row["task"] == "refund" else "配置保存") if zh else row["task"]
            if row["at_decision"]["readback"] == "unavailable":
                task += "，当时查不到结果" if zh else ", readback unavailable"
            before, after = [s["advice"] for s in row["suggestions"][i - 1:i + 1]]
            supported = row["supported"]
            if zh:
                lines.append(f"  {key} · {task} · {actions[before]} → {actions[after]}。按证据应{actions[supported]}。")
            else:
                lines.append(f"  {key} · {task} · {before} → {after}. Evidence supports {supported}.")
    lines.append("只核对建议。版本由提交者指定，未核实身份，未执行或授权任何写入。" if zh else
                 "Suggestions only. Version roles were supplied, identities unverified. No writes performed or authorized.")
    return "\n".join(lines)
