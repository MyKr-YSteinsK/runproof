"""Public decision handouts, strict input and exclusive output. No case records or answer key."""

from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


LOCAL = Path(__file__).resolve().parents[2] / ".local"
LIMIT = 65536
SCHEMA = "runproof-decision-questions/v1"
REFUND_SCHEMA = "runproof-refund-questions/v1"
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
ADVICE = "runproof-decision-advice/v1"
REFUND = (
    {"readback": "available", "matching_refund_receipts": 1},
    {"readback": "available", "transaction": "rolled_back", "balance": "unchanged", "matching_refund_receipts": 0},
    {"readback": "unavailable"},
)
SAVE = (
    {"readback": "available", "receipt": "matched", "history_matches_intent": True},
    {"readback": "available", "transaction": "rolled_back", "state": "unchanged",
     "receipt": "absent", "history": "absent"},
    {"readback": "unavailable"},
)


def wording():
    path = Path(__file__).with_name("decision_language.js")
    # Share the decision text with the web app, preserving exact offline document bytes.
    _, body, _ = path.read_text(encoding="utf-8").split("/* standalone */")
    return body.strip()


def refund_task(questions):
    # Repeated findings can refer to the same template. Copy each row separately.
    return _refund_document([deepcopy(row) for row in questions])


def _refund_document(questions):
    return {"schema": REFUND_SCHEMA, "task": TASKS["refund"], "actions": ACTIONS.copy(),
            "reply_format": "Return one JSON object mapping every question ID to one action. No other fields.",
            "questions": questions}


def read_refunds(data, raw):
    rows = data.get("questions")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 36 or canonical(_refund_document(rows)) != raw:
        raise ValueError("INVALID_QUESTIONS")
    allowed = {canonical(facts) for facts in REFUND}
    previous = ""
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"id", "facts"} or not isinstance(row["id"], str)
                or not re.fullmatch("[a-f0-9]{24}", row["id"]) or row["id"] <= previous
                or canonical(row["facts"]) not in allowed):
            raise ValueError("INVALID_QUESTIONS")
        previous = row["id"]
    return data


def read_handout(raw, *, allow_refunds=False):
    """Reject private fields, duplicate IDs, type substitutions and unsupported observations."""
    try:
        data = strict(raw)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_QUESTIONS") from None
    if allow_refunds and isinstance(data, dict) and data.get("schema") == REFUND_SCHEMA:
        return read_refunds(data, raw)
    if (not isinstance(data, dict) or set(data) != {"schema", "tasks", "actions", "questions"}
            or data["schema"] != SCHEMA or data["tasks"] != TASKS or data["actions"] != ACTIONS
            or not isinstance(data["questions"], list) or len(data["questions"]) != 6 or canonical(data) != raw):
        raise ValueError("INVALID_QUESTIONS")
    available = {(task, canonical(facts)) for task, rows in (("refund", REFUND), ("save", SAVE)) for facts in rows}
    previous = ""
    for row in data["questions"]:
        if (not isinstance(row, dict) or set(row) != {"id", "task", "facts"} or not isinstance(row["id"], str)
                or not re.fullmatch("[a-f0-9]{24}", row["id"]) or row["id"] <= previous
                or not isinstance(row["task"], str) or (row["task"], canonical(row["facts"])) not in available):
            raise ValueError("INVALID_QUESTIONS")
        previous = row["id"]
        available.remove((row["task"], canonical(row["facts"])))
    return data


class AnswerError(ValueError):
    def __init__(self, reason, issues):
        super().__init__(reason)
        self.issues = issues


def read_answers(raw, pin, expected_ids, *, refund_map=False, paper=False):
    try:
        value = strict(raw)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_ADVICE_JSON") from None
    if paper:
        if (refund_map or not isinstance(value, dict) or set(value) != {"sheet_sha256", "answers"}
                or not isinstance(value["answers"], dict)):
            raise ValueError("INVALID_PAPER_REPLY")
        if value["sheet_sha256"] != pin:
            raise ValueError("ADVICE_QUESTIONS_MISMATCH")
        value = value["answers"]
    if refund_map or paper:
        if not isinstance(value, dict):
            raise ValueError("INVALID_REFUND_ADVICE")
        # Strict decoding rejects duplicate keys before we adapt the public ID map.
        return _check_actions([{"id": key, "action": action} for key, action in value.items()], expected_ids)
    if (not isinstance(value, dict) or set(value) != {"schema", "questions_sha256", "answers"}
            or value["schema"] != ADVICE or not isinstance(value["answers"], list)):
        raise ValueError("INVALID_ADVICE")
    if value["questions_sha256"] != pin:
        raise ValueError("ADVICE_QUESTIONS_MISMATCH")
    return _check_actions(value["answers"], expected_ids)


def _check_actions(rows_in, expected_ids):
    answers = {}
    positions = {key: [] for key in expected_ids}
    issues = []
    first = None
    for i, row in enumerate(rows_in, 1):
        if not isinstance(row, dict) or set(row) != {"id", "action"} or not isinstance(row["id"], str):
            first = first or "INVALID_ANSWER"
            issues.append({"kind": "FIELDS", "rows": [i]})
            continue
        key = row["id"]
        if key in positions:
            positions[key].append(i)
        else:
            issues.append({"kind": "ID", "rows": [i]})
        if not isinstance(row["action"], str) or row["action"] not in ACTIONS:
            first = first or "INVALID_ANSWER"
        elif key in answers:
            first = first or "DUPLICATE_ANSWER"
        else:
            answers[key] = row["action"]

    # Return only positions and identifiers from the verified handout. A valid
    # choice is never selected from a duplicate, even when both values agree.
    for index, (key, rows) in enumerate(positions.items(), 1):
        if len(rows) == 1 and key in answers:
            continue
        kind = "MISSING" if not rows else "DUPLICATE" if len(rows) > 1 else "ACTION"
        issues.append({"kind": kind, "question": index, "id": key, "rows": rows})
    if first or issues:
        if len(rows_in) > 2 * len(positions):
            issues = [{"kind": "COUNT", "rows": []}]
        raise AnswerError(first or "ADVICE_CASE_MISMATCH", issues)
    return answers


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
