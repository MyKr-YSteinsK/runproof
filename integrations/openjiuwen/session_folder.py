"""Locate one flat session handoff using the three fingerprints supplied by its recipient."""

from hashlib import sha256
import os
from pathlib import Path
import re

from integrations.jiuwenswarm.saved_files import read_saved_file
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

from .batch_report import MAX_BYTES

# Keep these bounds and names compatible with receiveSessionFolder in the workbench.
PINS = re.compile(r"before=([a-f0-9]{64})\s+review=([a-f0-9]{64})\s+scope=([a-f0-9]{64})")
NAME = re.compile(r"\w[\w ().-]{0,190}\.json", re.IGNORECASE)
DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *\.", re.IGNORECASE)


def locate(directory, text):
    pins = PINS.fullmatch(text.strip().lower())
    if not pins or len(set(pins.groups())) != 3:
        raise ValueError("EXPECTED_THREE_DISTINCT_SESSION_PINS")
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

    # Hashes here only locate files. Both pinned lists are rebuilt by the regular verifier.
    before, review, scope = pins.groups()
    for role, pin in zip(("BEFORE", "REVIEW", "SCOPE"), pins.groups()):
        if pin not in files:
            raise ValueError(f"SESSION_FOLDER_{role}_NOT_FOUND")
    reports = [files.pop(before), before, files.pop(review), review]
    registration = (files.pop(scope), scope)
    return reports, files, registration
