"""Verify one ConfigCenter save from pinned intent and read-only fixture evidence."""
from __future__ import annotations

import argparse
from hashlib import sha256
import hmac
import json
from pathlib import Path
import re
import sys

from runtime.runproof_runtime.effectwitness.product_local_contracts import strict
from .save_handoff import SAVE_CONFLICTS, handoff_text, read_handoff, read_pinned_handoff, verified_handoff


INTENT = "rpf-config-save-intent-v1"
SNAPSHOT = "rpf-config-save-snapshot-v1"
ROLLBACK_KIND = "FIXTURE_RECEIPT_COMPLETION_REJECTED"
MAX_ARTIFACT_BYTES = 32 * 1024
MAX_VERSION = 2**63 - 1
HEX = r"[0-9a-f]"
NUMBER = r"[A-Za-z0-9._-]{1,128}"
MYSQL_DATABASE = r"rpf_fixture_[a-z0-9_]{1,40}"
MYSQL_UUID = r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"
EXIT = {"CONFIRMED_COMMITTED": 0, "CONFIRMED_ROLLED_BACK": 0, "NEEDS_REVIEW": 2, "REJECTED": 3}
SUMMARY = {
    "zh-CN": {
        "CONFIRMED_COMMITTED": "已查到原请求的成功回执和对应历史。",
        "CONFIRMED_ROLLED_BACK": "原请求已回滚，配置保持原版本。记录此次保存未生效并结束此次调查。再次写入需要单独批准。",
        "NEEDS_REVIEW": "请保留原请求号，暂停写入，取得原库的可信回执后再核对。",
        "CONTRADICTORY_EVIDENCE": "同一请求的证据互相矛盾。请保留原请求号和两份材料，暂停写入并转人工核对。",
        "VERSION_CONTENT_CONFLICT": "两次读回对同一版的内容说法不同。请一并核对原请求历史与采集时的配置，保留快照，停写转人工。",
        "LOWER_VERSION": "补件版本低于原快照。请暂停写入，核对两次采集的顺序和来源。",
        "REJECTED": "请从原交接记录核对请求号、文件和摘要，再提交核验。",
        "TARGET_MISMATCH": "这份快照来自另一套数据库。请暂停写入，按原请求号核对原库。",
        "READBACK_UNAVAILABLE": "没有取得原库快照。请保留原请求号并暂停写入。",
        "REQUEST_NUMBER_MISMATCH": "所选请求号与文件里的原请求号不符。请核对原交接记录。",
        "MALFORMED_HANDOFF": "交接说明格式有误，请取得完整的原说明。",
        "HANDOFF_TOO_LARGE": "交接说明超过 2 KiB，请取得原说明。",
        "HANDOFF_UNAVAILABLE": "无法打开交接说明文件。请检查路径和读取权限。",
        "INVALID_HANDOFF_SHA256": "请输入交接说明文件的完整可信 SHA-256。",
        "HANDOFF_DIGEST_MISMATCH": "交接说明文件与可信 SHA-256 不符。请向交接人核对文件。",
        "HANDOFF_SNAPSHOT_REQUIRED": "请选择交接说明中登记的原快照。",
        "HANDOFF_SNAPSHOT_UNAVAILABLE": "原交接告知有快照，但该文件无法读取。",
        "HANDOFF_SNAPSHOT_UNEXPECTED": "原交接只含意图。请把新取到的快照作为补件提供。",
        "HANDOFF_RESULT_MISMATCH": "交接说明里的结论与原件复核不一致。请从原交接方确认说明。",
    },
    "en-US": {
        "CONFIRMED_COMMITTED": "The original request receipt matches its saved history.",
        "CONFIRMED_ROLLED_BACK": ("The original request rolled back and the configuration kept its initial version. "
                                  "Record that this save had no effect and close this investigation. "
                                  "Any further write requires separate approval."),
        "NEEDS_REVIEW": "Keep the original request number and pause writes until trusted evidence is available.",
        "CONTRADICTORY_EVIDENCE": "The evidence is contradictory. Keep the original request number and both files, pause writes, and request a manual review.",
        "VERSION_CONTENT_CONFLICT": "Different settings at the same version. Keep both snapshots, pause writes and request a manual review.",
        "LOWER_VERSION": "The additional version is lower. Pause writes and check the order and source of both snapshots.",
        "REJECTED": "Check the request number, files, and fingerprints against the original handoff.",
        "TARGET_MISMATCH": "This snapshot came from a different database. Pause writes and investigate the original database.",
        "READBACK_UNAVAILABLE": "No snapshot is available. Keep the original request number and pause writes.",
        "REQUEST_NUMBER_MISMATCH": "The selected request number differs from the one in the original intent file.",
        "MALFORMED_HANDOFF": "Paste or save the complete original handoff text.",
        "HANDOFF_TOO_LARGE": "The handoff text exceeds 2 KiB. Obtain the original summary.",
        "HANDOFF_UNAVAILABLE": "The handoff file could not be read. Check the path and permissions.",
        "INVALID_HANDOFF_SHA256": "Enter the complete trusted SHA-256 of the handoff file.",
        "HANDOFF_DIGEST_MISMATCH": "The handoff file does not match the trusted SHA-256. Check it with the sender.",
        "HANDOFF_SNAPSHOT_REQUIRED": "Select the original snapshot listed in the handoff.",
        "HANDOFF_SNAPSHOT_UNAVAILABLE": "The snapshot listed in the handoff could not be read.",
        "HANDOFF_SNAPSHOT_UNEXPECTED": "This handoff includes the intent only. Supply a new snapshot as additional evidence.",
        "HANDOFF_RESULT_MISMATCH": "The reported conclusion differs from this recheck. Confirm the summary with the sender.",
    },
}


class InvalidEvidence(ValueError):
    pass


def _require(condition):
    if not condition:
        raise InvalidEvidence("MALFORMED_EVIDENCE")


def _object(value, fields, optional=()):
    _require(type(value) is dict and set(fields) <= value.keys() <= set(fields) | set(optional))
    return value


def _matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_VERSION


def _target(value):
    target = _object(value, ("sourceCommit", "jarSha256", "id"), ("database", "serverUuid"))
    for key, size in (("sourceCommit", 40), ("jarSha256", 64), ("id", 32)):
        _require(_matches(target[key], HEX + f"{{{size}}}"))
    if "database" in target or "serverUuid" in target:
        _require(_matches(target.get("database"), MYSQL_DATABASE) and _matches(target.get("serverUuid"), MYSQL_UUID))


def _operation(value):
    operation = _object(value, ("app", "env", "key", "number", "kind", "intentSha256"))
    for key, size in (("app", 100), ("env", 50), ("key", 200)):
        field = operation[key]
        _require(isinstance(field, str) and bool(field.strip()) and len(field) <= size)
    _require(operation["kind"] == "CONFIG_UPSERT" and _matches(operation["number"], NUMBER)
             and _matches(operation["intentSha256"], HEX + "{64}"))


def _state(value):
    state = _object(value, ("version", "settingsSha256"))
    _require(_integer(state["version"], 1) and _matches(state["settingsSha256"], HEX + "{64}"))


def _intent(value):
    intent = _object(value, ("schema", "target", "operation", "before", "desired"))
    _require(intent["schema"] == INTENT)
    _target(intent["target"])
    _operation(intent["operation"])
    _state(intent["before"])
    _state(intent["desired"])
    _require(intent["desired"]["version"] == intent["before"]["version"] + 1)
    return intent


def _snapshot(value):
    snapshot = _object(value, ("schema", "target", "operation", "current", "originalHistory",
                               "historyCount", "namespaceRevision", "receipt"), ("rollback",))
    _require(snapshot["schema"] == SNAPSHOT)
    _target(snapshot["target"])
    _operation(snapshot["operation"])
    for field in ("current", "originalHistory"):
        if snapshot[field] is not None:
            _state(snapshot[field])
    _require(_integer(snapshot["historyCount"]) and _integer(snapshot["namespaceRevision"]))
    if snapshot["receipt"] is not None:
        receipt = _object(snapshot["receipt"], ("status", "result"))
        if receipt["status"] == "MATCHING_RECEIPT":
            _state(receipt["result"])
        else:
            _require(receipt["status"] in ("DIFFERENT_REQUEST", "INVALID_RECEIPT") and receipt["result"] is None)
    if "rollback" in snapshot:
        rollback = _object(snapshot["rollback"], ("kind", "httpStatus", "serverLogSha256"))
        _require("database" not in snapshot["target"] and rollback["kind"] == ROLLBACK_KIND and rollback["httpStatus"] == 500
                 and _matches(rollback["serverLogSha256"], HEX + "{64}"))
    return snapshot


def _result(status, reason, intent, snapshot=None, original_version=None):
    current = snapshot["current"] if snapshot is not None else None
    return {"status": status, "reason": reason, "requestNumber": intent["operation"]["number"],
            "originalVersion": original_version, "currentVersion": current["version"] if current else None}


def inspect_save(intent, snapshot=None):
    """Evaluate a named save. The caller must establish independent evidence provenance."""
    intent = _intent(intent)
    if snapshot is None:
        return _result("NEEDS_REVIEW", "READBACK_UNAVAILABLE", intent)
    snapshot = _snapshot(snapshot)
    if snapshot["target"] != intent["target"]:
        return _result("NEEDS_REVIEW", "TARGET_MISMATCH", intent)
    if snapshot["operation"] != intent["operation"]:
        return _result("NEEDS_REVIEW", "ORIGINAL_REQUEST_MISMATCH", intent)

    current = snapshot["current"]
    original = snapshot["originalHistory"]
    receipt = snapshot["receipt"]
    rollback = "rollback" in snapshot
    desired = intent["desired"]
    if receipt is not None:
        if rollback:
            return _result("NEEDS_REVIEW", "CONTRADICTORY_EVIDENCE", intent, snapshot)
        if receipt["status"] != "MATCHING_RECEIPT":
            return _result("NEEDS_REVIEW", receipt["status"], intent, snapshot)
        if (receipt["result"] != desired or original != desired or snapshot["historyCount"] < 1
                or snapshot["namespaceRevision"] < 1 or current is None
                or current["version"] < desired["version"]
                or (current["version"] == desired["version"] and current != desired)):
            return _result("NEEDS_REVIEW", "HISTORY_OR_STATE_MISMATCH", intent, snapshot)
        return _result("CONFIRMED_COMMITTED", "ORIGINAL_RECEIPT_AND_HISTORY_MATCH", intent,
                       snapshot, desired["version"])
    if rollback:
        if current == intent["before"] and original is None:
            return _result("CONFIRMED_ROLLED_BACK", "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE", intent, snapshot)
        return _result("NEEDS_REVIEW", "CONTRADICTORY_EVIDENCE", intent, snapshot)
    return _result("NEEDS_REVIEW", "ORIGINAL_RECEIPT_MISSING", intent, snapshot)


def snapshot_settings(intent, result, snapshot):
    """Compare the joint value/description digest only after inspect_save bound this readback.

    This describes one capture. It cannot settle a missing receipt or name the field that changed.
    """
    if (result["reason"] not in {"ORIGINAL_RECEIPT_AND_HISTORY_MATCH", "OBSERVED_ROLLBACK_AND_UNCHANGED_STATE",
                                "ORIGINAL_RECEIPT_MISSING"}
            or not snapshot or not snapshot["current"] or snapshot["target"] != intent["target"]
            or snapshot["operation"] != intent["operation"]):
        return None
    current = snapshot["current"]
    if result["reason"] == "ORIGINAL_RECEIPT_MISSING":
        # A missing receipt remains unresolved. Don't offer even a descriptive match
        # for a capture that disagrees with known states at the same version.
        start, history = intent["before"], snapshot["originalHistory"]
        if current["version"] <= start["version"] and current != start:
            return None
        if history and (history != intent["desired"] or not snapshot["historyCount"]
                        or not snapshot["namespaceRevision"] or current["version"] < history["version"]
                        or (current["version"] == history["version"] and current != history)):
            return None
    observed = current["settingsSha256"]
    target = observed == intent["desired"]["settingsSha256"]
    before = observed == intent["before"]["settingsSha256"]
    if target:
        return "BOTH" if before else "TARGET"
    return "BEFORE" if before else "NEITHER"


def settings_text(match, result, locale):
    if match is None:
        return ""
    zh = locale == "zh-CN"
    note = {
        "BOTH": ("与目标和保存前都一致，单看内容分不出是否保存。", "Matches both the target and the starting state. Contents alone cannot prove a save."),
        "TARGET": ("与保存目标一致。", "Matches the save target."),
        "BEFORE": ("与保存前一致，与目标不同。这一点本身不能证明回滚。",
                   "Matches the starting state and differs from the target. This alone cannot prove a rollback."),
        "NEITHER": ("与目标和保存前都不同。可能只改了说明。", "Differs from both the target and the starting state. Only the description might have changed."),
    }[match][0 if zh else 1]
    saved = result.get("originalVersion")
    if saved is not None and result["currentVersion"] != saved:
        note += ("版本已更高，中间的变化需查历史。" if zh else
                 " The version is higher. Check history for intervening changes.")
    if result["reason"] == "ORIGINAL_RECEIPT_MISSING":
        note += "缺原回执，仍不能确认保存。" if zh else " Without the original receipt the save remains unconfirmed."
    return ("采集时的配置值和说明合起来看，" if zh else "Value and description at capture · ") + note


def _check_file_sha256(expected):
    if not _matches(expected, HEX + "{64}"):
        raise InvalidEvidence("INVALID_FILE_SHA256")


def _matching_bytes(raw, expected):
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise InvalidEvidence("FILE_TOO_LARGE")
    if not hmac.compare_digest(sha256(raw).hexdigest(), expected):
        raise InvalidEvidence("FILE_DIGEST_MISMATCH")
    return raw


def _read_bytes(path, maximum):
    with path.open("rb") as stream:
        return stream.read(maximum + 1)


def _pinned_bytes(path, expected, *, read_bytes=_read_bytes):
    _check_file_sha256(expected)
    return _matching_bytes(read_bytes(path, MAX_ARTIFACT_BYTES), expected)


def _parse_file(raw):
    try:
        return strict(raw)
    except (ValueError, RecursionError) as error:
        raise InvalidEvidence("MALFORMED_EVIDENCE") from error


def _pinned(path, expected, *, read_bytes=_read_bytes):
    return _parse_file(_pinned_bytes(path, expected, read_bytes=read_bytes))


def _check_request(intent, number):
    if not _matches(number, NUMBER):
        raise InvalidEvidence("INVALID_REQUEST_NUMBER")
    if intent["operation"]["number"] != number:
        raise InvalidEvidence("REQUEST_NUMBER_MISMATCH")


def _inspect_file(intent, path, expected, *, read_bytes=_read_bytes):
    if path is None:
        return inspect_save(intent), None, None
    try:
        snapshot = _pinned(path, expected, read_bytes=read_bytes)
    except OSError:
        return inspect_save(intent), None, None
    return inspect_save(intent, _snapshot(snapshot)), expected, snapshot


def _read_original_handoff(args):
    try:
        if args.handoff_sha256 is not None:
            _, note = read_pinned_handoff(args.handoff, args.handoff_sha256)
            return note
        return read_handoff(args.handoff)
    except OSError as error:
        raise InvalidEvidence("HANDOFF_UNAVAILABLE") from error
    except ValueError as error:
        raise InvalidEvidence(str(error)) from error


def recheck_handoff(note, intent_path, snapshot_path, *, read_bytes=_read_bytes, settings=None):
    """Recompute a parsed handoff and retain the pinned intent for supplementary evidence."""
    result, checked, intent, snapshot = recheck_handoff_details(note, intent_path, snapshot_path, read_bytes=read_bytes)
    if settings is not None and checked is not None:
        settings.append(snapshot_settings(intent, result, snapshot))
    return result, checked, intent


def recheck_handoff_details(note, intent_path, snapshot_path, *, read_bytes=_read_bytes):
    """Also keep the exact parsed snapshot for cross-readback state checks."""
    intent_sha = note["intentSha256"]
    snapshot_sha = note["snapshotSha256"]
    if snapshot_sha is not None and snapshot_path is None:
        raise InvalidEvidence("HANDOFF_SNAPSHOT_REQUIRED")
    if snapshot_sha is None and snapshot_path is not None:
        raise InvalidEvidence("HANDOFF_SNAPSHOT_UNEXPECTED")
    intent = _intent(_pinned(intent_path, intent_sha, read_bytes=read_bytes))
    _check_request(intent, note["requestNumber"])
    original, verified_sha, snapshot = _inspect_file(intent, snapshot_path, snapshot_sha, read_bytes=read_bytes)
    if verified_sha is None and snapshot_sha is not None:
        raise InvalidEvidence("HANDOFF_SNAPSHOT_UNAVAILABLE")
    checked_note = verified_handoff(original, intent["before"]["version"], intent_sha, verified_sha)
    if checked_note is not None and checked_note != note:
        original = {"status": "REJECTED", "reason": "HANDOFF_RESULT_MISMATCH", "original": original}
        checked_note = None
    return original, checked_note, intent, snapshot


def recheck_additional_details(intent, intent_sha256, path, expected_sha256, *, read_bytes=_read_bytes):
    """Check an extra snapshot with the intent retained by the original handoff recheck."""
    try:
        additional, additional_sha, snapshot = _inspect_file(intent, path, expected_sha256, read_bytes=read_bytes)
    except InvalidEvidence as error:
        return {"status": "REJECTED", "reason": str(error)}, None, None
    record = (verified_handoff(additional, intent["before"]["version"], intent_sha256, additional_sha)
              if additional_sha is not None else None)
    return additional, record, snapshot


def recheck_additional_snapshot(intent, intent_sha256, path, expected_sha256, *, read_bytes=_read_bytes):
    return recheck_additional_details(intent, intent_sha256, path, expected_sha256, read_bytes=read_bytes)[:2]


class ReadbackChecks:
    """Track only verified snapshots of one request, in the supplied order."""

    def __init__(self):
        self.terminal = {}
        self.versions = {}
        self.conflict_versions = {}
        self.previous = None
        self.issues = []

    def observe(self, slot, result, snapshot):
        status, reason = result["status"], result["reason"]
        if reason in SAVE_CONFLICTS:
            self.issues.append({"slot": slot, "reason": reason})
        if status.startswith("CONFIRMED_"):
            for other, index in self.terminal.items():
                if status != other:
                    self.issues.append({"slot": slot, "reason": "CONTRADICTORY_EVIDENCE", "against": index})
            self.terminal.setdefault(status, slot)

        # A newer read can still describe the same version in its history.
        # History is evidence about content, never a step back in capture time.
        current = snapshot and snapshot["current"]
        for point in (current, snapshot and snapshot["originalHistory"]):
            if point is None:
                continue
            version, value = point["version"], point["settingsSha256"]
            first, contents = self.versions.setdefault(version, (slot, set()))
            if first == slot:
                contents.add(value)
            elif contents != {value} and (slot, first) not in self.conflict_versions:
                self.conflict_versions[slot, first] = str(version)
                self.issues.append({"slot": slot, "reason": "VERSION_CONTENT_CONFLICT", "against": first})
        if current is None:
            return {}
        version = current["version"]
        previous, self.previous = self.previous, (slot, version)
        if previous is None:
            return {}
        index, last = previous
        if version < last:
            self.issues.append({"slot": slot, "reason": "LOWER_VERSION", "against": index})
        return {"comparedTo": index, "change": "HIGHER" if version > last else "EQUAL" if version == last else "LOWER"}


def compare_snapshots(original, additional, *, original_pin, additional_pin, original_snapshot, additional_snapshot):
    comparable = additional_pin is not None
    combined = additional
    if comparable:
        checks = ReadbackChecks()
        checks.observe(0, original, original_snapshot)
        checks.observe(1, additional, additional_snapshot)
        if checks.issues:
            combined = {"status": "NEEDS_REVIEW", "reason": checks.issues[0]["reason"]}
    if comparable and original_pin == additional_pin:
        combined = combined | {"sameSnapshot": True}
    return combined | {
        "requestNumber": original["requestNumber"], "original": original, "additional": additional,
        "comparable": comparable,
    }


def _verify_files(args, investigate):
    if investigate and args.handoff is not None:
        note = _read_original_handoff(args)
        original, original_note, intent, snapshot = recheck_handoff_details(note, args.intent, args.snapshot)
        context = {"before": intent["before"]["version"], "claimed": note["beforeVersion"]}
        if original_note is not None:
            context["settings"] = [snapshot_settings(intent, original, snapshot)]
        if original_note is None or args.additional_snapshot is None:
            return original, original_note, context
        additional, additional_note, extra = recheck_additional_details(
            intent, note["intentSha256"], args.additional_snapshot, args.additional_snapshot_sha256)
        comparison = compare_snapshots(original, additional, original_pin=original_note["snapshotSha256"],
                                       original_snapshot=snapshot, additional_snapshot=extra,
                                       additional_pin=additional_note["snapshotSha256"] if additional_note else None)
        if (comparison["status"] != additional["status"]
                or comparison["reason"] != additional["reason"]):
            additional_note = None
        if additional_note is None or comparison["reason"] in SAVE_CONFLICTS:
            context.pop("settings", None)
        else:
            context["settings"].append(snapshot_settings(intent, additional, extra))
        return comparison, additional_note, context

    intent = _intent(_pinned(args.intent, args.intent_sha256))
    if investigate:
        if len(args.request) != 1:
            raise InvalidEvidence("INVALID_REQUEST_NUMBER")
        _check_request(intent, args.request[0])
    original, verified_sha, snapshot = _inspect_file(intent, args.snapshot, args.snapshot_sha256)
    record = (verified_handoff(original, intent["before"]["version"], args.intent_sha256, verified_sha)
              if investigate and args.print_handoff else None)
    return original, record, {"before": intent["before"]["version"],
                              "settings": [snapshot_settings(intent, original, snapshot)]}


def _summarize(result, locale, *, before=None, claimed=None, settings=()):
    zh = locale == "zh-CN"
    messages = SUMMARY[locale]
    reason = result["reason"]
    message = messages.get(reason, messages[result["status"]])
    if "additional" in result and not result["comparable"]:
        problem = {
            "READBACK_UNAVAILABLE": ("无法读取补充快照", "Cannot read the additional snapshot"),
            "ORIGINAL_REQUEST_MISMATCH": ("补充快照与原请求不符", "Additional snapshot does not match the original request"),
            "TARGET_MISMATCH": ("补充快照来自另一套数据库", "Additional snapshot belongs to a different database"),
            "FILE_DIGEST_MISMATCH": ("补充快照的指纹不符", "Additional snapshot digest mismatch"),
        }.get(reason, ("补充快照未通过核验", "Additional snapshot could not be verified"))
        message = (f"{problem[0]}。保留原交接，暂停写入，核对同一请求的补件与指纹。" if zh else
                   f"{problem[1]}. Keep the original handoff, pause writes and check the supplement and digest for this request.")
    print(message, file=sys.stderr)
    if before is None:
        return
    if reason == "HANDOFF_RESULT_MISMATCH" and claimed != str(before):
        print((f"交接声称保存前版本 {claimed}，原意图记录为 {before}。暂停写入。" if zh else
               f"Handoff claims version {claimed} before save, original intent records {before}. Pause writes."), file=sys.stderr)
    original = result.get("original", result)
    request = original["requestNumber"]
    print((f"原请求 {request} · 保存前版本 {before}" if zh else
           f"Original request {request} · Version before save {before}"), file=sys.stderr)

    def show(heading, evidence, slot=0):
        saved = evidence.get("originalVersion") or "—"
        observed = evidence.get("currentVersion") or "—"
        versions = (f"原请求保存版本 {saved}，快照采集时版本 {observed}" if zh
                    else f"Version saved by request {saved}, version at snapshot time {observed}")
        print(f"{heading} · {evidence['status']} · {evidence['reason']} · {versions}", file=sys.stderr)
        if settings and settings[slot]:
            print(settings_text(settings[slot], evidence, locale), file=sys.stderr)

    heading = "原件复核" if zh else "Original recheck"
    if reason == "HANDOFF_RESULT_MISMATCH":
        heading = "仅原件，交接未通过" if zh else "Original evidence only, handoff rejected"
    elif claimed is not None:
        heading = "交接复核" if zh else "Handoff recheck"
    show(heading, original)
    if result.get("sameSnapshot"):
        print(("补充文件与已核对的原快照逐字节相同。" if zh else
               "The additional file matches the verified original snapshot byte for byte."), file=sys.stderr)
    elif "additional" in result:
        show("补充快照" if zh else "Additional snapshot", result["additional"], 1)


def _print_handoff(record):
    text = handoff_text(record) + "\n"
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(text)
    else:
        binary.write(text.encode("ascii"))


class Once(argparse.Action):
    """Never silently drop an earlier file or its trusted digest."""
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} supplied more than once. For multiple snapshots use "
                         "integrations.config_center.save_followup with repeated --follow-up FILE SHA256.")
        setattr(namespace, self.dest, values)


def main(argv=None, *, investigate=False):
    parser = argparse.ArgumentParser(
        description="Verify a ConfigCenter fixture save offline with independently retained SHA-256 values.",
        allow_abbrev=not investigate,
    )
    parser.add_argument("intent", type=Path)
    parser.add_argument("--intent-sha256", action=Once, required=not investigate, type=str.lower)
    parser.add_argument("--snapshot", action=Once, type=Path)
    parser.add_argument("--snapshot-sha256", action=Once, type=str.lower)
    if investigate:
        parser.add_argument("--request", action="append", help="original ConfigCenter request number")
        parser.add_argument("--handoff", action=Once, type=Path, help="v1 handoff text from a trusted source")
        parser.add_argument("--handoff-sha256", action=Once, type=str.lower, help="trusted SHA-256 of the handoff file")
        parser.add_argument("--additional-snapshot", action=Once, type=Path, help="extra read-only evidence for the same request")
        parser.add_argument("--additional-snapshot-sha256", action=Once, type=str.lower,
                            help="independently retained digest for the additional snapshot")
        parser.add_argument("--print-handoff", action="store_true", help="print the independently verified v1 handoff text")
        parser.add_argument("--summary", choices=tuple(SUMMARY), help="show a readable explanation on stderr")
    args = parser.parse_args(argv)
    if investigate and args.handoff_sha256 is not None and args.handoff is None:
        parser.error("--handoff-sha256 requires --handoff")
    if not investigate or args.handoff is None:
        if investigate:
            missing = [flag for flag, value in (("--intent-sha256", args.intent_sha256), ("--request", args.request)) if value is None]
            if missing:
                parser.error("the following arguments are required: " + ", ".join(missing))
        if (args.snapshot is None) != (args.snapshot_sha256 is None):
            parser.error("--snapshot and --snapshot-sha256 must be supplied together")
    elif any(value is not None for value in (args.request, args.intent_sha256, args.snapshot_sha256)):
        parser.error("--handoff supplies --request, --intent-sha256 and --snapshot-sha256")
    if investigate:
        if (args.additional_snapshot is None) != (args.additional_snapshot_sha256 is None):
            parser.error("--additional-snapshot and --additional-snapshot-sha256 must be supplied together")
        if args.additional_snapshot is not None and args.handoff is None:
            parser.error("--additional-snapshot requires --handoff")

    record, context = None, {}
    try:
        result, record, context = _verify_files(args, investigate)
    except OSError:
        result = {"status": "REJECTED", "reason": "ORIGINAL_INTENT_UNAVAILABLE"}
    except InvalidEvidence as error:
        result = {"status": "REJECTED", "reason": str(error)}
    if investigate and args.print_handoff and record is not None:
        _print_handoff(record)
    else:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    if investigate and args.summary:
        _summarize(result, args.summary, **context)
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
