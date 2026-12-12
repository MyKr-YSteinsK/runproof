"""Prepare or independently recheck a directory of original batch evidence."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path

from integrations.config_center.save_evidence import MAX_ARTIFACT_BYTES
from integrations.config_center.save_handoff import MAX_BYTES as MAX_NOTE_BYTES
from integrations.jiuwenswarm.saved_files import SHA256, read_saved_file, require_received_directory, require_saved_owner
from integrations.pydantic_ai.review_saved import MAX_ENTRY_BYTES, _prepared_arguments
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict
from runtime.runproof_runtime.effectwitness.product_local_verify import MAX_WITNESS

from .batch_report import read_report, report_bytes
from .review_batch import MAX_REQUESTS, ROOT, inspect_selections, read_selections, summarize


SCHEMA = "runproof.batch-evidence-handoff/v1"
MAX_INDEX_BYTES = 16 * 1024
ROLE_LIMITS = {
    "entry.json": MAX_ENTRY_BYTES,
    "investigation.json": MAX_WITNESS,
    "witness.json": MAX_WITNESS,
    "handoff.txt": MAX_NOTE_BYTES,
    "intent.json": MAX_ARTIFACT_BYTES,
    "snapshot.json": MAX_ARTIFACT_BYTES,
    "additional-snapshot.json": MAX_ARTIFACT_BYTES,
}


def _bounded(path, limit):
    raw = read_saved_file(path, limit)
    if len(raw) > limit:
        raise ValueError("BATCH_HANDOFF_FILE_TOO_LARGE")
    return raw


def _valid_digest(value):
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _parse_index(raw, expected):
    if not _valid_digest(expected):
        raise ValueError("INVALID_BATCH_HANDOFF_SHA256")
    if sha256(raw).hexdigest() != expected:
        raise ValueError("BATCH_HANDOFF_INDEX_DIGEST_MISMATCH")
    try:
        index = strict(raw)
    except (ValueError, RecursionError) as error:
        raise ValueError("BATCH_HANDOFF_INDEX_INVALID") from error
    if (not isinstance(index, dict) or set(index) != {"schema", "report_sha256", "cases"} or index["schema"] != SCHEMA
            or not _valid_digest(index["report_sha256"]) or not isinstance(index["cases"], list)
            or not 1 <= len(index["cases"]) <= MAX_REQUESTS):
        raise ValueError("BATCH_HANDOFF_INDEX_INVALID")
    for files in index["cases"]:
        if (not isinstance(files, dict) or "entry.json" not in files or not set(files) <= ROLE_LIMITS.keys()
                or not all(_valid_digest(pin) for pin in files.values())):
            raise ValueError("BATCH_HANDOFF_INDEX_INVALID")
    return index


def _recheck(directory, index, raw):
    entries, directories = [], []
    for number, files in enumerate(index["cases"], start=1):
        owner = require_received_directory(ROOT, directory / f"case-{number:02d}")
        if {file.name for file in owner.iterdir()} != set(files):
            raise ValueError("BATCH_HANDOFF_CASE_FILES_MISMATCH")
        for name, digest in files.items():
            if sha256(_bounded(owner / name, ROLE_LIMITS[name])).hexdigest() != digest:
                raise ValueError("BATCH_HANDOFF_FILE_DIGEST_MISMATCH")
        entry = owner / "entry.json"
        arguments = _prepared_arguments(entry, files["entry.json"])
        expected_roles = {"entry.json", *_roles(arguments)}
        if not set(files) <= expected_roles:
            raise ValueError("BATCH_HANDOFF_CASE_FILES_MISMATCH")
        entries.append((entry, files["entry.json"]))
        directories.append(owner)
    result = summarize(inspect_selections(read_selections(entries, directories)))
    if report_bytes(entries, result) != raw:
        raise ValueError("BATCH_REPORT_RESULT_MISMATCH")
    return result


def _roles(arguments):
    flags = set(arguments[3::2])
    if "--config-handoff-sha256" in flags:
        roles = ["handoff.txt", "intent.json", "snapshot.json"]
        if "--config-additional-snapshot-sha256" in flags:
            roles.append("additional-snapshot.json")
    else:
        roles = ["investigation.json"]
        if "--witness-sha256" in flags:
            roles.append("witness.json")
    return roles


def _capture(entry, pin):
    arguments = _prepared_arguments(entry, pin)
    owner = require_saved_owner(ROOT, Path(arguments[1]))
    raw_entry = _bounded(entry, MAX_ENTRY_BYTES)
    if sha256(raw_entry).hexdigest() != pin:
        raise ValueError("ENTRY_DIGEST_MISMATCH")
    files = {"entry.json": raw_entry}
    for role in _roles(arguments):
        try:
            files[role] = _bounded(owner / role, ROLE_LIMITS[role])
        except FileNotFoundError:
            continue
    return files


def _write(path, raw, cleanup):
    with path.open("xb") as stream:
        cleanup.callback(path.unlink)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def create(directory, report, expected, entries):
    raw = read_report(report, expected)
    if not 1 <= len(entries) <= MAX_REQUESTS:
        raise ValueError("BATCH_SIZE_OUT_OF_RANGE")
    directory = Path(os.path.abspath(directory))
    local = ROOT / ".local"
    if directory == local or not directory.is_relative_to(local):
        raise ValueError("BATCH_HANDOFF_OUTPUT_SCOPE")
    _plain(directory)
    if os.path.lexists(directory):
        raise ValueError("BATCH_HANDOFF_OUTPUT_EXISTS")
    index = {"schema": SCHEMA, "report_sha256": expected, "cases": []}
    with ExitStack() as cleanup:
        try:
            directory.mkdir(mode=0o700)
        except FileExistsError as error:
            raise ValueError("BATCH_HANDOFF_OUTPUT_EXISTS") from error
        cleanup.callback(directory.rmdir)
        for number, (entry, pin) in enumerate(entries, start=1):
            files = _capture(Path(entry), pin.lower())
            owner = directory / f"case-{number:02d}"
            owner.mkdir(mode=0o700)
            cleanup.callback(owner.rmdir)
            index["cases"].append({name: sha256(content).hexdigest() for name, content in files.items()})
            for name, content in files.items():
                _write(owner / name, content, cleanup)
        result = _recheck(directory, index, raw)
        _write(directory / "review.json", raw, cleanup)
        index_raw = canonical(index) + b"\n"
        _write(directory / "index.json", index_raw, cleanup)
        cleanup.pop_all()
    return result | {"handoff": {"status": "SAVED", "index_sha256": sha256(index_raw).hexdigest(), "report_sha256": expected}}


def verify_with_index(directory, expected, *, include_index=False):
    directory = require_received_directory(ROOT, directory)
    raw_index = _bounded(directory / "index.json", MAX_INDEX_BYTES)
    index = _parse_index(raw_index, expected)
    intended = {"index.json", "review.json"} | {f"case-{number:02d}" for number in range(1, len(index["cases"]) + 1)}
    if {file.name for file in directory.iterdir()} != intended:
        raise ValueError("BATCH_HANDOFF_DIRECTORY_FILES_MISMATCH")
    raw = read_report(directory / "review.json", index["report_sha256"])
    result = _recheck(directory, index, raw)
    handoff = {"status": "VERIFIED_BY_RECOMPUTATION", "index_sha256": expected, "report_sha256": index["report_sha256"]}
    if include_index:
        handoff["index_json"] = raw_index.decode("utf-8")
    return result | {"handoff": handoff}, index


def verify(directory, expected):
    result, _ = verify_with_index(directory, expected)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    send = commands.add_parser("create", allow_abbrev=False)
    send.add_argument("directory", type=Path, help="new directory under .local for the checked handoff")
    send.add_argument("--report", type=Path, required=True)
    send.add_argument("--report-sha256", type=str.lower, required=True)
    send.add_argument("--entry", nargs=2, required=True, action="append", metavar=("FILE", "SHA256"))
    receive = commands.add_parser("verify", allow_abbrev=False)
    receive.add_argument("directory", type=Path, help="received directory under .local")
    receive.add_argument("--index-sha256", type=str.lower, required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "create":
            result = create(args.directory, args.report, args.report_sha256, args.entry)
        else:
            result = verify(args.directory, args.index_sha256)
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "BATCH_HANDOFF_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(result, sort_keys=True))
    return 2 if result["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
