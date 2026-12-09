"""Verify the saved Reference Agent evidence selected by the local operator."""
import os
import re
import stat

from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify
from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import witness_matches_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import digest, strict
from runtime.runproof_runtime.effectwitness.product_local_verify import MAX_WITNESS


SHA256 = re.compile(r"[a-f0-9]{64}")
REVIEW = {"status": "NEEDS_REVIEW", "next": "MANUAL_REVIEW_NO_REPLAY"}
PUBLIC_ERRORS = {
    "INVESTIGATION_LEGACY_SCHEMA", "INVESTIGATION_SOURCE_MISMATCH", "WITNESS_SOURCE_MISMATCH",
    "INVESTIGATION_REQUIRED", "ORIGINAL_WITNESS_REQUIRED", "WITNESS_DIGEST",
}


def _read_artifact(path):
    original = path.lstat()
    if (not stat.S_ISREG(original.st_mode) or original.st_nlink != 1
            or getattr(original, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("ARTIFACT_UNREADABLE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if ((opened.st_dev, opened.st_ino) != (original.st_dev, original.st_ino)
                or not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1):
            raise OSError("ARTIFACT_UNREADABLE")
        return stream.read(MAX_WITNESS + 1)


def _checked_artifact(path, anchor, *, investigation):
    if not isinstance(anchor, str) or not SHA256.fullmatch(anchor):
        return {"status": "NOT_CHECKED", "reason": "ARTIFACT_ANCHOR_REQUIRED"}, None
    try:
        raw = _read_artifact(path)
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
    checked, raw = _checked_artifact(owner / "investigation.json", investigation_sha256, investigation=True)
    if raw is None:
        return REVIEW | {"investigation": checked}
    report = strict(raw)
    if report["session"]["request_id"] != request_id:
        return {"status": "REQUEST_NOT_AVAILABLE", "next": REVIEW["next"]}

    assessment = checked["assessment"]
    domains = [{key: item[key] for key in ("domain", "operation", "effect", "gaps")}
               for item in assessment["domains"]]
    witness, witness_raw = _checked_artifact(owner / "witness.json", witness_sha256, investigation=False)
    pair = "NOT_CHECKED"
    if witness_raw is not None:
        pair = "WITNESS_MATCHED" if witness_matches_session(report, witness_raw) else "WITNESS_PAIR_MISMATCH"
    result = REVIEW | {
        "request_id": request_id, "session_id": checked["session_id"], "issuer": checked["issuer"],
        "source_sha256": digest(report["session"]["source"]), "recorded_status": assessment["recorded_status"],
        "investigation": {"status": checked["status"], "sha256": checked["sha256"]},
        "witness": {"status": witness["status"], "sha256": witness["sha256"]} if witness_raw is not None else witness,
        "pair": pair, "saved_readback": domains,
    }
    if pair == "WITNESS_MATCHED" and all(row["effect"] == "COMMITTED" and not row["gaps"] for row in domains):
        result.update(status="SAVED_EFFECTS_CONFIRMED", next="REVIEW_SAVED_EVIDENCE")
    return result
