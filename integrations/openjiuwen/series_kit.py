"""Move the complete originals of an investigation without trusting paths from a file."""

from base64 import b64decode, b64encode
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from integrations.jiuwenswarm.saved_files import SHA256, require_received_directory
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .batch_archive import _file, _members
from .batch_handoff import MAX_INDEX_BYTES, _parse_index
from .batch_report import read_report


SCHEMA = "runproof.investigation-kit/v1"
MAX_BATCHES = 8
MAX_RECEIPTS = 32
MAX_KIT_BYTES = 20 * 1024 * 1024
MAX_RECEIPT_BYTES = 16 * 1024


def _encode(raw):
    return b64encode(raw).decode("ascii")


def bundle(root, handoffs, receipts, dossier):
    """Capture only members from the verified index. Recheck every read against its pin."""
    content = json.loads(dossier)
    files = {}
    for (directory, _), source in zip(handoffs, content["series"]["handoffs"], strict=True):
        directory = require_received_directory(root, directory)
        index = _parse_index(source["index_json"].encode(), source["index_sha256"])
        for name, limit, pin in _members(index):
            require_received_directory(root, (directory / name).parent)
            files[pin] = _encode(_file(directory, name, limit, pin))
    for path, pin in receipts:
        files[pin.lower()] = _encode(read_report(Path(path), pin.lower(), maximum=MAX_RECEIPT_BYTES))
    raw = canonical({"schema": SCHEMA, "dossier": content, "files": files}) + b"\n"
    if len(raw) > MAX_KIT_BYTES:
        raise ValueError("SERIES_KIT_TOO_LARGE")
    return raw


def _parse(raw):
    try:
        kit = strict(raw)
    except (ValueError, RecursionError) as error:
        raise ValueError("SERIES_KIT_INVALID") from error
    if (not isinstance(kit, dict) or set(kit) != {"schema", "dossier", "files"} or kit["schema"] != SCHEMA
            or not isinstance(kit["dossier"], dict) or not isinstance(kit["files"], dict)
            or canonical(kit) + b"\n" != raw):
        raise ValueError("SERIES_KIT_INVALID")
    series = kit["dossier"].get("series")
    if (not isinstance(series, dict) or series.get("scope") != "ALL"
            or not isinstance(series.get("handoffs"), list) or not 2 <= len(series["handoffs"]) <= MAX_BATCHES
            or not isinstance(series.get("receipts"), list) or len(series["receipts"]) > MAX_RECEIPTS):
        raise ValueError("SERIES_KIT_INVALID")
    return kit["dossier"], kit["files"]


def _decode(files, pin, limit):
    if not isinstance(pin, str) or not SHA256.fullmatch(pin):
        raise ValueError("SERIES_KIT_INVALID")
    value = files.get(pin)
    if not isinstance(value, str) or len(value) > 4 * ((limit + 2) // 3):
        raise ValueError("SERIES_KIT_MEMBER_INVALID")
    try:
        raw = b64decode(value, validate=True)
    except ValueError as error:
        raise ValueError("SERIES_KIT_MEMBER_INVALID") from error
    if len(raw) > limit or _encode(raw) != value or sha256(raw).hexdigest() != pin:
        raise ValueError("SERIES_KIT_MEMBER_MISMATCH")
    return raw


def _materialize(scratch, series, files):
    used, handoffs, receipts = set(), [], []
    for i, source in enumerate(series["handoffs"]):
        if not isinstance(source, dict) or not isinstance(source.get("index_json"), str):
            raise ValueError("SERIES_KIT_INVALID")
        raw = source["index_json"].encode()
        if len(raw) > MAX_INDEX_BYTES:
            raise ValueError("SERIES_KIT_INVALID")
        pin = source.get("index_sha256")
        index = _parse_index(raw, pin)
        directory = scratch / f"batch-{i:02d}"
        directory.mkdir()
        (directory / "index.json").write_bytes(raw)
        for name, limit, digest in _members(index):
            # Only _members can choose a filename, using locally defined roles.
            path = directory / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(_decode(files, digest, limit))
            used.add(digest)
        handoffs.append((directory, pin))
    for i, receipt in enumerate(series["receipts"]):
        if not isinstance(receipt, dict):
            raise ValueError("SERIES_KIT_INVALID")
        pin = receipt.get("sha256")
        path = scratch / f"receipt-{i:02d}.json"
        path.write_bytes(_decode(files, pin, MAX_RECEIPT_BYTES))
        receipts.append((path, pin))
        used.add(pin)
    if used != files.keys():
        raise ValueError("SERIES_KIT_UNLISTED_MEMBER")
    return handoffs, receipts


@contextmanager
def originals(root, kit):
    path, pin = kit
    raw = read_report(Path(path), pin.lower(), maximum=MAX_KIT_BYTES)
    dossier, files = _parse(raw)
    local = root / ".local"
    local.mkdir(exist_ok=True)
    require_received_directory(root, local, allow_local_root=True)
    with TemporaryDirectory(dir=local, prefix=".investigation-") as scratch:
        handoffs, receipts = _materialize(Path(scratch), dossier["series"], files)
        yield handoffs, receipts, canonical(dossier) + b"\n"
