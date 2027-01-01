"""What a separately pinned local receipt says about a verified pickup, never a new grant."""

from .sources import PIN, canonical, digest, need

COLLECTION = "runproof-local-collection/v1"
LIMIT = 12

# The manifest is checked before selection, before collection and after collection.
# Counters advance after a complete read. An attempt starts before inspecting the candidate.
# Each triple is (completed manifest reads, candidate attempts, completed candidate reads).
_STOP_BEFORE_FILE = (3, 0, 0)
COUNTS = {
    "INDEX_INVALID": {(0, 0, 0), (1, 0, 0)},
    "NO_GRANT": {(1, 0, 0)},
    "NO_ENTRY": {_STOP_BEFORE_FILE},
    "MULTIPLE_COPIES": {_STOP_BEFORE_FILE},
    "INCOMPLETE_INDEX": {_STOP_BEFORE_FILE},
    "OUTSIDE_GRANT": {_STOP_BEFORE_FILE},
    "FILE_UNAVAILABLE": {(2, 1, 0)},
    "INPUT_CHANGED": {(1, 0, 0), (2, 0, 0), (3, 0, 0), (2, 1, 1), (3, 1, 1)},
    "WRONG_FILE": {(3, 1, 1)},
    "MATCH": {(3, 1, 1)},
}


def pinned(value):
    return type(value) is str and PIN.fullmatch(value) is not None


def check_intent(report, cells, intent):
    """Bind the complete choice, including other candidates, before looking at the outcome."""
    pin, setup = intent["archive_sha256"], intent["setup_reads"]
    need(pinned(pin) and type(setup) is int and setup in (0, 2 * cells), "HOLDER_INTENT")
    expected = {"archive_sha256": pin, "before_sha256": report["before_sha256"], "choice": report["choice"],
                "setup_reads": setup, "writes_authorized": False}
    need(canonical(intent) == canonical(expected), "HOLDER_INTENT")


def check_collection(report, record, intent, log):
    reason = log["reason"]
    counters = log["metadata_reads"], log["attempts"], log["reads"]
    need(type(reason) is str and reason in COUNTS and all(type(n) is int for n in counters)
         and counters in COUNTS[reason], "HOLDER_COUNTS")
    # A selection depends on the holder's private paths. Only its presence and syntax can be checked here.
    token = log["selection_sha256"]
    selected = reason not in {"INDEX_INVALID", "NO_GRANT"}
    need(pinned(token) if selected else token is None, "HOLDER_SELECTION")
    waiting = record["waiting"]
    expected = {"schema": COLLECTION, "archive_sha256": intent["archive_sha256"], "selection_sha256": token,
                "case_sha256": record["case_sha256"], "record_before": digest(record),
                "step": len(record["steps"]), "owner": waiting["to"], "reference": waiting["reference"],
                "reason": reason, "metadata_reads": counters[0], "attempts": counters[1], "reads": counters[2],
                "writes_authorized": False, "issuer_verified": False}
    need(canonical(log) == canonical(expected), "HOLDER_QUESTION")
    after = report["after"]
    need((after is not None) == (reason == "MATCH"), "HOLDER_OUTCOME")
    if after is not None:
        need(after["delivery"]["contact"]["file"] == waiting["expected"], "HOLDER_OUTCOME")
    stage = ("COMPLETE_READ" if counters[2] else "ATTEMPT_ONLY" if counters[1] else "NO_ATTEMPT")
    return {"reason": reason, "candidate": stage, "setup_reads": intent["setup_reads"],
            "metadata_reads": counters[0], "attempts": counters[1], "reads": counters[2]}


def compare(before, report, evidence):
    """Group identical bytes only. Different receipts cannot be ordered or counted as accesses."""
    selected = report["choice"]["selected"]
    group, = (g for g in before["queue"] if selected["slot"] in g["slots"])
    question, = (item["question"] for item in report["choice"]["options"]
                 if item["question"] and selected["slot"] in item["question"]["slots"])
    unique = {}
    for number, (pin, row) in enumerate(evidence, 1):
        item = unique.setdefault(pin, {**row, "result_sha256": pin, "inputs": []})
        item["inputs"].append(number)
    records = [unique[pin] for pin in sorted(unique)]
    stages = sorted({r["candidate"] for r in records})
    reasons = sorted({r["reason"] for r in records})
    return {"turn": group["turn"], "request": group["request"], "case_sha256": group["case_sha256"],
            "slot": selected["slot"], "step": question["step"], "owner": question["owner"],
            "prompt_sha256": question["prompt_sha256"], "records": records, "submitted": len(evidence),
            "distinct": len(records), "candidate_stages": stages, "reasons": reasons,
            "reconcile_separately": len(records) > 1, "complete_history_verified": False,
            "physical_access_verified": False, "issuer_verified": False, "pickup_authorized": False}
