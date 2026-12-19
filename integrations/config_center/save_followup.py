"""Recheck ordered ConfigCenter readbacks without losing earlier evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys

from integrations.jiuwenswarm.saved_files import read_saved_file
from .save_evidence import (
    MAX_ARTIFACT_BYTES, _check_file_sha256, _parse_file, _pinned_bytes,
    EXIT, InvalidEvidence, Once, SUMMARY, _pinned, _read_bytes, _read_original_handoff,
    _snapshot, inspect_save, recheck_handoff_details,
)
from .save_handoff import parse_handoff, verified_handoff

MAX_FOLLOW_UPS = 8
SCHEMA = "rpf-config-save-followup-v1"
CONFLICT = "CONTRADICTORY_EVIDENCE"
MESSAGES = {
    "LOWER_VERSION": ("版本低于前一份可比读回，请核对顺序", "Lower version, check the supplied order"),
    "VERSION_CONTENT_CONFLICT": ("同版本的配置内容冲突", "Different settings at the same version"),
    "ORIGINAL_REQUEST_MISMATCH": ("补错请求", "Different request"),
    "TARGET_MISMATCH": ("补件来自另一套数据库", "Different database"),
    "FILE_DIGEST_MISMATCH": ("文件指纹不符", "File digest mismatch"),
    "READBACK_UNAVAILABLE": ("缺少读回", "Readback unavailable"),
    CONFLICT: ("证据冲突", "Conflicting evidence"),
}


def _read_follow_up(intent, path, pin, read_bytes):
    try:
        snapshot = _snapshot(_pinned(path, pin, read_bytes=read_bytes))
        return inspect_save(intent, snapshot), snapshot
    except OSError:
        return {"status": "REJECTED", "reason": "READBACK_UNAVAILABLE"}, None
    except InvalidEvidence as error:
        return {"status": "REJECTED", "reason": str(error)}, None


def review(note, intent_path, snapshot_path, follow_ups, *, read_bytes=_read_bytes):
    """Slot zero is the handoff. Input order is supplied, never inferred from file dates."""
    if not 1 <= len(follow_ups) <= MAX_FOLLOW_UPS:
        raise InvalidEvidence("INVALID_FOLLOW_UP_COUNT")
    original, checked, intent, snapshot = recheck_handoff_details(
        note, intent_path, snapshot_path, read_bytes=read_bytes)
    if checked is None:
        raise InvalidEvidence(original["reason"])

    rows, seen, terminal, versions = [], {}, {}, {}
    previous = None
    issues = []
    for slot in range(len(follow_ups) + 1):
        if slot:
            path, pin = follow_ups[slot - 1]
            result, snapshot = _read_follow_up(intent, path, pin, read_bytes)
            record = verified_handoff(result, intent["before"]["version"], note["intentSha256"], pin)
        else:
            result, record = original, checked
        status, reason = result["status"], result["reason"]
        row = {"slot": slot, "status": status, "reason": reason}
        rows.append(row)
        if record is None:
            issues.append({"slot": slot, "reason": reason})
            continue

        row.update({key: record[key] for key in ("snapshotSha256", "originalVersion", "currentVersion")})
        pin = record["snapshotSha256"]
        if pin and pin in seen:
            row["duplicateOf"] = seen[pin]
        elif pin:
            seen[pin] = slot

        if reason in {CONFLICT, "DIFFERENT_REQUEST", "INVALID_RECEIPT", "HISTORY_OR_STATE_MISMATCH"}:
            issues.append({"slot": slot, "reason": reason})
        if status.startswith("CONFIRMED_"):
            for other, index in terminal.items():
                if status != other:
                    issues.append({"slot": slot, "reason": CONFLICT, "against": index})
            terminal.setdefault(status, slot)

        current = snapshot and snapshot["current"]
        if current is None:
            continue
        version = current["version"]
        first, digest = versions.setdefault(version, (slot, current["settingsSha256"]))
        if digest != current["settingsSha256"]:
            issues.append({"slot": slot, "reason": "VERSION_CONTENT_CONFLICT", "against": first})
        if previous is not None:
            index, last = previous
            row["comparedTo"] = index
            row["change"] = "HIGHER" if version > last else "EQUAL" if version == last else "LOWER"
            if version < last:
                issues.append({"slot": slot, "reason": "LOWER_VERSION", "against": index})
        previous = slot, version

    return {"schema": SCHEMA, "requestNumber": note["requestNumber"], "intentSha256": note["intentSha256"],
            "beforeVersion": note["beforeVersion"], "rows": rows, "issues": issues,
            "status": "NEEDS_REVIEW" if issues else rows[-1]["status"],
            "reason": issues[0]["reason"] if issues else rows[-1]["reason"]}


def _summary(result, locale):
    zh = locale == "zh-CN"
    def show(message):
        print(message, file=sys.stderr)

    show(f"{result['requestNumber']} · " + (f"保存前版本 {result['beforeVersion']}，按提交顺序核对" if zh
         else f"Version before save {result['beforeVersion']}, in supplied order"))
    for row in result["rows"]:
        slot = row["slot"]
        title = ("原交接" if zh else "Handoff") if not slot else (f"补件 {slot}" if zh else f"Follow-up {slot}")
        saved, observed = row.get("originalVersion") or "—", row.get("currentVersion") or "—"
        versions = f"原请求保存版本 {saved}，采集时版本 {observed}" if zh else f"Saved {saved}, observed {observed}"
        same = ""
        if "duplicateOf" in row:
            same = (" · 字节相同 #" if zh else " · Identical to #") + str(row["duplicateOf"])
        show(f"#{slot} {title} · {row['status']} · {row['reason']} · {versions}{same}")
    for item in result["issues"]:
        reason = item["reason"]
        message = MESSAGES.get(reason, (reason, reason))[0 if zh else 1]
        against = f" ↔ #{item['against']}" if "against" in item else ""
        show(f"#{item['slot']}{against} · {message}")
    show(SUMMARY[locale][result["status"]])


def _canonical(record):
    # Preserve the JSON types as well as the values (False is not slot 0).
    return (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _read_record(pair):
    path, pin = pair
    try:
        return _pinned(Path(path), pin.lower())
    except OSError as error:
        raise InvalidEvidence("RECORD_UNAVAILABLE") from error
    except InvalidEvidence as error:
        raise InvalidEvidence("RECORD_" + str(error)) from error


def _exchange(result, args, claimed):
    if not args.save_record and not args.check_record:
        return result
    if any("snapshotSha256" not in row for row in result["rows"]):
        return result | {"recordAction": "INCOMPLETE"}
    raw = _canonical(result)
    if args.check_record:
        if _canonical(claimed) != raw:
            raise InvalidEvidence("RECORD_RECOMPUTATION_MISMATCH")
        return result | {"recordAction": "MATCHED", "recordSha256": args.check_record[1].lower()}
    _write_new(args.save_record, raw)
    return result | {"recordAction": "SAVED", "recordSha256": sha256(raw).hexdigest()}


def _write_new(path, raw):
    try:
        with path.open("xb") as output:
            output.write(raw)
    except FileExistsError as error:
        raise InvalidEvidence("RECORD_ALREADY_EXISTS") from error
    except OSError as error:
        raise InvalidEvidence("RECORD_WRITE_FAILED") from error


MAX_RECEIVED_FILES = 16


def _requirements(claimed, note):
    """Use pinned identities to locate files. No business conclusion is accepted here."""
    if not isinstance(claimed, dict) or claimed.get("schema") != SCHEMA:
        raise InvalidEvidence("INVALID_REVIEW_RECORD")
    if any(claimed.get(key) != note[key] for key in ("intentSha256", "requestNumber", "beforeVersion")):
        raise InvalidEvidence("RECORD_HANDOFF_MISMATCH")
    rows = claimed.get("rows")
    if not isinstance(rows, list) or not 2 <= len(rows) <= MAX_FOLLOW_UPS + 1:
        raise InvalidEvidence("INVALID_REVIEW_RECORD")
    wanted = [{"role": "intent", "sha256": note["intentSha256"]}]
    for slot, row in enumerate(rows):
        if (not isinstance(row, dict) or type(row.get("slot")) is not int or row["slot"] != slot
                or "snapshotSha256" not in row):
            raise InvalidEvidence("INVALID_REVIEW_RECORD")
        pin = row["snapshotSha256"]
        if not slot:
            if any(row.get(key) != note[key] or key not in row
                   for key in ("snapshotSha256", "status", "reason", "originalVersion", "currentVersion")):
                raise InvalidEvidence("RECORD_HANDOFF_MISMATCH")
            if pin is None:
                continue
        _check_file_sha256(pin)
        if pin == note["intentSha256"]:
            raise InvalidEvidence("INVALID_REVIEW_RECORD")
        wanted.append({"role": "followUp" if slot else "snapshot", "slot": slot, "sha256": pin})
    return wanted


def _match_files(wanted, positions, problems, *, indexed):
    missing, matched, counts = [], [], {}
    for item in wanted:
        pin = item["sha256"]
        found = positions.get(pin)
        if not found:
            missing.append(item)
            continue
        index = counts.get(pin, 0)
        counts[pin] = index + 1
        matched.append(item | {"position": found[index] if index < len(found) else found[0]})
    if indexed:
        for pin, found in positions.items():
            for pos in found[counts.get(pin, 0):]:
                problems.append({"position": pos, "reason": "EXTRA_COPY" if pin in counts else "FILE_NOT_LISTED"})
    return {"matched": matched, "missing": missing, "unexpected": sorted(problems, key=lambda p: p["position"])}


def receive(record_pin, handoff_pin, files, *, read_bytes=read_saved_file, append=None):
    """Resolve an unordered selection from two trusted pins, then replay the strict verifier."""
    _check_file_sha256(record_pin)
    _check_file_sha256(handoff_pin)
    if record_pin == handoff_pin:
        raise InvalidEvidence("SAME_ANCHOR")
    if len(files) > MAX_RECEIVED_FILES:
        raise InvalidEvidence("TOO_MANY_FILES")
    sources, positions, problems = {}, {}, []
    for pos, path in enumerate(files, 1):
        try:
            raw = read_bytes(path, MAX_ARTIFACT_BYTES)
            if len(raw) > MAX_ARTIFACT_BYTES:
                raise InvalidEvidence("FILE_TOO_LARGE")
        except (OSError, InvalidEvidence) as error:
            problems.append({"position": pos, "reason": str(error) if isinstance(error, InvalidEvidence)
                             else "FILE_UNAVAILABLE"})
            continue
        pin = sha256(raw).hexdigest()
        positions.setdefault(pin, []).append(pos)
        sources.setdefault(pin, raw)

    wanted = [{"role": "record", "sha256": record_pin}, {"role": "handoff", "sha256": handoff_pin}]
    indexed = record_pin in sources and handoff_pin in sources
    if indexed:
        try:
            note = parse_handoff(sources[handoff_pin])
        except ValueError as error:
            raise InvalidEvidence("MALFORMED_HANDOFF") from error
        claimed = _parse_file(sources[record_pin])
        wanted.extend(_requirements(claimed, note))
    matches = _match_files(wanted, positions, problems, indexed=indexed)
    if matches["missing"] or matches["unexpected"]:
        return {"status": "NEEDS_REVIEW", "reason": "INCOMPLETE_FILES" if indexed else "MISSING_ANCHORS",
                "recordAction": "INCOMPLETE", **matches}

    def retained(pin, maximum):
        return sources[pin]

    pairs = [(item["sha256"], item["sha256"]) for item in wanted if item["role"] == "followUp"]
    result = review(note, note["intentSha256"], note["snapshotSha256"], pairs, read_bytes=retained)
    if any("snapshotSha256" not in row for row in result["rows"]) or _canonical(result) != _canonical(claimed):
        raise InvalidEvidence("RECORD_RECOMPUTATION_MISMATCH")
    matched = result | {"recordAction": "MATCHED", "recordSha256": record_pin,
                        "handoffSha256": handoff_pin, **matches}
    if append is None:
        return matched

    # Only a fully reconstructed record may be extended. Replay the very same
    # original bytes and keep all their positions, including repeated inputs.
    if len(pairs) >= MAX_FOLLOW_UPS:
        raise InvalidEvidence("FOLLOW_UP_LIMIT")
    path, pin = append
    try:
        sources[pin] = _pinned_bytes(path, pin, read_bytes=read_bytes)
    except OSError as error:
        raise InvalidEvidence("READBACK_UNAVAILABLE") from error
    updated = review(note, note["intentSha256"], note["snapshotSha256"], [*pairs, (pin, pin)], read_bytes=retained)
    last = updated["rows"][-1]
    if "snapshotSha256" not in last:
        raise InvalidEvidence(last["reason"])
    return {"recordAction": "EXTENDED", "previous": matched, "record": updated,
            "status": updated["status"], "reason": updated["reason"],
            "recordSha256": sha256(_canonical(updated)).hexdigest()}


def _inventory(folder):
    """Read only the top level of an explicitly selected, bounded evidence folder."""
    try:
        if folder.resolve(strict=True) != folder.absolute() or not stat.S_ISDIR(folder.lstat().st_mode):
            raise InvalidEvidence("INVALID_RECEIVE_FOLDER")
        items = {}
        with os.scandir(folder) as listing:
            for entry in listing:
                if len(items) == MAX_RECEIVED_FILES:
                    raise InvalidEvidence("TOO_MANY_FILES")
                path = Path(entry.path)
                info = path.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                    raise InvalidEvidence("INVALID_FOLDER_ENTRY")
                items[path] = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        return items
    except (OSError, RuntimeError) as error:
        raise InvalidEvidence("INVALID_RECEIVE_FOLDER") from error


def receive_folder(record_pin, handoff_pin, folder, *, append=None):
    _check_file_sha256(record_pin)
    _check_file_sha256(handoff_pin)
    entries = _inventory(folder)
    paths = sorted(entries, key=lambda p: p.name)
    result = receive(record_pin, handoff_pin, paths, append=append)
    if entries != _inventory(folder):
        raise InvalidEvidence("RECEIVE_FOLDER_CHANGED")
    for item in result.get("unexpected", []):
        item["name"] = paths[item["position"] - 1].name
    return result


def _folder_hint(reason, zh):
    if reason in ("INVALID_RECEIVE_FOLDER", "INVALID_FOLDER_ENTRY"):
        return ("请解压到空目录，选择直接存放原件的单层目录，不含子目录或链接。"
                if zh else "Extract into an empty folder. Select a flat folder of originals without subfolders or links.")
    if reason == "TOO_MANY_FILES":
        return (f"每组最多 {MAX_RECEIVED_FILES} 份文件，请单独整理这一组的原件。"
                if zh else f"Select only this group's originals, at most {MAX_RECEIVED_FILES} files.")
    if reason == "RECEIVE_FOLDER_CHANGED":
        return ("目录在核对期间发生变化。等复制结束后重新核对。"
                if zh else "The folder changed during review. Wait for copying to finish and check again.")
    return ""


# Keep the clipboard text identical to supplementRequest.ts. Only trusted pins and
# fixed slot names may appear, never paths, input content or a business decision.
def _request_text(result, record_pin, handoff_pin, side, locale):
    zh = locale == "zh-CN"
    names = {
        "record": ("调查记录", "Review record"), "handoff": ("交接说明", "Handoff"),
        "intent": ("原意图", "Intent"), "snapshot": ("原快照", "Original snapshot"), "followUp": ("补件", "Follow-up"),
    }
    groups = {}
    for item in result.get("missing", []):
        name = names[item["role"]][0 if zh else 1]
        if "slot" in item:
            name += f" #{item['slot']}"
        groups.setdefault(item["sha256"], []).append(name)
    if not groups:
        return ""
    scope = sha256(f"{record_pin}:{handoff_pin}".encode("ascii")).hexdigest()
    if result["reason"] == "MISSING_ANCHORS":
        heading = "请先补交以下材料" if zh else "Please send these files first"
    else:
        heading = "请按指纹各补交一份原件" if zh else "Please send one original per digest"
    lines = [f"RunProof · {side} · {heading} (SHA-256)"]
    for pin, roles in groups.items():
        lines.append(("待补 " if zh else "Needed ") + " · ".join([*roles, pin]))
    lines.append(("调查标识" if zh else "Review ID") + " · " + scope)
    return "\n".join(lines)


def _print_request(result, record_pin, handoff_pin, side, locale):
    text = _request_text(result, record_pin, handoff_pin, side, locale)
    if text:
        print(text)
    else:
        notice = ("未生成清单。请用 --summary 核对原件和状态。" if locale == "zh-CN" else
                  "No list produced. Check the originals and status with --summary.")
        print(notice, file=sys.stderr)


def _save_request(result, record_pin, handoff_pin, side, locale, path, *, folders=(), files=()):
    """Write a new list outside inventoried folders. Never truncate an old list."""
    if result["status"] == "REJECTED":
        print("EVIDENCE_REJECTED")
        return 3
    text = _request_text(result, record_pin, handoff_pin, side, locale)
    if not text:
        print("NO_REQUEST")
        return 3
    raw = (text + "\n").encode("utf-8")
    try:
        # Keep the destination distinct even from a selected file that is absent.
        if any(path.parent.samefile(folder) for folder in folders):
            print("OUTPUT_IN_RECEIVE_FOLDER")
            return 3
        if (os.name == "nt" and (":" in path.name or path.is_reserved())) or any(
                path.resolve() == selected.resolve() for selected in files):
            print("REQUEST_OUTPUT_CONFLICT")
            return 3
        _write_new(path, raw)
        if read_saved_file(path, len(raw)) != raw:
            raise OSError("REQUEST_WRITE_FAILED")
    except InvalidEvidence as error:
        print("REQUEST_ALREADY_EXISTS" if str(error) == "RECORD_ALREADY_EXISTS" else "REQUEST_WRITE_FAILED")
        return 3
    except (OSError, RuntimeError):
        print("REQUEST_WRITE_FAILED")
        return 3
    print("REQUEST_SAVED", sha256(raw).hexdigest())
    return 2


# Match the browser's input bound, trim and CRLF rules. The file supplies no
# fields to the verifier. Compare its entire text to the current rendering.
_REQUEST_LIMIT = 2048
_REQUEST_TRIM = ("\t\n\v\f\r \u00a0\ufeff\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007"
                 "\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000")


def _request_status(result, record_pin, handoff_pin, side, path):
    if result["status"] == "REJECTED":
        return "EVIDENCE_REJECTED"
    if not result.get("missing"):
        return "REQUEST_NOT_CURRENT"
    try:
        # One UTF-16 code unit takes up to three UTF-8 bytes. Also accept
        # BOM-marked UTF-16 text written by Windows PowerShell.
        raw = read_saved_file(path, 3 * _REQUEST_LIMIT + 3)
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        decoded = raw.decode(encoding)
    except (OSError, UnicodeError):
        return "REQUEST_UNAVAILABLE"
    if len(decoded.encode("utf-16-le")) > 2 * _REQUEST_LIMIT:
        return "REQUEST_UNAVAILABLE"
    text = decoded.strip(_REQUEST_TRIM).replace("\r\n", "\n")
    if text and any(text == _request_text(result, record_pin, handoff_pin, side, locale) for locale in SUMMARY):
        return "REQUEST_CURRENT"
    return "REQUEST_NOT_CURRENT"


def _check_request(result, record_pin, handoff_pin, side, path):
    status = _request_status(result, record_pin, handoff_pin, side, path)
    print(status)
    # A matching list always means something is still missing.
    return 2 if status == "REQUEST_CURRENT" else 3


def _file_summary(result, locale, *, paths=()):
    zh = locale == "zh-CN"
    labels = {"intent": "原意图", "snapshot": "原快照", "record": "调查记录", "handoff": "交接说明",
              "followUp": "补件"}
    for item in result["missing"]:
        role = labels[item["role"]] if zh else item["role"]
        slot = f" #{item['slot']}" if "slot" in item else ""
        print(f"{'缺少' if zh else 'Missing'} {role}{slot} · {item['sha256']}", file=sys.stderr)
    explanations = {
        "EXTRA_COPY": ("相同内容的副本过多", "Too many copies of the same content"),
        "FILE_NOT_LISTED": ("内容与清单中任何原件都不符", "Content matches no listed original"),
        "FILE_TOO_LARGE": (f"超过 {MAX_ARTIFACT_BYTES} 字节", f"Exceeds {MAX_ARTIFACT_BYTES} bytes"),
        "FILE_UNAVAILABLE": ("无法读取", "Could not read file"),
    }
    for item in result["unexpected"]:
        pos, reason = item["position"], item["reason"]
        filename = paths[pos - 1].name if paths else item.get("name")
        name = " " + json.dumps(filename, ensure_ascii=not filename.isprintable()) if filename else ""
        detail = explanations.get(reason, (reason, reason))[0 if zh else 1]
        print(f"{'所选文件' if zh else 'Selected file'} {pos}{name} · {reason} · {detail}", file=sys.stderr)
    if result["reason"] == "MISSING_ANCHORS":
        print("先核对调查记录与交接说明的指纹。" if zh else "Check the record and handoff digests first.", file=sys.stderr)
    elif result["missing"]:
        print("按上面的 SHA-256 补齐原件。改名不能修复内容差异。" if zh else
              "Obtain the originals by SHA-256. Renaming a file cannot fix a content mismatch.", file=sys.stderr)
    if result["unexpected"]:
        print("保留原件，另选一组符合清单的文件再核对。" if zh else
              "Keep the originals. Check again with a separate selection matching the list.", file=sys.stderr)
    if result["missing"]:
        print("材料未齐，暂停写入。" if zh else "Evidence incomplete. Pause writes.", file=sys.stderr)
    else:
        print("材料不符，暂停写入。" if zh else "Evidence mismatch. Pause writes.", file=sys.stderr)


def _receive_args(args):
    append = (Path(args.append_snapshot[0]), args.append_snapshot[1].lower()) if args.append_snapshot else None
    if args.folder:
        result = receive_folder(*args.receive, args.folder, append=append)
    else:
        result = receive(*args.receive, args.files or [], append=append)
    if result["recordAction"] == "EXTENDED" and args.save_as:
        try:
            if args.folder and args.save_as.parent.samefile(args.folder):
                raise InvalidEvidence("OUTPUT_IN_RECEIVE_FOLDER")
        except OSError as error:
            raise InvalidEvidence("RECORD_WRITE_FAILED") from error
        _write_new(args.save_as, _canonical(result["record"]))
        result["recordAction"] = "SAVED"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("intent", nargs="?", type=Path)
    parser.add_argument("--handoff", action=Once, type=Path)
    parser.add_argument("--handoff-sha256", action=Once, type=str.lower)
    parser.add_argument("--snapshot", action=Once, type=Path, help="original snapshot listed in the handoff")
    parser.add_argument("--follow-up", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="supply 1 to 8 readbacks in order with independent digests")
    parser.add_argument("--summary", choices=tuple(SUMMARY))
    lists = parser.add_mutually_exclusive_group()
    lists.add_argument("--print-request", action=Once, nargs=2, metavar=("GROUP", "LANG"),
                       help="with --receive, print only the web missing-file list for A or B in zh-CN or en-US")
    lists.add_argument("--save-request", action=Once, nargs=3, metavar=("GROUP", "LANG", "FILE"),
                       help="with --receive, create a new UTF-8 request outside the evidence folder")
    lists.add_argument("--check-request", action=Once, nargs=2, metavar=("GROUP", "FILE"),
                       help="with --receive, compare an old list for A or B. Exit 2 if current, 3 otherwise.")
    exchange = parser.add_mutually_exclusive_group()
    exchange.add_argument("--save-record", action=Once, type=Path, help="create a new portable review record")
    exchange.add_argument("--check-record", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                          help="verify the trusted record and recompute it from the original files")
    exchange.add_argument("--receive", nargs=2, action=Once, type=str.lower, metavar=("RECORD_SHA256", "HANDOFF_SHA256"),
                          help="match unordered files and recompute the pinned record")
    parser.add_argument("--append-snapshot", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                        help="after a complete --receive, check one separately pinned readback")
    parser.add_argument("--save-as", action=Once, type=Path,
                        help="save the extended review as a new file outside the received folder")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--files", action="extend", nargs="+", type=Path, metavar="FILE",
                         help="with --receive, select the record, handoff, intent and snapshots in any order")
    sources.add_argument("--folder", action=Once, type=Path,
                         help="with --receive, recheck one flat folder of up to 16 evidence files")
    args = parser.parse_args(argv)
    request = args.print_request or args.save_request or args.check_request
    if request:
        if request[0] not in ("A", "B") or (not args.check_request and request[1] not in SUMMARY):
            parser.error("use A or B, then zh-CN or en-US when printing or saving a list")
        if not args.receive or args.summary or args.append_snapshot or args.save_as:
            parser.error("list options require --receive without --summary, --append-snapshot or --save-as")
    if (args.append_snapshot and not args.receive) or (args.save_as and not args.append_snapshot):
        parser.error("--append-snapshot requires --receive and --save-as requires --append-snapshot")
    if args.receive:
        if any((args.intent, args.handoff, args.handoff_sha256 is not None, args.snapshot, args.follow_up)):
            parser.error("--receive takes the original evidence through --files or --folder")
    elif args.folder or args.files or not (args.intent and args.handoff and args.handoff_sha256 and args.follow_up):
        parser.error("supply intent, --handoff, --handoff-sha256 and --follow-up, or use --receive")
    try:
        if args.receive:
            result = _receive_args(args)
        else:
            claimed = _read_record(args.check_record) if args.check_record else None
            note = _read_original_handoff(args)
            result = review(note, args.intent, args.snapshot, [(Path(p), pin.lower()) for p, pin in args.follow_up])
            result = _exchange(result, args, claimed)
        if args.summary:
            if args.receive and result["recordAction"] == "INCOMPLETE":
                _file_summary(result, args.summary)
            elif "previous" in result:
                previous = result["previous"]
                title = "追加前 → 追加后" if args.summary == "zh-CN" else "Before → after"
                print(f"{title} · {previous['status']} → {result['status']}", file=sys.stderr)
                _summary(result["record"], args.summary)
            else:
                _summary(result, args.summary)
            if "recordAction" in result:
                print(result["recordAction"], result.get("recordSha256", ""), file=sys.stderr)
    except OSError:
        result = {"status": "REJECTED", "reason": "ORIGINAL_INTENT_UNAVAILABLE"}
    except InvalidEvidence as error:
        result = {"status": "REJECTED", "reason": str(error)}
    if args.receive and args.summary and result["status"] == "REJECTED":
        zh = args.summary == "zh-CN"
        print(result["reason"], "·", "暂停写入。" if zh else "Pause writes.", file=sys.stderr)
        hint = _folder_hint(result["reason"], zh)
        if hint:
            print(hint, file=sys.stderr)
        if args.folder and result["reason"] in ("INVALID_RECEIVE_FOLDER", "INVALID_FOLDER_ENTRY"):
            print("单组用 --folder 指向原件目录。对照包请用 review_diff 分别选择 A 和 B。" if zh else
                  "Use --folder for a single set. For a comparison, select A and B separately with review_diff.",
                  file=sys.stderr)
    if args.check_request:
        return _check_request(result, *args.receive, request[0], Path(request[1]))
    if args.save_request:
        return _save_request(result, *args.receive, request[0], request[1], Path(request[2]),
                             folders=(args.folder,) if args.folder else (), files=args.files or ())
    if args.print_request:
        _print_request(result, *args.receive, *args.print_request)
    else:
        print(json.dumps(result, sort_keys=True))
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
