"""Transfer a verified RunProof evidence directory as a single ZIP file."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from integrations.jiuwenswarm.saved_files import require_received_directory

from .batch_handoff import MAX_INDEX_BYTES, ROLE_LIMITS, _bounded, _parse_index, _recheck, _write, verify
from .batch_report import MAX_BYTES as MAX_REPORT_BYTES, read_report
from .review_batch import MAX_REQUESTS, ROOT


MAX_ARCHIVE_BYTES = MAX_INDEX_BYTES + MAX_REPORT_BYTES + MAX_REQUESTS * sum(ROLE_LIMITS.values()) + 128 * 1024


def _file(directory, name, limit, pin):
    raw = _bounded(directory / name, limit)
    if sha256(raw).hexdigest() != pin:
        raise ValueError("BATCH_ARCHIVE_FILE_DIGEST_MISMATCH")
    return raw


def _members(index):
    yield "review.json", MAX_REPORT_BYTES, index["report_sha256"]
    for number, roles in enumerate(index["cases"], start=1):
        for name, pin in sorted(roles.items()):
            yield f"case-{number:02d}/{name}", ROLE_LIMITS[name], pin


def _archive_path(path):
    path = Path(os.path.abspath(path))
    require_received_directory(ROOT, path.parent, allow_local_root=True)
    if path.suffix.lower() != ".zip" or ":" in path.name or path.is_reserved():
        raise ValueError("BATCH_ARCHIVE_PATH_INVALID")
    return path


def pack(source, expected, archive):
    source = require_received_directory(ROOT, source)
    verify(source, expected)
    raw = _bounded(source / "index.json", MAX_INDEX_BYTES)
    index = _parse_index(raw, expected)
    archive = _archive_path(archive)
    if archive.is_relative_to(source):
        raise ValueError("BATCH_ARCHIVE_OVERLAPS_SOURCE")
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_STORED) as zipped:
        zipped.writestr("index.json", raw)
        for name, limit, pin in _members(index):
            require_received_directory(ROOT, (source / name).parent)
            zipped.writestr(name, _file(source, name, limit, pin))
    data = stream.getvalue()
    with ExitStack() as cleanup:
        _write(archive, data, cleanup)
        cleanup.pop_all()
    return {"status": "PACKED", "archive_sha256": sha256(data).hexdigest(), "index_sha256": expected}


def _read_member(archive, name, limit):
    info = archive.getinfo(name)
    if info.compress_type != ZIP_STORED or info.file_size > limit or info.compress_size != info.file_size:
        raise ValueError("BATCH_ARCHIVE_MEMBER_INVALID")
    with archive.open(info) as handle:
        raw = handle.read(limit + 1)
    if len(raw) != info.file_size:
        raise ValueError("BATCH_ARCHIVE_MEMBER_INVALID")
    return raw


def unpack(archive, expected, target):
    archive = _archive_path(archive)
    target = Path(os.path.abspath(target))
    require_received_directory(ROOT, target.parent, allow_local_root=True)
    if ":" in target.name or target.is_reserved():
        raise ValueError("BATCH_ARCHIVE_PATH_INVALID")
    data = _bounded(archive, MAX_ARCHIVE_BYTES)
    with ZipFile(BytesIO(data), "r") as zipped:
        names = zipped.namelist()
        if "index.json" not in names or len(set(names)) != len(names):
            raise ValueError("BATCH_ARCHIVE_MEMBERS_MISMATCH")
        raw = _read_member(zipped, "index.json", MAX_INDEX_BYTES)
        index = _parse_index(raw, expected)
        members = list(_members(index))
        if set(names) != {"index.json", *(name for name, _, _ in members)}:
            raise ValueError("BATCH_ARCHIVE_MEMBERS_MISMATCH")
        with ExitStack() as cleanup:
            target.mkdir(mode=0o700)
            cleanup.callback(target.rmdir)
            for number in range(1, len(index["cases"]) + 1):
                case = target / f"case-{number:02d}"
                case.mkdir(mode=0o700)
                cleanup.callback(case.rmdir)
            for name, limit, pin in members:
                content = _read_member(zipped, name, limit)
                if sha256(content).hexdigest() != pin:
                    raise ValueError("BATCH_ARCHIVE_FILE_DIGEST_MISMATCH")
                _write(target / name, content, cleanup)
            report = read_report(target / "review.json", index["report_sha256"])
            result = _recheck(target, index, report)
            _write(target / "index.json", raw, cleanup)
            cleanup.pop_all()
    return result | {"handoff": {"status": "VERIFIED_BY_RECOMPUTATION", "index_sha256": expected,
                                 "report_sha256": index["report_sha256"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ("pack", "unpack"):
        command = commands.add_parser(operation, allow_abbrev=False)
        command.add_argument("directory", type=Path)
        command.add_argument("--archive", type=Path, required=True)
        command.add_argument("--index-sha256", type=str.lower, required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "pack":
            result = pack(args.directory, args.index_sha256, args.archive)
        else:
            result = unpack(args.archive, args.index_sha256, args.directory)
    except FileExistsError:
        print(json.dumps({"status": "REJECTED", "reason": "BATCH_ARCHIVE_OUTPUT_EXISTS"}))
        return 3
    except (ValueError, OSError, RuntimeError, BadZipFile) as error:
        reason = str(error) if isinstance(error, ValueError) else "BATCH_ARCHIVE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(result, sort_keys=True))
    return 2 if result.get("manual_review") else 0


if __name__ == "__main__":
    raise SystemExit(main())
