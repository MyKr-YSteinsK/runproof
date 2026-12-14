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


def _versions(reference, replies, pins):
    """Compare pinned originals in the declared order. Never derive roles from file names."""
    cases = [{"id": key, "suggestions": [
        {"advice": reply[key], "finding": "MATCH" if reply[key] == reference[key] else "UNSUPPORTED"}
        for reply in replies]} for key in sorted(reference)]
    versions = []
    for i, (reply, pin) in enumerate(zip(replies, pins, strict=True)):
        matched = sum(reply[key] == expected for key, expected in reference.items())
        versions.append({"role": ROLES[i], "advice_sha256": pin, "matched": matched,
                         "differences": len(reference) - matched})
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


def _load_pinned(path, pin):
    from hashlib import sha256
    from pathlib import Path
    import stat

    if not re.fullmatch("[0-9a-f]{64}", pin):
        raise ValueError("DIGEST_FORMAT")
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
    if sha256(raw).hexdigest() != pin:
        raise ValueError("DIGEST_MISMATCH")
    # Decode separately so two malformed files cannot combine into a valid array.
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique), len(raw)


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
    args = parser.parse_args(argv)
    slot = "reference"
    try:
        if args.versions > 1:
            slot = "versions"
            raise ValueError("VERSION_MODE")
        if len(args.reference or []) != 1:
            raise ValueError("REFERENCE_COUNT")
        if len(args.reply or []) not in (2, 3):
            slot = "replies"
            raise ValueError("ADVICE_COUNT")
        expected, _ = _load_pinned(*args.reference[0])
        _reference(expected)
        replies = []
        size = len(args.reply) + 1  # Brackets and separators in the equivalent JSON array.
        for number, (file, pin) in enumerate(args.reply, 1):
            slot = f"reply_{number}"
            reply, length = _load_pinned(file, pin)
            size += length
            if size > 65536:
                raise ValueError("INVALID_SIZE")
            _validate_reply(expected, reply)
            replies.append(reply)
        pins = [pin for _, pin in args.reply]
        if args.versions:
            result = _versions(expected, replies, pins)
        else:
            result = compare(expected, replies) | {"reply_sha256": pins}
        result |= {
            "reference_sha256": args.reference[0][1],
            "identical_replies": [i for i, pin in enumerate(pins, 1) if pins.count(pin) > 1],
            "issuer": "NOT_ESTABLISHED",
        }
        code = 2 if result["differences"] else 0
    except (OSError, ValueError, RecursionError) as error:
        result = {"status": "REJECTED", "input": slot, "reason": _reason(error), "writes_authorized": False}
        code = 3
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
