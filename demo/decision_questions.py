"""Build a six-question handout from verified scenarios, without disclosing the later outcomes."""

from hashlib import sha256
import os
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _write
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest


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


def handle(checked, args):
    if checked["status"] != "COMPETITION_SCENARIOS_CHECKED":
        scene = checked["failed_scenario"]
        raise ValueError(checked[scene]["reason"])
    return deliver(canonical(questions(checked)), [args.folder, args.config],
                   save=args.save_questions, check=args.check_questions) | {"questions": 6}
