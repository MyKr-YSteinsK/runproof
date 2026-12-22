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
from .batch_report import read_report, save_report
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


def _row(pin, originals, seen):
    return {"batch_sha256": pin.lower(), "added": sorted(originals - seen),
            "duplicates": sorted(originals & seen)}


def _snapshot(folder, request_pin, rows, received):
    missing = folder.missing - received
    return {"schema": "runproof.session-collection/v1", "request_sha256": request_pin,
            "status": "COLLECTING" if missing else "READY_TO_REBUILD",
            "requested": len(folder.missing), "received": len(received),
            "batches": rows, "remaining": folder.items(missing)}


def _previous(folder, request_pin, previous):
    # Reconstruct a v1 receipt, including duplicate placement and every batch manifest.
    # This can check a prior claim's consistency, never the presence of its originals.
    raw = read_report(Path(previous[0]), previous[1].lower())
    try:
        batches = strict(raw)["batches"]
        if not isinstance(batches, list) or len(batches) > MAX_FILES:
            raise ValueError
        rows, seen = [], set()
        for row in batches:
            pins = set(row["added"] + row["duplicates"])
            if not pins or not pins <= folder.missing:
                raise ValueError
            pin = sha256(_manifest(request_pin, pins)).hexdigest()
            rows.append(_row(pin, pins, seen))
            seen.update(pins)
        if canonical(_snapshot(folder, request_pin, rows, seen)) + b"\n" != raw:
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError, OverflowError) as exc:
        raise ValueError("PREVIOUS_PROGRESS_MISMATCH") from exc
    return seen, {row["batch_sha256"] for row in rows}


def _changes(folder, previous, rows, current):
    old, old_batches = previous
    batches = {row["batch_sha256"] for row in rows}
    return {"retained": folder.items(old & current), "not_presented": folder.items(old - current),
            "newly_presented": folder.items(current - old), "still_missing": folder.items(folder.missing - old - current),
            "missing_batches": sorted(old_batches - batches), "new_batches": sorted(batches - old_batches)}


def collect(directory, line, request, batches, *, receipt=None, output=None, details=None, previous=None):
    if (not batches and previous is None or len(batches) > MAX_FILES
            or output is not None and (receipt is not None or previous is not None)):
        raise ValueError("INVALID_BATCH_SELECTION")
    folder = resend.received_folder(directory, line, request)
    request_pin = request[1].lower()
    prior = _previous(folder, request_pin, previous) if previous is not None else None
    inputs = [directory, *(path for path, _ in batches)]
    returned, rows = {}, []
    for index, (path, pin) in enumerate(batches, 1):
        try:
            files = _read_batch(folder, request_pin, path, pin)
        except (OSError, ValueError) as exc:
            code = str(exc) if isinstance(exc, ValueError) else "FILE_UNAVAILABLE"
            raise ValueError(f"BATCH_{index}_{code.removeprefix('BATCH_')}") from exc
        rows.append(_row(pin, files.keys(), returned.keys()))
        returned.update(files)
    missing = folder.missing - returned.keys()
    if output is not None:
        if missing:
            raise ValueError("BATCHES_INCOMPLETE")
        target = new_directory(resend.ROOT, output)
        resend.separate(target, *inputs)
        return resend.restore_files(folder, line, returned, target, details=details)

    result = _snapshot(folder, request_pin, rows, returned.keys())
    raw = canonical(result) + b"\n"
    if prior is not None:
        # The next shift needs only its own snapshot, not a growing chain of reports.
        result = {**result, "previous_sha256": previous[1].lower(),
                  "current_sha256": sha256(raw).hexdigest(),
                  "changes": _changes(folder, prior, rows, returned.keys())}
    if receipt is not None:
        resend.separate(Path(receipt), *inputs, product_local_session.ROOT)
        save_report(resend.ROOT, receipt, raw)
    return result


def _progress(result, zh):
    lines = [f"{result['status']} · {result['received']}/{result['requested']}",
             "仅记录收件，尚未重算业务结论。" if zh else "Receipt only. No business outcome has been established."]
    for index, row in enumerate(result["batches"], 1):
        added, duplicates = len(row["added"]), len(row["duplicates"])
        lines.append(f"第 {index} 批 · 新增 {added} · 重复 {duplicates}" if zh
                     else f"Batch {index} · Added {added} · Duplicate {duplicates}")
    labels = {"investigation": "调查", "witness": "原凭证", "before": "仅旧版", "review": "仅新版", "both": "两版共用"}
    if "changes" in result:
        lines.append("上次记录与本次所交材料对照，不推断遗失原因。" if zh else "Previous record vs. files presented now. Cause unknown.")
        for key, cn, en in (("not_presented", "上次有，本次未交", "Not presented again"),
                            ("still_missing", "两次都缺", "Missing both times"),
                            ("newly_presented", "本次新增", "New this time"),
                            ("retained", "两次都有", "Present both times"),
                            ("missing_batches", "未再提交的批次", "Absent batch manifests"),
                            ("new_batches", "新批次", "New batch manifests")):
            items = result["changes"][key]
            lines.append(f"{cn if zh else en} · {len(items)}")
            for item in items:
                if isinstance(item, str):
                    lines.append(item)
                else:
                    role, version = item["role"], item["version"]
                    lines.append(f"{labels[role]} · {labels[version]} · {item['sha256']}" if zh
                                 else f"{role} · {version} · {item['sha256']}")
        lines.append("Previous SHA-256 " + result["previous_sha256"])
        return "\n".join(lines)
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
            cmd.add_argument("--batch", nargs=2, action="append", default=[], required=action == "restore",
                             metavar=("DIRECTORY", "SHA256"))
            cmd.add_argument("--summary", choices=("zh-CN", "en-US"))
        if action == "progress":
            cmd.add_argument("--previous", nargs=2, metavar=("RECEIPT", "SHA256"))
    args = parser.parse_args(argv)
    try:
        if args.action == "contribute":
            print(json.dumps(contribute(args.directory, args.pins, args.request, args.output)))
            return 0
        details = {}
        progress = args.action == "progress"
        result = collect(args.directory, args.pins, args.request, args.batch, details=details,
                         receipt=args.output if progress else None, output=None if progress else args.output,
                         previous=args.previous if progress else None)
        zh = args.summary == "zh-CN"
        if not args.summary:
            print(json.dumps(result))
        elif progress:
            print(_progress(result, zh))
            if args.output:
                pin = result.get("current_sha256") or sha256(canonical(result) + b"\n").hexdigest()
                print(("本次记录" if zh else "Saved receipt") + " SHA-256 " + pin)
        else:
            print(comparison_summary(result, zh, details=details))
        return 2 if result["status"] in ("COLLECTING", "MANUAL_REVIEW_REQUIRED") else 0
    except (OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
