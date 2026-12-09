"""Verify the saved Reference Agent evidence selected by the local operator."""
from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import witness_matches_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import digest, strict
from runtime.runproof_runtime.effectwitness.product_local_verify import MAX_WITNESS

from .saved_files import SHA256, read_saved_file

REVIEW = {"status": "NEEDS_REVIEW", "next": "MANUAL_REVIEW_NO_REPLAY"}
PUBLIC_ERRORS = {
    "INVESTIGATION_LEGACY_SCHEMA", "INVESTIGATION_SOURCE_MISMATCH", "WITNESS_SOURCE_MISMATCH",
    "INVESTIGATION_REQUIRED", "ORIGINAL_WITNESS_REQUIRED", "WITNESS_DIGEST",
}


def check_saved_artifact(path, anchor, *, investigation):
    if not isinstance(anchor, str) or not SHA256.fullmatch(anchor):
        return {"status": "NOT_CHECKED", "reason": "ARTIFACT_ANCHOR_REQUIRED"}, None
    try:
        raw = read_saved_file(path, MAX_WITNESS)
    except FileNotFoundError:
        return {"status": "NOT_CHECKED", "reason": "ARTIFACT_MISSING"}, None
    except OSError:
        return {"status": "NOT_CHECKED", "reason": "ARTIFACT_UNREADABLE"}, None
    try:
        checked = verify(raw, anchor)
        if ("assessment" in checked) != investigation:
            raise ValueError("INVESTIGATION_REQUIRED" if investigation else "ORIGINAL_WITNESS_REQUIRED")
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, TypeError, ValueError) as error:
        reason = str(error) if isinstance(error, ValueError) else ""
        return {"status": "REJECTED", "reason": reason if reason in PUBLIC_ERRORS else "INVALID_ARTIFACT"}, None
    return checked, raw


def inspect(owner, selected_request_id, request_id, *, investigation_sha256, witness_sha256=None):
    if request_id != selected_request_id:
        return {"status": "REQUEST_NOT_AVAILABLE", "next": REVIEW["next"]}
    checked, raw = check_saved_artifact(owner / "investigation.json", investigation_sha256, investigation=True)
    if raw is None:
        return REVIEW | {"investigation": checked}
    report = strict(raw)
    if report["session"]["request_id"] != request_id:
        return {"status": "REQUEST_NOT_AVAILABLE", "next": REVIEW["next"]}

    assessment = checked["assessment"]
    domains = [{key: item[key] for key in ("domain", "operation", "effect", "gaps")}
               for item in assessment["domains"]]
    witness, witness_raw = check_saved_artifact(owner / "witness.json", witness_sha256, investigation=False)
    pair = "NOT_CHECKED"
    if witness_raw is not None:
        pair = "WITNESS_MATCHED" if witness_matches_session(report, witness_raw) else "WITNESS_PAIR_MISMATCH"
    completion = assessment["task_completion"]
    if completion == "REQUIRES_SUCCESS_WITNESS" and pair == "WITNESS_MATCHED":
        completion = "VERIFIED_BY_ORIGINAL_WITNESS"
    result = REVIEW | {
        "request_id": request_id, "session_id": checked["session_id"], "issuer": checked["issuer"],
        "source_sha256": digest(report["session"]["source"]), "recorded_status": assessment["recorded_status"],
        "task_completion": completion,
        "investigation": {"status": checked["status"], "sha256": checked["sha256"]},
        "witness": {"status": witness["status"], "sha256": witness["sha256"]} if witness_raw is not None else witness,
        "pair": pair, "saved_readback": domains,
    }
    if pair == "WITNESS_MATCHED" and all(row["effect"] == "COMMITTED" and not row["gaps"] for row in domains):
        result.update(status="SAVED_EFFECTS_CONFIRMED", next="REVIEW_SAVED_EVIDENCE")
    return result
