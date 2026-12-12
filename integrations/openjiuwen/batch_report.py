"""Save and compare the exact bytes of a batch review."""

from hashlib import sha256
import os
from pathlib import Path
import tempfile

from integrations.jiuwenswarm.saved_files import SHA256, read_saved_file
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


SCHEMA = "runproof.saved-batch-review/v1"
MAX_BYTES = 128 * 1024
REVIEW_FIELDS = ("status", "checked", "manual_review", "cases", "provider_requests")


def report_bytes(entries, result):
    selection = [{"tool": case["tool"], "request_id": case["request_id"], "entry_sha256": pin.lower()}
                 for (_, pin), case in zip(entries, result["cases"], strict=True)]
    review = {key: result[key] for key in REVIEW_FIELDS}
    raw = canonical({"schema": SCHEMA, "selection": selection, "review": review}) + b"\n"
    if len(raw) > MAX_BYTES:
        raise ValueError("BATCH_REPORT_TOO_LARGE")
    return raw


def read_report(path, expected_sha256, *, maximum=MAX_BYTES):
    if not SHA256.fullmatch(expected_sha256):
        raise ValueError("INVALID_BATCH_REPORT_SHA256")
    try:
        raw = read_saved_file(path, maximum)
    except OSError as error:
        raise ValueError("BATCH_REPORT_UNREADABLE") from error
    if len(raw) > maximum:
        raise ValueError("BATCH_REPORT_TOO_LARGE")
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("BATCH_REPORT_DIGEST_MISMATCH")
    return raw


def new_report_target(root, path):
    path = Path(os.path.abspath(path))
    local = root / ".local"
    if (not path.is_relative_to(local) or path == local or path.suffix != ".json"
            or ":" in path.name or path.is_reserved()):
        raise ValueError("BATCH_REPORT_OUTPUT_SCOPE")
    path = _plain(path)
    if os.path.lexists(path):
        raise ValueError("BATCH_REPORT_OUTPUT_EXISTS")
    return path


def save_report(root, path, raw):
    path = new_report_target(root, path)
    try:
        with tempfile.TemporaryDirectory(prefix=".batch-review-", dir=path.parent, ignore_cleanup_errors=True) as directory:
            staged = Path(directory) / "report.json"
            with staged.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "nt":
                staged.rename(path)
            else:
                os.link(staged, path)
    except FileExistsError as error:
        raise ValueError("BATCH_REPORT_OUTPUT_EXISTS") from error
    except OSError as error:
        raise ValueError("BATCH_REPORT_OUTPUT_UNAVAILABLE") from error
