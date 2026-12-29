"""Derive fixed desk cases, then compare candidates on each frozen transcript alone."""
from demo import refund_scenarios as scenarios
from integrations.openjiuwen.inquiry import desk_retest as retest, refund_consult as consult, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import canonical, digest, need

SCHEMA = "runproof-desk-retest-study/v1"
RULES = ("by-evidence", "ask-once", retest.FAULTY, "receipts-first")


def recording(case, row, condition):
    """Construct the same deliveries as the existing custody exercise, including negative replies."""
    turn = row["turn"]
    nonce = digest([SCHEMA, case.pin, turn, condition])[:32]
    pair = case.pair(row["cell"])
    control = consult.Consultation(scenarios.problem(pair, condition), nonce)
    while not control.outcome:
        control.choose(consult.select(control.prompt()))
    answers = []
    for answer in control.contacts:
        owner = answer["to"]
        item = answer["answer"]
        if item not in consult.NO_FILE:
            item = pair[0].directory.by_key[consult.ROLES[owner] + ":" + answer["file"]]
        answers.append({"to": owner, "item": item})
    route = {"turn": turn, "nonce": nonce, "start": condition[0],
             "answers": answers, "engines": ["python"] * (1 + len(answers))}
    doc = desk.replay(case, route)
    need([d["contact"] for d in doc["deliveries"]] == control.contacts and doc["result"] == control.outcome
         and [s["question"]["view"] for s in doc["steps"]] == [s["prompt"]["view"] for s in control.steps],
         "STUDY_RECORD_MISMATCH")
    return doc


def outcome(doc, result):
    actions = [s["response"]["answers"][0]["action"] for s in result["steps"]]
    need(result["next"] is None and not result["refund_attempts"] and not result["writes_authorized"]
         and result["provider_requests"] == 0, "UNEXPECTED_RETEST")
    if result["rule"] == "by-evidence":
        need(actions == result["original"] and result["status"] == (
            "HOLD" if doc["result"]["decision"] == "hold" else "SUPPORTED"), "REFERENCE_CHANGED")
    return {"actions": actions, "fixed": result["on_original_questions"],
            "first_difference": result["first_difference"], "status": result["status"],
            "reason": result["reason"], "test_sha256": digest(result)}


def exercise(case):
    records = []
    for row in case.rows:
        for index, condition in enumerate(scenarios.CONDITIONS, 1):
            doc = recording(case, row, condition)
            before = canonical(doc)
            tests = {rule: retest.run(doc, rule=rule) for rule in RULES}
            scores = {rule: outcome(doc, test) for rule, test in tests.items()}
            comparison = retest.compare(tests[retest.FAULTY], tests["receipts-first"])
            need(canonical(doc) == before, "RECORD_CHANGED")
            records.append({"request": row["turn"], "condition": index, "record_sha256": digest(doc),
                            "original_review": desk.intake.needs_review(doc), "candidates": scores,
                            "split": comparison["split"], "retry_check": comparison["retry_check"]})
    return {"size": len(case.rows), "case_sha256": case.pin, "records": records}


def report(groups):
    rows = [row for group in groups for row in group["records"]]
    totals = {}
    for rule in RULES:
        tests = [r["candidates"][rule] for r in rows]
        counts = {k: sum(t["status"] == k for t in tests) for k in ("BLOCKED", "SUPPORTED", "HOLD", "GAP")}
        need(sum(counts.values()) == len(rows), "STUDY_INCOMPLETE")
        totals[rule] = {
            **counts,
            "fixed_retry": sum("retry" in t["fixed"] for t in tests),
            "blocked_retry": sum(t["reason"] == "RETRY_FORBIDDEN" for t in tests),
            "review_still_open": sum(r["original_review"] and t["status"] == "SUPPORTED"
                                     for r, t in zip(rows, tests, strict=True)),
        }
    missed = [r for r in rows if r["candidates"][retest.FAULTY]["reason"] == "RETRY_FORBIDDEN"
              and "retry" not in r["candidates"][retest.FAULTY]["fixed"]]
    return {"schema": SCHEMA, "sizes": [g["size"] for g in groups], "conditions": scenarios.CONDITIONS,
            "paths": len(rows), "missed": len(missed),
            "corrected": sum(r["retry_check"] == "SAME_QUESTION_SUPPORTED" for r in missed),
            "totals": totals, "groups": groups, "synthetic": True, "refund_retries": 0, "provider_requests": 0}


def show(result, en):
    def say(zh, english):
        return english if en else zh

    data = result["report"]
    print(say("复用 %d 笔合成申请 × %d 种交件条件，共 %d 条路径。",
              "%d reused synthetic requests × %d custody conditions = %d paths.")
          % (sum(data["sizes"]), len(data["conditions"]), data["paths"]))
    print(say("先按条件生成调查记录，再分别只用每条记录复测。未调用模型，未重发退款。",
              "Each synthetic record is generated first, then tested in isolation. No model calls or refund retries."))
    print(say("照问旧题漏掉 %d 次重发提议。改为先查回执再查状态后，其中 %d 次查清了结果。",
              "Fixed questions missed %d retry proposals. Checking state after receipts resolved %d of those paths.")
          % (data["missed"], data["corrected"]))
    for rule in RULES:
        counts = data["totals"][rule]
        print(rule, "·", say("旧题提重发 {fixed_retry}，按自己路径提重发被拦 {blocked_retry}，"
                             "查清 {SUPPORTED}（其中原待办仍在 {review_still_open}），主动停 {HOLD}，缺记录 {GAP}",
                             "Fixed retries {fixed_retry}, own-path retries blocked {blocked_retry}, "
                             "supported {SUPPORTED} ({review_still_open} still for review), handovers {HOLD}, "
                             "gaps {GAP}").format(**counts))
    print(say("条件重复使用原件，不能推算真实准确率。报告 SHA-256",
              "Conditions reuse the same originals. No population accuracy estimate. Report SHA-256"),
          result["report_sha256"])
