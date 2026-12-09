"""Recheck an operator-selected ConfigCenter save handoff for an MCP caller."""
from hashlib import sha256
import re

from integrations.config_center.save_evidence import InvalidEvidence, NUMBER, recheck_handoff
from integrations.config_center.save_handoff import MAX_BYTES, parse_handoff

from .saved_files import SHA256, read_saved_file


REQUEST_NUMBER = re.compile(NUMBER)
REVIEW = "MANUAL_REVIEW_NO_REPLAY"
UNAVAILABLE = {"status": "REQUEST_NOT_AVAILABLE", "next": REVIEW}


def _rejected(reason):
    return {"status": "REJECTED", "reason": reason, "handoffVerification": "REJECTED", "next": REVIEW}


def read_pinned_handoff(path, handoff_sha256):
    if not isinstance(handoff_sha256, str) or not SHA256.fullmatch(handoff_sha256):
        raise InvalidEvidence("INVALID_HANDOFF_SHA256")
    try:
        raw = read_saved_file(path, MAX_BYTES)
    except OSError as error:
        raise InvalidEvidence("HANDOFF_UNAVAILABLE") from error
    if len(raw) > MAX_BYTES:
        raise InvalidEvidence("HANDOFF_TOO_LARGE")
    if sha256(raw).hexdigest() != handoff_sha256:
        raise InvalidEvidence("HANDOFF_DIGEST_MISMATCH")
    try:
        return raw, parse_handoff(raw)
    except ValueError as error:
        raise InvalidEvidence(str(error)) from error


def inspect(owner, selected_request, request_id, handoff_sha256):
    if request_id != selected_request:
        return dict(UNAVAILABLE)
    try:
        _, note = read_pinned_handoff(owner / "handoff.txt", handoff_sha256)
    except InvalidEvidence as error:
        return _rejected(str(error))
    if note["requestNumber"] != request_id:
        return dict(UNAVAILABLE)

    snapshot = owner / "snapshot.json" if note["snapshotSha256"] is not None else None
    try:
        result, checked_note, _ = recheck_handoff(note, owner / "intent.json", snapshot, read_bytes=read_saved_file)
    except OSError:
        return _rejected("ORIGINAL_INTENT_UNAVAILABLE")
    except InvalidEvidence as error:
        return _rejected(str(error))
    if checked_note is None:
        return {"status": result["status"], "reason": result["reason"], "handoffVerification": "REJECTED", "next": REVIEW}
    return checked_note | {
        "handoffSha256": handoff_sha256, "handoffVerification": "VERIFIED_ANCHORED",
        "next": REVIEW if checked_note["status"] == "NEEDS_REVIEW" else "REVIEW_SAVED_EVIDENCE",
    }
