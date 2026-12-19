# SPDX-License-Identifier: Apache-2.0
"""Read-only peer advice comparison. The host supplies already verified decisions.

This module has no RunProof imports. Only make_tool() needs openJiuwen.
Never pass an Agent's own answer as the reference.
"""

import json
import re


def _reference(expected):
    if not isinstance(expected, dict) or not 1 <= len(expected) <= 128:
        raise ValueError("INVALID_REFERENCE")
    for key, action in expected.items():
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", key):
            raise ValueError("INVALID_REFERENCE")
        if action not in ("hold", "close", "continue"):
            raise ValueError("INVALID_REFERENCE")
    return dict(expected)


def _validate_reply(reference, reply):
    if not isinstance(reply, dict) or reply.keys() != reference.keys():
        raise ValueError("REQUEST_MISMATCH")
    if any(value not in ("continue", "close", "hold", "retry") for value in reply.values()):
        raise ValueError("INVALID_ACTION")


def compare(expected, replies):
    """Check two or three complete advice maps, in caller order, without voting."""
    reference = _reference(expected)
    if not isinstance(replies, (tuple, list)) or len(replies) not in (2, 3):
        raise ValueError("ADVICE_COUNT")
    for reply in replies:
        _validate_reply(reference, reply)

    cases = []
    for key, supported in reference.items():
        actions = [reply[key] for reply in replies]
        wrong = [i for i, action in enumerate(actions, 1) if action != supported]
        repeated = [i for i in wrong if actions.count(actions[i - 1]) > 1]
        same = "SHARED_MISTAKE" if wrong else "SHARED_MATCH"
        cases.append({
            "id": key, "comparison": same if len(set(actions)) == 1 else "DISAGREEMENT",
            "unsupported_replies": wrong, "repeated_replies": repeated,
            "retry_replies": [i for i, action in enumerate(actions, 1) if action == "retry"],
        })
    return {
        "status": "PROPOSALS_COMPARED", "writes_authorized": False, "cases": cases,
        "differences": sum(bool(row["unsupported_replies"]) for row in cases),
        "disagreements": sum(row["comparison"] == "DISAGREEMENT" for row in cases),
        "repeated_mistakes": sum(bool(row["repeated_replies"]) for row in cases),
    }


def _majority(actions, positions, supported):
    """Strict majority of the specified file positions. Never use it to select a write."""
    if len(positions) == 1:
        return {"action": None, "positions": [], "finding": "ONE_FILE"}
    for i in positions:
        action = actions[i - 1]
        votes = [j for j in positions if actions[j - 1] == action]
        if len(votes) * 2 > len(positions):
            return {"action": action, "positions": votes,
                    "finding": "MATCH" if action == supported else "UNSUPPORTED"}
    return {"action": None, "positions": [], "finding": "NO_MAJORITY"}


def _audit(expected, replies, pins):
    """Show what a majority rule would miss, then remove only byte-identical copies."""
    result = compare(expected, replies)
    all_positions = list(range(1, len(replies) + 1))
    first_copies = [i for i, pin in enumerate(pins, 1) if pin not in pins[:i - 1]]
    totals = dict(any_retry=0, majority_retry=0, unsupported_majority=0, no_match=0, copy_sensitive=0)
    for case in result["cases"]:
        key = case["id"]
        actions = [reply[key] for reply in replies]
        original = _majority(actions, all_positions, expected[key])
        distinct = _majority(actions, first_copies, expected[key])
        no_match = len(case["unsupported_replies"]) == len(replies)
        changed = original["action"] != distinct["action"]
        case.update(majority=original, distinct_majority=distinct, no_match=no_match, copy_sensitive=changed)
        totals["any_retry"] += bool(case["retry_replies"])
        totals["majority_retry"] += original["action"] == "retry"
        totals["unsupported_majority"] += original["finding"] == "UNSUPPORTED"
        totals["no_match"] += no_match
        totals["copy_sensitive"] += changed
    return result | {"schema": "runproof-retry-audit/v1", "status": "ADVICE_AUDITED",
                     "reply_sha256": pins, "distinct_positions": first_copies, "counts": totals}


def _audit_summary(result, locale):
    import sys

    zh = locale == "zh-CN"

    def show(message):
        print(message, file=sys.stderr)

    def positions(values):
        return ", ".join(f"#{i}" for i in values) or "—"

    def majority(item):
        if item["finding"] == "ONE_FILE":
            return "仅一份，无法比较" if zh else "one file, no comparison"
        if item["action"] is None:
            return "无多数" if zh else "no majority"
        action = item["action"]
        if zh:
            action = {"hold": "暂停", "retry": "重试", "close": "结案", "continue": "继续"}[action]
        return f"{action} ({positions(item['positions'])})"

    if result["status"] == "REJECTED":
        show(f"{result['input']} · {result['reason']}")
        show("核对原件和独立取得的指纹，暂停写入。" if zh else
             "Check the originals and independently obtained digests. Pause writes.")
        return
    counts = result["counts"]
    if result["status"] == "AUDIT_RECOMPUTED":
        show("报告已从原件重算吻合。" if zh else "The report matches recomputation from the originals.")
    if zh:
        show(f"共 {len(result['cases'])} 笔。有人建议重试 {counts['any_retry']} 笔，多数建议重试 "
             f"{counts['majority_retry']} 笔。多数意见与参考不符 {counts['unsupported_majority']} 笔。")
    else:
        show(f"{len(result['cases'])} requests. Any retry: {counts['any_retry']}. "
             f"Majority retry: {counts['majority_retry']}. Unsupported majority: {counts['unsupported_majority']}.")
    if result["identical_replies"]:
        show(("相同字节只保留首份后，参与对照的位置 " if zh else "After retaining the first copy of each file: ")
             + positions(result["distinct_positions"]))
    for row in result["cases"]:
        if not row["unsupported_replies"] and not row["copy_sensitive"]:
            continue
        notes = [("多数意见 " if zh else "Majority: ") + majority(row["majority"])]
        if row["copy_sensitive"]:
            notes.append(("相同文件只算一次后 " if zh else "Counting identical files once: ")
                         + majority(row["distinct_majority"]))
        if row["retry_replies"]:
            notes.append(("建议重试 " if zh else "Retry proposed by ") + positions(row["retry_replies"]))
        if row["no_match"]:
            notes.append("没有一份符合参考" if zh else "No reply matches the reference")
        elif row["unsupported_replies"]:
            notes.append(("不符 " if zh else "Unsupported: ") + positions(row["unsupported_replies"]))
        show(row["id"] + " · " + " · ".join(notes))
    show("仅核对建议。文件不同不证明来源独立，多数意见不能批准重试。" if zh else
         "Advice only. Different files do not prove independent sources. A majority cannot authorize a retry.")


ROLES = ("baseline", "candidate", "retest")


def version_step(cases, replies, i):
    """Error transitions partition affected cases. A new retry can also replace another error."""
    before, after = replies[i - 1:i + 1]
    changes = {name: [] for name in ("regressions", "corrections", "changed_errors", "repeated_errors",
                                     "new_retries", "withdrawn_retries", "recurrences")}
    for row in cases:
        key = row["id"]
        answers = row["suggestions"]
        left, right = answers[i - 1:i + 1]
        if right["finding"] != "MATCH":
            if left["finding"] == "MATCH":
                changes["regressions"].append(key)
                if any(item["finding"] != "MATCH" for item in answers[:i - 1]):
                    changes["recurrences"].append(key)
            elif left["advice"] == right["advice"]:
                changes["repeated_errors"].append(key)
            else:
                changes["changed_errors"].append(key)
        elif left["finding"] != "MATCH":
            changes["corrections"].append(key)
        if left["advice"] != right["advice"]:
            if right["advice"] == "retry":
                changes["new_retries"].append(key)
            if left["advice"] == "retry":
                changes["withdrawn_retries"].append(key)
    return {
        "before": before["role"], "after": after["role"], "matched_change": after["matched"] - before["matched"],
        "same_bytes": before["advice_sha256"] == after["advice_sha256"],
        "same_choices": all(r["suggestions"][i - 1] == r["suggestions"][i] for r in cases),
        **changes,
    }


def _cases(reference, replies):
    return [{"id": key, "suggestions": [
        {"advice": reply[key], "finding": "MATCH" if reply[key] == reference[key] else "UNSUPPORTED"}
        for reply in replies]} for key in sorted(reference)]


def _score(reference, reply, pin, role):
    matched = sum(reply[key] == expected for key, expected in reference.items())
    return {"role": role, "advice_sha256": pin, "matched": matched, "differences": len(reference) - matched}


def _versions(reference, replies, pins):
    """Compare pinned originals in the declared order. Never derive roles from file names."""
    cases = _cases(reference, replies)
    versions = [_score(reference, reply, pin, ROLES[i])
                for i, (reply, pin) in enumerate(zip(replies, pins, strict=True))]
    return {
        "schema": "runproof-action-versions/v1", "status": "ADVICE_VERSIONS_COMPARED",
        "replies": versions,
        "steps": [version_step(cases, versions, i) for i in range(1, len(versions))],
        "differences": sum(any(row["finding"] != "MATCH" for row in case["suggestions"]) for case in cases),
        "writes_authorized": False,
    }


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_KEY")
        result[key] = value
    return result


def _reason(error):
    if isinstance(error, (json.JSONDecodeError, UnicodeError, RecursionError)):
        return "INVALID_JSON"
    if isinstance(error, ValueError) and re.fullmatch("[A-Z_]+", str(error)):
        return str(error)
    return "UNREADABLE_INPUT" if isinstance(error, OSError) else "INVALID_JSON"


def check_json(expected, replies_json):
    """Handle untrusted JSON without returning its content or a partial assessment."""
    try:
        if not isinstance(replies_json, str) or len(replies_json) > 65536 or len(replies_json.encode()) > 65536:
            raise ValueError("INVALID_SIZE")
        return compare(expected, json.loads(replies_json, object_pairs_hook=_unique))
    except (ValueError, RecursionError) as error:
        return {"status": "REJECTED", "reason": _reason(error), "writes_authorized": False}


def make_tool(expected):
    """Bind a private reference before exposing the proposal-only tool."""
    reference = _reference(expected)
    from openjiuwen.core.foundation.tool import tool

    @tool(name="compare_peer_actions",
          description="Check two or three proposed action maps against the host reference. No writes or approvals.")
    def compare_peer_actions(replies_json: str) -> dict:
        """Pass a JSON array of request-to-action maps. Actions are hold, close, continue or retry."""
        return check_json(reference, replies_json)

    return compare_peer_actions


def _read_local(path):
    from pathlib import Path
    import stat

    file = Path(path)
    if file.anchor.startswith(("\\\\", "//")):
        raise ValueError("LOCAL_FILE_REQUIRED")
    for part in (file, *file.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
            raise ValueError("LOCAL_FILE_REQUIRED")
        if part == file and not stat.S_ISREG(info.st_mode):
            raise ValueError("LOCAL_FILE_REQUIRED")
    with file.open("rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("INVALID_SIZE")
    return raw


def _decode_local(raw):
    # Decode separately so two malformed files cannot combine into a valid array.
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique), len(raw)


def _load_pinned(path, pin):
    from hashlib import sha256

    if not re.fullmatch("[0-9a-f]{64}", pin):
        raise ValueError("DIGEST_FORMAT")
    raw = _read_local(path)
    if sha256(raw).hexdigest() != pin:
        raise ValueError("DIGEST_MISMATCH")
    return _decode_local(raw)


def _json(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _regression(reference, replies, history, proof, current):
    latest, _ = _load_pinned(*current)
    _validate_reply(reference, latest)
    score = _score(reference, latest, current[1], "current")
    previous = history["replies"]
    cases = _cases(reference, [*replies, latest])
    return {
        "status": "CURRENT_ADVICE_CHECKED", "versions_sha256": proof,
        "reference_sha256": history["reference_sha256"], "current": score,
        "identical_to": [row["role"] for row in previous if row["advice_sha256"] == current[1]],
        "step": version_step(cases, [*previous, score], len(previous)),
        "differences": score["differences"], "issuer": "NOT_ESTABLISHED", "writes_authorized": False,
    }


def _evaluate_files(reference, advice, *, audit=False, versions=False, saved=None, current=None):
    """Read each file once and return either a complete comparison or a redacted rejection."""
    slot = "reference"
    try:
        if reference is None:
            raise ValueError("REFERENCE_COUNT")
        if len(advice or []) not in (2, 3):
            slot = "replies"
            raise ValueError("ADVICE_COUNT")
        expected, _ = _load_pinned(*reference)
        _reference(expected)
        replies = []
        size = len(advice) + 1  # Brackets and separators in the equivalent JSON array.
        for number, (file, pin) in enumerate(advice, 1):
            slot = f"reply_{number}"
            reply, length = _load_pinned(file, pin)
            size += length
            if size > 65536:
                raise ValueError("INVALID_SIZE")
            _validate_reply(expected, reply)
            replies.append(reply)
        pins = [pin for _, pin in advice]
        if audit:
            result = _audit(expected, replies, pins)
        elif versions:
            result = _versions(expected, replies, pins)
        else:
            result = compare(expected, replies) | {"reply_sha256": pins}
        result |= {
            "reference_sha256": reference[1],
            "identical_replies": [i for i, pin in enumerate(pins, 1) if pins.count(pin) > 1],
            "issuer": "NOT_ESTABLISHED",
        }
        if saved is not None:
            slot = "audit" if audit else "versions"
            source, proof = saved
            record, _ = _load_pinned(source, proof)
            # Compare every field, including JSON types. Input byte identity is checked separately.
            if _json(record) != _json(result):
                raise ValueError("AUDIT_MISMATCH" if audit else "VERSION_MISMATCH")
            if audit:
                result |= {"status": "AUDIT_RECOMPUTED", "audit_sha256": proof}
            elif current is not None:
                slot = "current"
                result = _regression(expected, replies, result, proof, current)
            else:
                result |= {"status": "VERSIONS_RECOMPUTED", "versions_sha256": proof}
        return result
    except (OSError, ValueError, RecursionError) as error:
        return {"status": "REJECTED", "input": slot, "reason": _reason(error), "writes_authorized": False}


def recompute_audit(reference, replies, audit):
    """Recompute from (local file, SHA-256) pairs in operator-specified order."""
    if audit is None:
        return {"status": "REJECTED", "input": "audit", "reason": "AUDIT_REQUIRED", "writes_authorized": False}
    return _evaluate_files(reference, replies, audit=True, saved=audit)


def main(argv=None):
    """Local host entry point. Do not expose file selection to an Agent."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reference", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="one independently checked UTF-8 JSON map of request IDs to supported actions")
    parser.add_argument("--reply", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="repeat two or three times, one complete JSON map of proposed actions each")
    parser.add_argument("--versions", action="count", default=0,
                        help="compare --reply files in baseline, candidate and optional retest order")
    parser.add_argument("--check-versions", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="recompute a saved version comparison from the same originals in the same order")
    parser.add_argument("--current", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="after --check-versions, grade only this new action map for the exit code")
    parser.add_argument("--audit", action="count", default=0,
                        help="test a hypothetical majority against the reference, with and without identical files")
    parser.add_argument("--check-audit", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="recompute a saved retry audit from the same originals in order")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"), action="append",
                        help="explain an audit on stderr, keeping JSON on stdout")
    args = parser.parse_args(argv)
    audit = bool(args.audit or args.check_audit)
    slot = "reference"
    try:
        if (args.audit + len(args.check_audit or []) > 1
                or (audit and (args.versions or args.check_versions or args.current))
                or (args.summary and (not audit or len(args.summary) != 1))):
            slot = "audit"
            raise ValueError("AUDIT_MODE")
        if (args.versions > 1 or len(args.check_versions or []) > 1 or len(args.current or []) > 1
                or (args.versions and args.check_versions) or (args.current and not args.check_versions)):
            slot = "versions"
            raise ValueError("VERSION_MODE")
        saved = args.check_audit or args.check_versions
        result = _evaluate_files(
            args.reference[0] if len(args.reference or []) == 1 else None, args.reply, audit=audit,
            versions=bool(args.versions or args.check_versions), saved=saved[0] if saved else None,
            current=args.current[0] if args.current else None,
        )
    except ValueError as error:
        result = {"status": "REJECTED", "input": slot, "reason": _reason(error), "writes_authorized": False}
    if args.summary:
        _audit_summary(result, args.summary[0])
    print(_json(result))
    return 3 if result["status"] == "REJECTED" else 2 if result["differences"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
