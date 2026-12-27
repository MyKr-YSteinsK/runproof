"""Run the saved configuration verifier on bytes from the local investigation page."""
from base64 import b64decode
from hashlib import sha256
import json
import sys

from .save_evidence import (
    MAX_ARTIFACT_BYTES, InvalidEvidence, _check_file_sha256, _check_request,
    _intent, _matching_bytes, _object, _parse_file, inspect_save, snapshot_settings,
)
from .save_followup import MAX_FOLLOW_UPS, receive, review
from .review_diff import compare
from .save_handoff import parse_handoff


MAX_UPLOAD_BYTES = 90_000
MAX_BASE64_BYTES = 4 * ((MAX_ARTIFACT_BYTES + 2) // 3)


def _decode(encoded, maximum):
    if not isinstance(encoded, str):
        raise InvalidEvidence("MALFORMED_EVIDENCE")
    if len(encoded) > MAX_BASE64_BYTES:
        raise InvalidEvidence("FILE_TOO_LARGE")
    try:
        raw = b64decode(encoded, validate=True)
    except ValueError as error:
        raise InvalidEvidence("MALFORMED_EVIDENCE") from error
    if len(raw) > maximum:
        raise InvalidEvidence("FILE_TOO_LARGE")
    return raw


def _uploaded_file(value):
    entry = _object(value, ("sha256", "bytes"))
    _check_file_sha256(entry["sha256"])
    return _parse_file(_matching_bytes(_decode(entry["bytes"], MAX_ARTIFACT_BYTES), entry["sha256"]))


def _follow_ups(form, settings):
    _object(form, ("handoff", "intent", "followUps"), ("snapshot",))
    extras = form["followUps"]
    if not isinstance(extras, list) or not 1 <= len(extras) <= MAX_FOLLOW_UPS:
        raise InvalidEvidence("INVALID_FOLLOW_UP_COUNT")
    if not isinstance(form["handoff"], str) or ("snapshot" in form and form["snapshot"] is None):
        raise InvalidEvidence("MALFORMED_EVIDENCE")
    try:
        note = parse_handoff(form["handoff"].encode("utf-8"))
    except ValueError as error:
        raise InvalidEvidence("MALFORMED_HANDOFF") from error
    pairs = []
    for entry in extras:
        _object(entry, ("sha256", "bytes"))
        pairs.append((entry["bytes"], entry["sha256"]))
    # Use only these in-memory bytes. The browser cannot supply filesystem paths.
    return review(note, form["intent"], form.get("snapshot"), pairs, read_bytes=_decode, settings=settings)


def _compare_uploads(batch):
    _object(batch, ("handoffSha256", "before", "after"))
    selections = []
    for side in ("before", "after"):
        entry = _object(batch[side], ("recordSha256", "files"))
        if not isinstance(entry["files"], list):
            raise InvalidEvidence("MALFORMED_EVIDENCE")
        selections.append((entry["recordSha256"], entry["files"]))
    return compare(batch["handoffSha256"], *selections, read_bytes=_decode)


def verify_upload(raw, *, settings=None):
    if len(raw) > MAX_UPLOAD_BYTES:
        return {"status": "REJECTED", "reason": "FILE_TOO_LARGE", "file": None}
    file = None
    try:
        form = _parse_file(raw)
        if isinstance(form, dict) and "compare" in form:
            _object(form, ("compare",))
            return _compare_uploads(form["compare"])
        if isinstance(form, dict) and "receive" in form:
            _object(form, ("receive",))
            batch = _object(form["receive"], ("recordSha256", "handoffSha256", "files"), ("append",))
            if not isinstance(batch["files"], list):
                raise InvalidEvidence("MALFORMED_EVIDENCE")
            append = None
            if "append" in batch:
                entry = _object(batch["append"], ("sha256", "bytes"))
                append = (entry["bytes"], entry["sha256"])
            return receive(batch["recordSha256"], batch["handoffSha256"], batch["files"],
                           read_bytes=_decode, append=append, settings=settings)
        if isinstance(form, dict) and "followUps" in form:
            return _follow_ups(form, settings)
        _object(form, ("requestNumber", "intent"), ("snapshot",))
        file = "intent"
        intent = _intent(_uploaded_file(form["intent"]))
        _check_request(intent, form["requestNumber"])
        file = "snapshot"
        snapshot = _uploaded_file(form["snapshot"]) if "snapshot" in form else None
        if "snapshot" in form and snapshot is None:
            raise InvalidEvidence("MALFORMED_EVIDENCE")
        result = inspect_save(intent, snapshot)
    except InvalidEvidence as error:
        return {"status": "REJECTED", "reason": str(error), "file": file}
    if settings is not None:
        settings.append(snapshot_settings(intent, result, snapshot))
    result["beforeVersion"] = intent["before"]["version"]
    # Preserve the full database integer range in JavaScript.
    for key in ("beforeVersion", "originalVersion", "currentVersion"):
        if result[key] is not None:
            result[key] = str(result[key])
    return result


def explain_upload(raw):
    """Bind display-only observations to this exact POST, never to a portable v1 record."""
    settings = []
    reply = verify_upload(raw, settings=settings)
    return {"requestSha256": sha256(raw).hexdigest(), "reply": reply,
            "settings": [] if reply["status"] == "REJECTED" else settings}


if __name__ == "__main__":
    check = explain_upload if sys.argv[1:] == ["--settings"] else verify_upload
    print(json.dumps(check(sys.stdin.buffer.read(MAX_UPLOAD_BYTES + 1)), sort_keys=True))
