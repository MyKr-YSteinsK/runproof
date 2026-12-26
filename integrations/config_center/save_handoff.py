"""Portable handoff text also emitted and read by the ConfigCenter investigation page."""
from __future__ import annotations

from hashlib import sha256
import re


HEADER = "RunProof ConfigCenter save handoff v1"
MAX_BYTES = 2048
FIELDS = ("requestNumber", "intentSha256", "snapshotSha256", "status", "reason",
          "beforeVersion", "originalVersion", "currentVersion")
STATUSES = {"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK", "NEEDS_REVIEW"}
# Later evidence may fill a gap, but cannot erase an observed inconsistency.
SAVE_CONFLICTS = frozenset({"CONTRADICTORY_EVIDENCE", "DIFFERENT_REQUEST", "INVALID_RECEIPT", "HISTORY_OR_STATE_MISMATCH"})


def _read_handoff_bytes(path, maximum):
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def read_handoff(path):
    return parse_handoff(_read_handoff_bytes(path, MAX_BYTES))


def read_pinned_handoff(path, expected_sha256, *, read_bytes=_read_handoff_bytes):
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("INVALID_HANDOFF_SHA256")
    try:
        raw = read_bytes(path, MAX_BYTES)
    except OSError as error:
        raise ValueError("HANDOFF_UNAVAILABLE") from error
    if len(raw) > MAX_BYTES:
        raise ValueError("HANDOFF_TOO_LARGE")
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("HANDOFF_DIGEST_MISMATCH")
    return raw, parse_handoff(raw)


def parse_handoff(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("HANDOFF_TOO_LARGE")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError as error:
        raise ValueError("MALFORMED_HANDOFF") from error
    title, *lines = text.strip().replace("\r\n", "\n").split("\n")
    if title != HEADER or len(lines) != len(FIELDS):
        raise ValueError("MALFORMED_HANDOFF")
    record = {}
    for line in lines:
        key, _, value = line.partition("=")
        if key not in FIELDS or key in record or not value:
            raise ValueError("MALFORMED_HANDOFF")
        record[key] = value

    if (not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", record["requestNumber"])
            or not re.fullmatch(r"[a-f0-9]{64}", record["intentSha256"])
            or record["status"] not in STATUSES or not re.fullmatch(r"[A-Z_]{1,64}", record["reason"])
            or not re.fullmatch(r"[1-9][0-9]{0,18}", record["beforeVersion"])):
        raise ValueError("MALFORMED_HANDOFF")
    for key, pattern in (("snapshotSha256", r"[a-f0-9]{64}"), ("originalVersion", r"[1-9][0-9]{0,18}"),
                         ("currentVersion", r"[1-9][0-9]{0,18}")):
        if record[key] == "-":
            record[key] = None
        elif not re.fullmatch(pattern, record[key]):
            raise ValueError("MALFORMED_HANDOFF")
    return record


def verified_handoff(result, before_version, intent_sha256, snapshot_sha256):
    if (result["status"] not in STATUSES
            or result["reason"] in {"TARGET_MISMATCH", "ORIGINAL_REQUEST_MISMATCH"}):
        return None
    return result | {
        "intentSha256": intent_sha256,
        "snapshotSha256": snapshot_sha256,
        "beforeVersion": str(before_version),
        "originalVersion": str(result["originalVersion"]) if result["originalVersion"] is not None else None,
        "currentVersion": str(result["currentVersion"]) if result["currentVersion"] is not None else None,
    }


def handoff_text(record):
    return "\n".join([HEADER, *(f"{key}={record[key] if record[key] is not None else '-'}" for key in FIELDS)])
