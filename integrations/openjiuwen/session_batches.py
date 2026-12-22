"""Contribute and reconcile separately held session originals against one pinned resend request."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import session_resend as resend
from .batch_report import save_report
from .review_sessions import MAX_FILES, comparison_summary, inspect_folder, review
from .session_folder import index_files, new_directory, save_file


def _manifest(request_pin, pins):
    return canonical({"schema": "runproof.session-contribution/v1", "request_sha256": request_pin.lower(),
                      "originals": sorted(pins)}) + b"\n"


def _members(records):
    """Bind each original to its execution, role and the observations it actually contains."""
    result = {}
    for record in records:
        order, ops = record["operations"]
        identity = record["session_id"], record["record_sha256"], order.get("operation"), ops.get("operation")
        if record["witness_sha256"]:
            result[record["witness_sha256"]] = (identity, "witness")
        for a, b in zip(order["readings"], ops["readings"], strict=True):
            result[a["sha256"]] = (identity, "investigation", a, b)
    return result


def _verify_originals(folder, files):
    investigations, witnesses = [], []
    for item in folder.items(files.keys()):
        pin = item["sha256"]
        (witnesses if item["role"] == "witness" else investigations).append((files[pin], pin))
    # Use the ordinary verifier on every supplied byte stream. A subset's manual counts,
    # missing-pair blockers or status can never stand in for the complete comparison.
    actual = _members(review(investigations, witnesses)["records"])
    for selection in (folder.first, folder.second):
        declared = _members(strict(selection.raw)["records"])
        for pin in files.keys() & selection.pins:
            if declared[pin] != actual.get(pin):
                raise ValueError("CONTRIBUTION_RECORD_MISMATCH")


def _read_batch(folder, request_pin, directory, pin):
    files = index_files(directory)
    pin = pin.lower()
    if pin not in files:
        raise ValueError("BATCH_PIN_NOT_FOUND")
    files.pop(pin)
    if not files or not files.keys() <= folder.missing:
        raise ValueError("BATCH_UNEXPECTED_ORIGINALS")
    # Recreate the only admissible manifest from independently anchored inputs.
    if sha256(_manifest(request_pin, files)).hexdigest() != pin:
        raise ValueError("BATCH_REQUEST_OR_FILES_MISMATCH")
    _verify_originals(folder, files)
    return files


def contribute(directory, line, request, output):
    target = new_directory(resend.ROOT, output)
    resend.separate(target, directory)
    folder = inspect_folder(directory, line)
    wanted = resend.requested(folder, request)
    if folder.extra:
        raise ValueError("CONTRIBUTION_UNLISTED_FILES")
    selected = {pin: folder.files[pin] for pin in wanted & folder.files.keys()}
    if not selected:
        raise ValueError("NO_REQUESTED_ORIGINALS")
    _verify_originals(folder, selected)
    with ExitStack() as cleanup:
        resend.copy_originals(folder, selected, target, cleanup)
        _, pin = save_file(target / "batch.json", _manifest(request[1], selected), cleanup)
        if index_files(target).keys() != set(selected) | {pin}:
            raise ValueError("RESEND_OUTPUT_MISMATCH")
        cleanup.pop_all()
    return {"status": "CONTRIBUTION_PREPARED", "request_sha256": request[1].lower(),
            "batch_sha256": pin, "prepared": folder.items(selected.keys())}


def collect(directory, line, request, batches, *, receipt=None, output=None, details=None):
    if not 1 <= len(batches) <= MAX_FILES or (receipt is not None and output is not None):
        raise ValueError("INVALID_BATCH_SELECTION")
    folder = resend.received_folder(directory, line, request)
    request_pin = request[1].lower()
    inputs = [directory, *(path for path, _ in batches)]
    returned, rows = {}, []
    for index, (path, pin) in enumerate(batches, 1):
        try:
            files = _read_batch(folder, request_pin, path, pin)
        except (OSError, ValueError) as exc:
            code = str(exc) if isinstance(exc, ValueError) else "FILE_UNAVAILABLE"
            raise ValueError(f"BATCH_{index}_{code.removeprefix('BATCH_')}") from exc
        rows.append({"batch_sha256": pin.lower(), "added": sorted(files.keys() - returned.keys()),
                     "duplicates": sorted(files.keys() & returned.keys())})
        returned.update(files)
    missing = folder.missing - returned.keys()
    if output is not None:
        if missing:
            raise ValueError("BATCHES_INCOMPLETE")
        target = new_directory(resend.ROOT, output)
        resend.separate(target, *inputs)
        return resend.restore_files(folder, line, returned, target, details=details)

    result = {"schema": "runproof.session-collection/v1", "request_sha256": request_pin,
              "status": "COLLECTING" if missing else "READY_TO_REBUILD",
              "requested": len(folder.missing), "received": len(returned),
              "batches": rows, "remaining": folder.items(missing)}
    if receipt is not None:
        resend.separate(Path(receipt), *inputs, product_local_session.ROOT)
        save_report(resend.ROOT, receipt, canonical(result) + b"\n")
    return result


def _progress(result, zh):
    lines = [f"{result['status']} · {result['received']}/{result['requested']}",
             "仅记录收件，尚未重算业务结论。" if zh else "Receipt only. No business outcome has been established."]
    for index, row in enumerate(result["batches"], 1):
        added, duplicates = len(row["added"]), len(row["duplicates"])
        lines.append(f"第 {index} 批 · 新增 {added} · 重复 {duplicates}" if zh
                     else f"Batch {index} · Added {added} · Duplicate {duplicates}")
    labels = {"investigation": "调查", "witness": "原凭证", "before": "仅旧版", "review": "仅新版", "both": "两版共用"}
    for item in result["remaining"]:
        role, version = item["role"], item["version"]
        label = f"仍缺 {labels[role]} · {labels[version]}" if zh else f"Missing {role} · {version}"
        lines.append(f"{label} · {item['sha256']}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("contribute", "progress", "restore"):
        cmd = sub.add_parser(action, allow_abbrev=False)
        cmd.add_argument("directory", type=Path)
        cmd.add_argument("pins", help="Independently received before=… review=… scope=… line")
        cmd.add_argument("--request", nargs=2, metavar=("FILE", "SHA256"), required=True)
        cmd.add_argument("--output", type=Path, required=action != "progress",
                         help="New directory under .local, or optional new progress JSON")
        if action != "contribute":
            cmd.add_argument("--batch", nargs=2, action="append", required=True, metavar=("DIRECTORY", "SHA256"))
            cmd.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.action == "contribute":
            print(json.dumps(contribute(args.directory, args.pins, args.request, args.output)))
            return 0
        details = {}
        progress = args.action == "progress"
        result = collect(args.directory, args.pins, args.request, args.batch, details=details,
                         receipt=args.output if progress else None, output=None if progress else args.output)
        zh = args.summary == "zh-CN"
        if not args.summary:
            print(json.dumps(result))
        elif progress:
            print(_progress(result, zh))
        else:
            print(comparison_summary(result, zh, details=details))
        return 2 if result["status"] in ("COLLECTING", "MANUAL_REVIEW_REQUIRED") else 0
    except (OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
