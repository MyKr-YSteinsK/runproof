"""An operator can transfer a complete round without bundling the private master."""

import base64
from pathlib import Path

from . import blind_review as review, decision_handout as handout
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


LIMIT = 352 * 1024
MEMBERS = (*review.PAPERS, "report")


def encode(files, cards_pin):
    """Preserve all four originals, including noncanonical reply order and whitespace."""
    return canonical({
        "schema": "runproof-paper-round/v1",
        "cards_sha256": cards_pin,
        "report_sha256": review._digest(files["report"]),
        "files": {key: base64.b64encode(files[key]).decode("ascii") for key in MEMBERS},
    })


def collect(replies, report):
    if len(replies) != 3 or sorted(row[0] for row in replies) != list(review.PAPERS):
        raise ValueError("EXPECTED_THREE_PAPERS")
    files = {key: handout.read_pinned(path, pin) for key, path, pin in replies}
    files["report"] = handout.read_pinned(*report)
    return files


def open_round(source, cards_pin):
    raw = handout.read_pinned(*source, limit=LIMIT)
    try:
        packet = strict(raw)
        if not isinstance(packet, dict) or not isinstance(packet.get("files"), dict):
            raise ValueError
        records = packet["files"]
        if records.keys() != set(MEMBERS) or not all(isinstance(s, str) for s in records.values()):
            raise ValueError
        files = {key: base64.b64decode(records[key], validate=True) for key in MEMBERS}
    except (ValueError, RecursionError):
        raise ValueError("INVALID_ROUND") from None
    if any(len(member) > handout.LIMIT for member in files.values()):
        raise ValueError("ROUND_MEMBER_TOO_LARGE")
    if packet.get("cards_sha256") != cards_pin:
        raise ValueError("ROUND_MASTER_MISMATCH")
    if encode(files, cards_pin) != raw:
        raise ValueError("ROUND_CONTENT_MISMATCH")
    return files


def recheck(common, sheets, links, files):
    """The original report binds the reply digests. Recompute it from the exact bytes."""
    replies = [(key, files[key], review._digest(files[key])) for key in review.PAPERS]
    report = files["report"]
    return review._collect(common, sheets, links, replies, check=(report, review._digest(report)))


def restore(files, new_directory):
    # Never take a path from the packet. Keep an interrupted export out of any existing folder.
    folder = handout.packet_path(Path(new_directory) / "report.json").parent
    try:
        folder.mkdir()
    except FileExistsError:
        raise ValueError("OUTPUT_EXISTS") from None
    return {key: handout.deliver(files[key], (), save=folder / (key + ".json")) for key in MEMBERS}
