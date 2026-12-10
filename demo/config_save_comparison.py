"""Verify a received comparison of three controlled ConfigCenter saves."""

import argparse
import os
from pathlib import Path
import re
import sys

from integrations.config_center.save_evidence import InvalidEvidence, SUMMARY, _pinned, recheck_handoff
from integrations.config_center.save_handoff import read_pinned_handoff
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest


SCHEMA = "runproof-config-save-comparison/v1"
CASES = {"committed": "CONFIRMED_COMMITTED", "rolled-back": "CONFIRMED_ROLLED_BACK", "needs-review": "NEEDS_REVIEW"}
LOCAL = Path(__file__).resolve().parents[1] / ".local"


def _read(path, maximum):
    path = _plain(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def _verify_case(folder, case, handoff_sha256):
    _, note = read_pinned_handoff(folder / "handoff.txt", handoff_sha256, read_bytes=_read)
    snapshot = folder / "snapshot.json"
    result, checked, intent = recheck_handoff(
        note, folder / "intent.json", snapshot if os.path.lexists(snapshot) else None, read_bytes=_read,
    )
    if checked is None:
        raise InvalidEvidence(result["reason"])
    if result["status"] != CASES[case]:
        raise InvalidEvidence("COMPARISON_CASE_MISMATCH")
    target = intent["target"]
    return result | {
        "case": case, "backend": "mysql" if "database" in target else "h2",
        "targetSha256": digest(target), "beforeVersion": intent["before"]["version"],
        "handoffSha256": handoff_sha256, "intentSha256": note["intentSha256"], "snapshotSha256": note["snapshotSha256"],
    }


def _rejected(error, case=None):
    reason = str(error)
    if isinstance(error, OSError):
        reason = "COMPARISON_FILE_UNAVAILABLE"
    elif not re.fullmatch(r"[A-Z_0-9]+", reason):
        reason = "MALFORMED_COMPARISON"
    result = {"status": "REJECTED", "reason": reason}
    if case is not None:
        result["case"] = case
    return result


def verify_folder(folder, expected_index):
    try:
        folder = Path(os.path.abspath(folder))
        if folder == LOCAL or not folder.is_relative_to(LOCAL):
            raise InvalidEvidence("COMPARISON_DIRECTORY_SCOPE")
        index = _pinned(folder / "comparison.json", expected_index, read_bytes=_read)
        if not isinstance(index, dict) or set(index) != {"schema", "handoffSha256"} or index["schema"] != SCHEMA:
            raise InvalidEvidence("MALFORMED_COMPARISON_INDEX")
        pins = index["handoffSha256"]
        if not isinstance(pins, dict) or set(pins) != set(CASES):
            raise InvalidEvidence("MALFORMED_COMPARISON_INDEX")
    except (ValueError, OSError, RecursionError) as error:
        return _rejected(error)
    rows = []
    for case in CASES:
        try:
            row = _verify_case(folder / case, case, pins[case])
        except (ValueError, OSError, RecursionError) as error:
            return _rejected(error, case)
        rows.append(row)
    if len({(row["targetSha256"], row["requestNumber"]) for row in rows}) != len(rows):
        return {"status": "REJECTED", "reason": "COMPARISON_DUPLICATE_OPERATION"}
    return {"status": "CONFIGCENTER_COMPARISON_CHECKED", "comparison_sha256": expected_index, "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="received comparison directory under .local")
    parser.add_argument("--expect-index-sha256", required=True, help="SHA-256 of comparison.json from a trusted source")
    parser.add_argument("--summary", choices=tuple(SUMMARY), help="print dispositions to stderr")
    args = parser.parse_args(argv)
    result = verify_folder(args.folder, args.expect_index_sha256)
    if args.summary and result["status"] == "CONFIGCENTER_COMPARISON_CHECKED":
        messages = SUMMARY[args.summary]
        for row in result["cases"]:
            print(f"{row['requestNumber']} · {messages[row['status']]}", file=sys.stderr)
    print(canonical(result).decode())
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
