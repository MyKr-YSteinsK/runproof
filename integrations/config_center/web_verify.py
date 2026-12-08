"""Run the saved configuration verifier on bytes from the local investigation page."""
from base64 import b64decode
import json
import sys

from .save_evidence import (
    MAX_ARTIFACT_BYTES, InvalidEvidence, _check_file_sha256, _check_request,
    _intent, _matching_bytes, _object, _parse_file, inspect_save,
)


MAX_UPLOAD_BYTES = 90_000
MAX_BASE64_BYTES = 4 * ((MAX_ARTIFACT_BYTES + 2) // 3)


def _uploaded_file(value):
    entry = _object(value, ("sha256", "bytes"))
    _check_file_sha256(entry["sha256"])
    encoded = entry["bytes"]
    if not isinstance(encoded, str):
        raise InvalidEvidence("MALFORMED_EVIDENCE")
    if len(encoded) > MAX_BASE64_BYTES:
        raise InvalidEvidence("FILE_TOO_LARGE")
    try:
        raw = b64decode(encoded, validate=True)
    except ValueError as error:
        raise InvalidEvidence("MALFORMED_EVIDENCE") from error
    return _parse_file(_matching_bytes(raw, entry["sha256"]))


def verify_upload(raw):
    if len(raw) > MAX_UPLOAD_BYTES:
        return {"status": "REJECTED", "reason": "FILE_TOO_LARGE", "file": None}
    file = None
    try:
        form = _object(_parse_file(raw), ("requestNumber", "intent"), ("snapshot",))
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
    result["beforeVersion"] = intent["before"]["version"]
    # Preserve the full database integer range in JavaScript.
    for key in ("beforeVersion", "originalVersion", "currentVersion"):
        if result[key] is not None:
            result[key] = str(result[key])
    return result


if __name__ == "__main__":
    print(json.dumps(verify_upload(sys.stdin.buffer.read(MAX_UPLOAD_BYTES + 1)), sort_keys=True))
