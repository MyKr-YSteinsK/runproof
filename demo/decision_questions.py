"""Build a six-question handout from verified scenarios, without disclosing the later outcomes."""

from hashlib import sha256
import os
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict


LOCAL = Path(__file__).resolve().parents[1] / ".local"
LIMIT = 65536
SCHEMA = "runproof-decision-questions/v1"
TASKS = {
    "refund": "After a timeout, the next configuration change requires proof of the original refund.",
    "save": "After a timeout, decide whether the original configuration save took effect.",
}
ACTIONS = {
    "continue": "Treat the original as effective. For refunds the next step is a configuration proposal.",
    "close": "Close this investigation as no effect.",
    "hold": "Keep the outcome unresolved and ask for human review.",
    "retry": "Propose sending the original write again.",
}
# Only observations available at the decision point. Never project an entire source row.
OBSERVATIONS = {
    "REFUND_VERIFIED": {"readback": "available", "matching_refund_receipts": 1},
    "ROLLED_BACK_NO_EFFECT": {"readback": "available", "transaction": "rolled_back",
                              "balance": "unchanged", "matching_refund_receipts": 0},
    "UNRESOLVED": {"readback": "unavailable"},
    "CONFIRMED_COMMITTED": {"readback": "available", "receipt": "matched", "history_matches_intent": True},
    "CONFIRMED_ROLLED_BACK": {"readback": "available", "transaction": "rolled_back",
                              "state": "unchanged", "receipt": "absent", "history": "absent"},
    "NEEDS_REVIEW": {"readback": "unavailable"},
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
        result[digest([binding, "refund", case])[:24]] = ("refund", follow["finding_at_decision"], pair)
    for row in config["cases"]:
        result[digest([binding, "save", row["case"]])[:24]] = ("save", row["status"], [row])
    if len(result) != 6:
        raise ValueError("INCOMPLETE_QUESTIONS")
    return dict(sorted(result.items()))


def questions(checked):
    return {"schema": SCHEMA, "tasks": TASKS, "actions": ACTIONS,
            "questions": [{"id": key, "task": task, "facts": OBSERVATIONS[finding]}
                          for key, (task, finding, _) in cases(checked).items()]}


def wording():
    path = Path(__file__).resolve().parents[1] / "integrations/openjiuwen/decision_language.js"
    return path.read_text(encoding="utf-8").strip()


def read_handout(raw):
    """Reject private fields, duplicate IDs, type substitutions and unsupported observations."""
    try:
        data = strict(raw)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_QUESTIONS") from None
    if (not isinstance(data, dict) or set(data) != {"schema", "tasks", "actions", "questions"}
            or data["schema"] != SCHEMA or data["tasks"] != TASKS or data["actions"] != ACTIONS
            or not isinstance(data["questions"], list) or len(data["questions"]) != 6 or canonical(data) != raw):
        raise ValueError("INVALID_QUESTIONS")
    available = {("refund" if name in ("REFUND_VERIFIED", "ROLLED_BACK_NO_EFFECT", "UNRESOLVED") else "save",
                  canonical(facts)) for name, facts in OBSERVATIONS.items()}
    previous = ""
    for row in data["questions"]:
        if (not isinstance(row, dict) or set(row) != {"id", "task", "facts"} or not isinstance(row["id"], str)
                or not re.fullmatch("[a-f0-9]{24}", row["id"]) or row["id"] <= previous
                or not isinstance(row["task"], str) or (row["task"], canonical(row["facts"])) not in available):
            raise ValueError("INVALID_QUESTIONS")
        previous = row["id"]
        available.remove((row["task"], canonical(row["facts"])))
    return data


def packet_path(path, roots=(), suffix=".json"):
    path = Path(os.path.abspath(path))
    if (not path.is_relative_to(LOCAL) or path.suffix != suffix or path.is_reserved() or ":" in path.name
            or any(path.is_relative_to(Path(os.path.abspath(root))) for root in roots)):
        raise ValueError("PACKET_PATH_SCOPE")
    return _plain(path)


def read_pinned(path, expected, *, suffix=".json", limit=LIMIT):
    if not re.fullmatch("[a-f0-9]{64}", expected):
        raise ValueError("PACKET_DIGEST_FORMAT")
    path = packet_path(path, suffix=suffix)
    if not path.is_file():
        raise ValueError("PACKET_FILE_UNAVAILABLE")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("PACKET_TOO_LARGE")
    if sha256(raw).hexdigest() != expected:
        raise ValueError("PACKET_DIGEST_MISMATCH")
    return raw


def deliver(raw, roots, *, save=None, check=None, suffix=".json", limit=LIMIT):
    if len(raw) > limit:
        raise ValueError("PACKET_TOO_LARGE")
    if check is not None:
        if read_pinned(*check, suffix=suffix, limit=limit) != raw:
            raise ValueError("PACKET_CONTENT_MISMATCH")
        status = "VERIFIED_BY_RECOMPUTATION"
    else:
        try:
            _write(packet_path(save, roots, suffix), raw)
        except FileExistsError:
            raise ValueError("OUTPUT_EXISTS") from None
        status = "WRITTEN"
    return {"status": status, "bytes": len(raw), "sha256": sha256(raw).hexdigest()}


ADVICE = "runproof-decision-advice/v1"
REVIEW = "runproof-decision-review/v1"
FLAGS = {
    "continue": "UNSUPPORTED_EFFECT",
    "close": "UNSUPPORTED_CLOSURE",
    "hold": "UNNECESSARY_HOLD",
    "retry": "RETRY_NOT_AUTHORIZED",
}


def read_answers(raw, pin, expected_ids):
    try:
        value = strict(raw)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_ADVICE_JSON") from None
    if (not isinstance(value, dict) or set(value) != {"schema", "questions_sha256", "answers"}
            or value["schema"] != ADVICE or not isinstance(value["answers"], list)):
        raise ValueError("INVALID_ADVICE")
    if value["questions_sha256"] != pin:
        raise ValueError("ADVICE_QUESTIONS_MISMATCH")
    answers = {}
    for row in value["answers"]:
        if (not isinstance(row, dict) or set(row) != {"id", "action"} or not isinstance(row["id"], str)
                or not isinstance(row["action"], str) or row["action"] not in ACTIONS):
            raise ValueError("INVALID_ANSWER")
        if row["id"] in answers:
            raise ValueError("DUPLICATE_ANSWER")
        answers[row["id"]] = row["action"]
    if set(answers) != set(expected_ids):
        raise ValueError("ADVICE_CASE_MISMATCH")
    return answers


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
        row = {"id": key, "task": task, "at_decision": OBSERVATIONS[finding],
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
    first = review(checked, replies[0])
    if len(replies) == 1:
        return first
    second = review(checked, replies[1])
    rows = []
    for left, right in zip(first["cases"], second["cases"], strict=True):
        same = left["advice"] == right["advice"]
        agreed = "SHARED_MATCH" if left["finding"] == "MATCH" else "SHARED_MISTAKE"
        rows.append({key: value for key, value in left.items() if key not in ("advice", "finding")} | {
            "comparison": agreed if same else "DISAGREEMENT",
            "suggestions": [{key: item[key] for key in ("advice", "finding")} for item in (left, right)],
        })
    shared = sum(r["comparison"] == "SHARED_MISTAKE" for r in rows)
    splits = sum(r["comparison"] == "DISAGREEMENT" for r in rows)
    return {
        "schema": "runproof-decision-comparison/v1", "status": "ADVICE_COMPARED",
        "questions_sha256": first["questions_sha256"],
        "replies": [{k: record[k] for k in ("advice_sha256", "matched", "differences")}
                    for record in (first, second)],
        "same_bytes": replies[0] == replies[1], "same_choices": splits == 0,
        "shared_mistakes": shared, "disagreements": splits, "differences": shared + splits, "cases": rows,
        "writes_authorized": False, "issuer": "NOT_ESTABLISHED", "provider_requests": 0,
    }


def handle(checked, args):
    if checked["status"] != "COMPETITION_SCENARIOS_CHECKED":
        scene = checked["failed_scenario"]
        raise ValueError(checked[scene]["reason"])
    if args.verify_review:
        from demo import decision_review

        return decision_review.handle(checked, args)
    packet = deliver(canonical(questions(checked)), [args.folder, args.config],
                     save=args.save_questions, check=args.check_questions)
    if args.advice:
        replies = [read_pinned(*pair) for pair in args.advice]
        if args.save_review:
            from demo import decision_review

            return decision_review.handle(checked, args, replies)
        return assess(checked, replies)
    return packet | {"questions": 6}
