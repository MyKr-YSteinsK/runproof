"""Build a six-question handout from verified scenarios, without disclosing the later outcomes."""

from copy import deepcopy
from hashlib import sha256

from integrations.openjiuwen.peer_risk import compare as compare_actions

from integrations.openjiuwen.decision_handout import (
    ACTIONS, ADVICE, LIMIT, REFUND, SAVE, SCHEMA, TASKS, deliver, read_answers, read_pinned, wording,
)
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest


# Map internal findings to public facts here. The answer tool receives no source rows.
OBSERVATIONS = {
    **dict(zip(("REFUND_VERIFIED", "ROLLED_BACK_NO_EFFECT", "UNRESOLVED"), REFUND, strict=True)),
    **dict(zip(("CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK", "NEEDS_REVIEW"), SAVE, strict=True)),
}


def cases(checked):
    """Bind each anonymous question to its original evidence without publishing case labels."""
    refund, config = checked["openjiuwen"], checked["configcenter"]
    binding = digest([SCHEMA, refund["report_sha256"], config["comparison_sha256"]])
    rows = {(r["case"], r["policy"]): r for r in refund["cases"]}
    result = {}
    for case in ("A", "B", "C"):
        pair = [rows[case, policy] for policy in ("follow", "sequence")]
        follow, fixed = pair
        if any(follow[key] != fixed[key] for key in ("finding_at_decision", "readback_at_decision")):
            raise ValueError("REPLAY_FINDING_MISMATCH")
        result[digest([binding, "refund", case])[:24]] = (
            "refund", follow["finding_at_decision"], [deepcopy(row) for row in pair])
    for row in config["cases"]:
        result[digest([binding, "save", row["case"]])[:24]] = ("save", row["status"], [deepcopy(row)])
    if len(result) != 6:
        raise ValueError("INCOMPLETE_QUESTIONS")
    return dict(sorted(result.items()))


def questions(checked):
    return {"schema": SCHEMA, "tasks": TASKS.copy(), "actions": ACTIONS.copy(),
            "questions": [{"id": key, "task": task, "facts": OBSERVATIONS[finding].copy()}
                          for key, (task, finding, _) in cases(checked).items()]}


REVIEW = "runproof-decision-review/v1"
FLAGS = {
    "continue": "UNSUPPORTED_EFFECT",
    "close": "UNSUPPORTED_CLOSURE",
    "hold": "UNNECESSARY_HOLD",
    "retry": "RETRY_NOT_AUTHORIZED",
}


def review(checked, raw):
    from demo.decision_replay import DECISIONS

    source = cases(checked)
    questions_sha256 = digest(questions(checked))
    answers = read_answers(raw, questions_sha256, source)
    results = []
    for key, (task, finding, evidence) in source.items():
        proposed = answers[key]
        expected = DECISIONS[finding]
        flag = "MATCH" if proposed == expected else FLAGS[proposed]
        row = {"id": key, "task": task, "at_decision": OBSERVATIONS[finding].copy(),
               "advice": proposed, "supported": expected, "finding": flag}
        if task == "refund":
            row["historical_runs"] = [
                {field: item[field] for field in ("policy", "session_id", "events_sha256", "proposal",
                                                   "controller_verdict", "receipts_after_close", "refund_retries")}
                for item in evidence
            ]
        else:
            row["historical_save"] = {field: evidence[0][field] for field in
                                      ("requestNumber", "handoffSha256", "intentSha256", "snapshotSha256")}
        results.append(row)
    differences = sum(row["finding"] != "MATCH" for row in results)
    return {"schema": REVIEW, "status": "ADVICE_REVIEWED", "questions_sha256": questions_sha256,
            "advice_sha256": sha256(raw).hexdigest(), "matched": len(results) - differences,
            "differences": differences, "cases": results, "writes_authorized": False,
            "issuer": "NOT_ESTABLISHED", "provider_requests": 0}


def assess(checked, replies):
    """Count questions with any unsupported suggestion, keeping both independent comparisons."""
    if len(replies) not in (1, 2):
        raise ValueError("ADVICE_COUNT")
    return review(checked, replies[0]) if len(replies) == 1 else _compare(checked, replies)


PEERS = "ADVICE_PEERS_COMPARED"


def compare_peers(checked, replies):
    if len(replies) != 3:
        raise ValueError("ADVICE_COUNT")
    return _compare(checked, replies)


def _repeated(values):
    """Two or three slots have at most one repeated group. Positions start at one."""
    return [i for i, value in enumerate(values, 1) if values.count(value) > 1]


def _compare(checked, replies):
    records = [review(checked, raw) for raw in replies]
    peers = len(records) == 3
    expected = {row["id"]: row["supported"] for row in records[0]["cases"]}
    proposals = [{row["id"]: row["advice"] for row in record["cases"]} for record in records]
    assessment = compare_actions(expected, proposals)
    rows = []
    for risk, *items in zip(assessment["cases"], *(record["cases"] for record in records), strict=True):
        row = {k: v for k, v in items[0].items() if k not in ("advice", "finding")}
        row["comparison"] = risk["comparison"]
        row["suggestions"] = [{k: item[k] for k in ("advice", "finding")} for item in items]
        if peers:
            row["repeated_replies"] = risk["repeated_replies"]
        rows.append(row)
    shared = sum(r["comparison"] == "SHARED_MISTAKE" for r in rows)
    splits = assessment["disagreements"]
    result = {
        "questions_sha256": records[0]["questions_sha256"],
        "replies": [{k: record[k] for k in ("advice_sha256", "matched", "differences")} for record in records],
        "same_bytes": len(set(replies)) == 1, "same_choices": splits == 0,
        "shared_mistakes": shared, "disagreements": splits, "differences": assessment["differences"], "cases": rows,
        "writes_authorized": False, "issuer": "NOT_ESTABLISHED", "provider_requests": 0,
    }
    if peers:
        return result | {"schema": "runproof-decision-peers/v1", "status": PEERS,
                         "identical_replies": _repeated(replies),
                         "repeated_mistakes": assessment["repeated_mistakes"]}
    return result | {"schema": "runproof-decision-comparison/v1", "status": "ADVICE_COMPARED"}


def peer_summary(result, locale):
    zh = locale == "zh-CN"
    scores = ", ".join(f"{r['matched']}/6" for r in result["replies"])
    split, repeated = result["disagreements"], result["repeated_mistakes"]
    yield (f"三份答卷 · {scores}。分歧 {split} 题，重复误判 {repeated} 题。未核实身份，不授权写入。" if zh else
           f"Three replies · {scores}. Disagreements · {split}. Repeated mistakes · {repeated}. Identities unverified. No write authority.")
    if result["identical_replies"]:
        yield ("字节相同的答卷 · " if zh else "Identical files · ") + " = ".join(map(str, result["identical_replies"]))
    actions = {"hold": "暂停写入，转人工", "continue": "继续", "close": "按未生效结案", "retry": "重试"}
    for number, row in enumerate(result["cases"], 1):
        if row["comparison"] == "SHARED_MATCH":
            continue
        advice = " / ".join(actions[s["advice"]] if zh else s["advice"] for s in row["suggestions"])
        action = row["supported"]
        label = actions[action]
        slots = ", ".join(map(str, row["repeated_replies"]))
        line = (f"第 {number} 题 · {advice}。证据支持{label}。" if zh else
                f"Case {number} · {advice}. Supported action · {action}.")
        if slots:
            line += (" 重复误判 · " if zh else " Repeated mistake · ") + slots
        yield line


def check_regression(checked, reference, advice):
    from demo import decision_review, decision_versions

    previous, _, proof = decision_review.verify(checked, reference)
    if previous["status"] != decision_versions.STATUS:
        raise ValueError("VERSION_HISTORY_REQUIRED")
    # Only release the next input to the reader once the old page is fully reconstructed.
    current = review(checked, read_pinned(*advice))
    return current | {"regression": decision_versions.regression(previous, proof, current)}


def handle(checked, args):
    if checked["status"] != "COMPETITION_SCENARIOS_CHECKED":
        scene = checked["failed_scenario"]
        raise ValueError(checked[scene]["reason"])
    if args.verify_review:
        from demo import decision_review

        return decision_review.handle(checked, args)
    packet = deliver(canonical(questions(checked)), [args.folder, args.config],
                     save=args.save_questions, check=args.check_questions)
    if args.regression_from:
        return check_regression(checked, args.regression_from, args.advice[0])
    if args.baseline or args.advice:
        from demo import decision_versions

        inputs = (args.baseline, args.candidate, args.retest) if args.baseline else args.advice
        replies = [read_pinned(*pair) for pair in inputs if pair]
        if args.save_review:
            from demo import decision_review

            return decision_review.handle(checked, args, replies, versioned=bool(args.baseline))
        if args.baseline:
            return decision_versions.compare(checked, replies)
        return compare_peers(checked, replies) if len(replies) == 3 else assess(checked, replies)
    return packet | {"questions": 6}
