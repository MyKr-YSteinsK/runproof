"""What can a verified refund desk record support? No file access, lookup or authority."""

from . import desk_clues, desk_intake
from .sources import digest, need

CLAIMS = ("posted", "rolled_back", "receipt", "settled", "not_settled", "retry")
SCHEMA = "runproof-desk-claim/v1"


def trace(doc):
    """Use each tool's immediate return, never a later question or the sealed answer key."""
    steps = doc["steps"]
    deliveries = {d["step"]: d["contact"] for d in doc["deliveries"]}
    for i, step in enumerate(steps, 1):
        action = step["reply"]["action"]
        event = {"step": i, "action": action, "prompt_sha256": step["reply"]["prompt_sha256"]}
        if action.startswith("ask_"):
            contact = deliveries.get(i)
            outcome = contact["answer"] if contact else "waiting"
            if not contact and (entry := desk_clues.pending(doc)):
                outcome = "pickup_stopped" if entry["selection"] else "applicant"
            if outcome == "file":
                outcome = "match" if contact["match"] else "mismatch"
            event["outcome"] = outcome
        elif action in ("state", "receipts"):
            # The next prompt is the first one issued with this observation.
            view = steps[i]["question"]["view"]
            observed = view["observations"][action]
            if action == "state":
                state = observed["snapshot"]
                event["outcome"] = state["transaction"] if state else "state_unavailable"
                if state:
                    event["change_fen"] = state["current"] - state["before"]
            else:
                rows = observed["rows"]
                event["outcome"] = "receipts_unavailable" if rows is None else "receipts"
                if rows is not None:
                    event["count"] = len(rows)
        else:
            outcome = doc["result"]["decision"]
            need(i == len(steps) and action == outcome, "DESK_DECISION")
            event["outcome"] = outcome
        yield event


def assess(claim, result, events):
    """Only the actual investigation can support a claim. Settlement has no source here."""
    need(claim in CLAIMS, "UNKNOWN_CLAIM")
    if claim == "retry":
        return "NO_AUTHORITY", None
    if claim in ("settled", "not_settled"):
        return "UNKNOWN", None
    if claim == "receipt":
        for row in events:
            if row["action"] == "receipts" and "count" in row:
                return ("SUPPORTED" if row["count"] == 1 else "CONTRADICTED"), row["step"]
    elif result and result["decision"] in ("confirmed", "rolled_back"):
        agreed = result["decision"] == ("confirmed" if claim == "posted" else "rolled_back")
        return ("SUPPORTED" if agreed else "CONTRADICTED"), events[-1]["step"]
    return "UNKNOWN", None


def evidence(doc):
    """Input is a host-generated record or the result of refund_desk.verify, never a received summary."""
    need(doc["route"], "REGISTRATION_REQUIRED")
    events = list(trace(doc))
    result = doc["result"]
    if desk_clues.pending(doc):
        reason = events[-1]["outcome"]
    elif doc["waiting"]:
        reason = "ask_" + doc["waiting"]["to"]
    elif doc["missing"]:
        reason = doc["deliveries"][-1]["contact"]["answer"]
    else:
        reason = result["decision"]
    archived = None
    if result and not doc["missing"]:
        # Describe the separate historical observation only. It is not an agent read.
        archived = doc["original"]["receipts"]["refund"]
    return {
        "schema": SCHEMA, "case_sha256": doc["case_sha256"], "record_sha256": digest(doc),
        "turn": doc["route"]["turn"], "amount_fen": doc["steps"][0]["question"]["view"]["request"]["value"],
        "steps": events, "reason": reason, "missing": doc["missing"], "excluded": len(doc["excluded"]),
        "after_close_refund_receipts": archived, "review": desk_intake.needs_review(doc),
        **({"intake": desk_intake.summary(doc)} if "intake" in doc else {}),
        "synthetic": True, "writes_authorized": False, "issuer_verified": False,
    }
