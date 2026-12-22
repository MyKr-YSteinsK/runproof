"""Locate one flat session handoff using the three fingerprints supplied by its recipient."""

from hashlib import sha256
import os
from pathlib import Path
import re

from integrations.jiuwenswarm.saved_files import read_saved_file
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

from .batch_report import MAX_BYTES

# Keep these bounds and names compatible with receiveSessionFolder in the workbench.
PINS = re.compile(r"before=([a-f0-9]{64})\s+review=([a-f0-9]{64})\s+scope=([a-f0-9]{64})")
NAME = re.compile(r"\w[\w ().-]{0,190}\.json", re.IGNORECASE)
DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *\.", re.IGNORECASE)


def index_files(directory):
    root = _plain(Path(directory).absolute())
    files, names = {}, set()
    with os.scandir(root) as entries:
        for entry in entries:
            if len(files) >= 35:
                raise ValueError("SESSION_FOLDER_TOO_MANY_FILES")
            name = entry.name
            if not NAME.fullmatch(name) or DEVICE.match(name) or name.lower() in names:
                raise ValueError("SESSION_FOLDER_INVALID_NAME")
            names.add(name.lower())
            path = root / name
            raw = read_saved_file(path, MAX_BYTES)
            if not 1 <= len(raw) <= MAX_BYTES:
                raise ValueError("SESSION_FOLDER_INVALID_SIZE")
            pin = sha256(raw).hexdigest()
            if pin in files:
                raise ValueError("SESSION_FOLDER_DUPLICATE")
            files[pin] = path

    return files


def locate(directory, text):
    pins = PINS.fullmatch(text.strip().lower())
    if not pins or len(set(pins.groups())) != 3:
        raise ValueError("EXPECTED_THREE_DISTINCT_SESSION_PINS")
    files = index_files(directory)
    # Hashes here only locate files. Both pinned lists are rebuilt by the regular verifier.
    before, review, scope = pins.groups()
    for role, pin in zip(("BEFORE", "REVIEW", "SCOPE"), pins.groups()):
        if pin not in files:
            raise ValueError(f"SESSION_FOLDER_{role}_NOT_FOUND")
    reports = [files.pop(before), before, files.pop(review), review]
    registration = (files.pop(scope), scope)
    return reports, files, registration


def new_directory(root, path):
    directory = Path(os.path.abspath(path))
    local = root / ".local"
    if (not directory.is_relative_to(local) or directory == local or not directory.parent.is_dir()
            or directory.resolve().is_relative_to(product_local_session.ROOT.resolve())
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", directory.name) or directory.is_reserved()):
        raise ValueError("SUPPLEMENT_OUTPUT_SCOPE")
    _plain(directory)
    if os.path.lexists(directory):
        raise ValueError("SUPPLEMENT_OUTPUT_EXISTS")
    return directory


def save_file(path, data, cleanup):
    with path.open("xb") as stream:
        cleanup.callback(path.unlink)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    return str(path), sha256(data).hexdigest()
