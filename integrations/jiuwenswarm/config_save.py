"""Recheck an operator-selected ConfigCenter save handoff for an MCP caller."""
import re

from integrations.config_center.save_evidence import (
    InvalidEvidence, NUMBER, compare_snapshots, recheck_additional_details, recheck_handoff_details,
)
from integrations.config_center.save_handoff import read_pinned_handoff as read_checked_handoff

from .saved_files import read_saved_file


REQUEST_NUMBER = re.compile(NUMBER)
REVIEW = "MANUAL_REVIEW_NO_REPLAY"
UNAVAILABLE = {"status": "REQUEST_NOT_AVAILABLE", "next": REVIEW}


def _rejected(reason):
    return {"status": "REJECTED", "reason": reason, "handoffVerification": "REJECTED", "next": REVIEW}


def read_pinned_handoff(path, handoff_sha256):
    try:
        return read_checked_handoff(path, handoff_sha256, read_bytes=read_saved_file)
    except ValueError as error:
        raise InvalidEvidence(str(error)) from error


def inspect(owner, selected_request, request_id, handoff_sha256, *, additional_snapshot_sha256=None):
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
        result, checked_note, intent, original = recheck_handoff_details(
            note, owner / "intent.json", snapshot, read_bytes=read_saved_file)
    except OSError:
        return _rejected("ORIGINAL_INTENT_UNAVAILABLE")
    except InvalidEvidence as error:
        return _rejected(str(error))
    if checked_note is None:
        return {"status": result["status"], "reason": result["reason"], "handoffVerification": "REJECTED", "next": REVIEW}
    output = checked_note
    if additional_snapshot_sha256 is not None:
        additional, checked_additional, extra = recheck_additional_details(
            intent, checked_note["intentSha256"], owner / "additional-snapshot.json", additional_snapshot_sha256,
            read_bytes=read_saved_file)
        comparison = checked_additional or {"status": additional["status"], "reason": additional["reason"]}
        output = compare_snapshots(checked_note, comparison, original_pin=checked_note["snapshotSha256"],
                                   original_snapshot=original, additional_snapshot=extra,
                                   additional_pin=checked_additional["snapshotSha256"] if checked_additional else None)
    needs_review = output["status"] == "NEEDS_REVIEW" or output.get("comparable") is False
    if not needs_review and output["status"] == "CONFIRMED_ROLLED_BACK":
        output = output | {"operatorAction": "REPORT_NO_EFFECT"}
    return output | {
        "handoffSha256": handoff_sha256, "handoffVerification": "VERIFIED_ANCHORED",
        "next": REVIEW if needs_review else "REVIEW_SAVED_EVIDENCE",
    }
