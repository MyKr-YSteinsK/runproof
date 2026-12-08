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
        "CONFIRMED_ROLLED_BACK": "已查到原请求的回滚证据，配置保持原版本。",
        "NEEDS_REVIEW": "请保留原请求号，暂停写入，取得原库的可信回执后再核对。",
        "REJECTED": "请从原交接记录核对请求号、文件和摘要，再提交核验。",
        "TARGET_MISMATCH": "这份快照来自另一套数据库。请暂停写入，按原请求号核对原库。",
        "READBACK_UNAVAILABLE": "没有取得原库快照。请保留原请求号并暂停写入。",
        "REQUEST_NUMBER_MISMATCH": "所选请求号与文件里的原请求号不符。请核对原交接记录。",
    },
    "en-US": {
        "CONFIRMED_COMMITTED": "The original request receipt matches its saved history.",
        "CONFIRMED_ROLLED_BACK": "The original request was rolled back and the configuration kept its initial version.",
        "NEEDS_REVIEW": "Keep the original request number and pause writes until trusted evidence is available.",
        "REJECTED": "Check the request number, files, and fingerprints against the original handoff.",
        "TARGET_MISMATCH": "This snapshot came from a different database. Pause writes and investigate the original database.",
        "READBACK_UNAVAILABLE": "No snapshot is available. Keep the original request number and pause writes.",
        "REQUEST_NUMBER_MISMATCH": "The selected request number differs from the one in the original intent file.",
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


def _check_file_sha256(expected):
    if not _matches(expected, HEX + "{64}"):
        raise InvalidEvidence("INVALID_FILE_SHA256")


def _matching_bytes(raw, expected):
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise InvalidEvidence("FILE_TOO_LARGE")
    if not hmac.compare_digest(sha256(raw).hexdigest(), expected):
        raise InvalidEvidence("FILE_DIGEST_MISMATCH")
    return raw


def _pinned_bytes(path, expected):
    _check_file_sha256(expected)
    with path.open("rb") as stream:
        return _matching_bytes(stream.read(MAX_ARTIFACT_BYTES + 1), expected)


def _parse_file(raw):
    try:
        return strict(raw)
    except (ValueError, RecursionError) as error:
        raise InvalidEvidence("MALFORMED_EVIDENCE") from error


def _pinned(path, expected):
    return _parse_file(_pinned_bytes(path, expected))


def _check_request(intent, number):
    if not _matches(number, NUMBER):
        raise InvalidEvidence("INVALID_REQUEST_NUMBER")
    if intent["operation"]["number"] != number:
        raise InvalidEvidence("REQUEST_NUMBER_MISMATCH")


def main(argv=None, *, investigate=False):
    parser = argparse.ArgumentParser(
        description="Verify a ConfigCenter fixture save offline with independently retained SHA-256 values.",
        allow_abbrev=not investigate,
    )
    parser.add_argument("intent", type=Path)
    parser.add_argument("--intent-sha256", required=True)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--snapshot-sha256")
    if investigate:
        parser.add_argument("--request", required=True, action="append", help="original ConfigCenter request number")
        parser.add_argument("--summary", choices=tuple(SUMMARY), help="show a readable explanation on stderr")
    args = parser.parse_args(argv)
    if (args.snapshot is None) != (args.snapshot_sha256 is None):
        parser.error("--snapshot and --snapshot-sha256 must be supplied together")

    try:
        intent = _intent(_pinned(args.intent, args.intent_sha256))
        if investigate:
            if len(args.request) != 1:
                raise InvalidEvidence("INVALID_REQUEST_NUMBER")
            _check_request(intent, args.request[0])
        if args.snapshot is None:
            result = inspect_save(intent)
        else:
            try:
                snapshot = _pinned(args.snapshot, args.snapshot_sha256)
            except OSError:
                result = inspect_save(intent)
            else:
                result = inspect_save(intent, _snapshot(snapshot))
    except OSError:
        result = {"status": "REJECTED", "reason": "ORIGINAL_INTENT_UNAVAILABLE"}
    except InvalidEvidence as error:
        result = {"status": "REJECTED", "reason": str(error)}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    if investigate and args.summary:
        messages = SUMMARY[args.summary]
        print(messages.get(result["reason"], messages[result["status"]]), file=sys.stderr)
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
