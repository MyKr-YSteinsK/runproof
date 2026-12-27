"""Recover a registered refund's two originals from an unordered handoff, never by filename."""
from community.openjiuwen import refund_ledger as ledger
from community.openjiuwen.refund_progress import TOOLS

from . import refund_question
from .sources import PIN, canonical, digest, need

SCHEMA = "runproof-refund-collection/v1"
FILES = {"ticket": "ticket.json", "events": "events.jsonl"}
OWNERS = {"ticket": "initiator", "events": "operator"}
MAX_FILES = 12


def next_query(case, results):
    """The SDK receives two opaque commitments, never the batch, excluded files or note."""
    inventory = {"references": case["references"], "available": case["available"]}
    if "request" not in results:
        return "request", inventory
    if case["received"] and "reconcile" not in results:
        requested = {item["sha256"] for item in results["request"]["requests"]}
        need(set(case["received"]) <= requested, "NOT_REQUESTED")
        return "reconcile", inventory | {"received": case["received"]}
    return None


def registration_issues(directory, references):
    """Report the line to recheck. A digest in a wrong field is never silently retagged."""
    issues, known = [], {}
    for i, ref in enumerate(references, 1):
        turn = directory.by_key.get(ref)
        if turn is not None:
            known[i] = turn
            continue
        kind, _, value = ref.partition(":")
        other = "events" if kind == "ticket" else "ticket"
        code = "UNKNOWN"
        if value and other + ":" + value in directory.by_key:
            code = "EXPECT_" + other.upper()
        issues.append({"line": i, "reason": code})
    if len(set(known.values())) > 1:
        issues.extend({"line": i, "reason": "CONFLICT"} for i in known)
    return sorted(issues, key=lambda item: item["line"])


def positions(directory, pins, wanted):
    """Only compare incoming bytes after an independent reference picks the target."""
    rows, found = [], {}
    for index, pin in enumerate(pins, 1):
        role = next((k for k, v in wanted.items() if v == pin), None)
        if not wanted:
            status = "UNASSIGNED"
        elif role in found:
            status = "COPY"
        elif role:
            status = "MATCH"
            found[role] = index
        else:
            status = "OTHER_REQUEST" if any(kind + ":" + pin in directory.by_key for kind in FILES) else "UNKNOWN"
        rows.append({"number": index, "sha256": pin, "kind": role, "status": status,
                     "copy_of": found[role] if status == "COPY" else None})
    return rows, found


def inventory(wanted, found, first_count, dispatch):
    case = {"references": [[name, OWNERS[name], [pin], [pin]] for name, pin in wanted.items()],
            "available": [pin for name, pin in wanted.items() if name in found and found[name] <= first_count],
            "received": [pin for name, pin in wanted.items() if name in found and found[name] > first_count]}
    observed = dispatch(case) if dispatch else None
    trace = ledger.replay(case, tools=TOOLS, query_for=next_query)
    if dispatch:
        need(canonical(trace) == canonical(observed), "COLLECTION_DISPATCH")
    # Recheck both plugin replies against actual bytes, not just their 'review' flags.
    need(len(trace) == 1 + bool(case["received"]), "COLLECTION_STEPS")
    for i, step in enumerate(trace):
        data = step["result"]
        available = case["available"] + (case["received"] if i else [])
        expected = [{"sha256": pin, "rows": [line], "ask": OWNERS[k]}
                    for line, (k, pin) in enumerate(wanted.items(), 1) if pin not in available]
        field = "remaining" if i else "requests"
        need(data[field] == sorted(expected, key=lambda row: row["sha256"])
             and data["review"] is bool(expected), "COLLECTION_INVENTORY")
        if i:
            need(data["filled"] == sorted(case["received"]) and data["unrequested_count"] == 0
                 and not data["omitted"], "COLLECTION_SUPPLY")
    pending = trace[-1]["result"]["remaining" if case["received"] else "requests"]
    return trace, [k for k in FILES if any(row["sha256"] == wanted[k] for row in pending)]


def collect(directory, note, originals, pins, *, previous=None, dispatch=None, investigate=None):
    """The host rebuilds each earlier round before extending it. No replacements in a reply."""
    need(directory.manifest is not None, "SESSION_REQUIRED")
    need(len(pins) <= MAX_FILES and all(type(pin) is str and PIN.fullmatch(pin) for pin in pins), "ITEMS")
    first_count = len(pins)
    if previous is not None:
        need(previous["previous_sha256"] is None and previous["next"] is not None, "NO_PENDING_QUESTION")
        before = previous["check"]
        first_count = len(previous["items"])
        prior_refs = before["original_count"]
        prior_check, _ = directory.consult(note, originals[:prior_refs])
        need(prior_check == before and pins[:first_count] == [r["sha256"] for r in previous["items"]],
             "PREVIOUS_INPUT_CHANGED")
        if previous["next"] == "registration":
            need(originals and not prior_refs and first_count == len(pins), "REGISTRATION_ONLY")
        else:
            need(len(originals) == prior_refs and first_count < len(pins), "FILES_ONLY")
    check, packet = directory.consult(note, originals)
    issues = registration_issues(directory, originals)
    wanted = {}
    if packet:
        wanted = {"ticket": digest(packet), "events": packet["entries"][0]["origin"]["events_sha256"]}
        need(not issues and len(set(wanted.values())) == 2, "AMBIGUOUS_ORIGINAL")
    rows, found = positions(directory, pins, wanted)
    excluded = [r["number"] for r in rows if r["status"] in ("OTHER_REQUEST", "UNKNOWN")]
    missing, trace, actions = [], [], []
    ask = None if originals else "registration"
    if packet:
        trace, missing = inventory(wanted, found, first_count, dispatch)
        ask = next(iter(missing), None)
        if not missing:
            entry = packet["entries"][0]
            actions = [step["action"] for step in entry["report"]["steps"]]
            if investigate:
                actual = investigate(entry["source"])
                refund_question.answer(check, packet, actual)
                need(actual["steps"] == entry["report"]["steps"], "COLLECTION_INQUIRY")
    complete = bool(packet) and not missing
    return {"schema": SCHEMA, "previous_sha256": digest(previous) if previous else None, "first_count": first_count,
            "check": check, "registration_issues": issues, "items": rows, "expected": wanted,
            "matched": found, "excluded": excluded, "missing": missing, "complete": complete, "next": ask,
            "trace": trace, "inquiry": actions,
            "review": not complete or bool(excluded) or check["review"] or check["repeated_claim_only"],
            "issuer_verified": False, "writes_authorized": False, "provider_requests": 0}
