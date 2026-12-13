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


def compare(expected, replies):
    """Check two or three complete advice maps, in caller order, without voting."""
    reference = _reference(expected)
    if not isinstance(replies, (tuple, list)) or len(replies) not in (2, 3):
        raise ValueError("ADVICE_COUNT")
    for reply in replies:
        if not isinstance(reply, dict) or reply.keys() != reference.keys():
            raise ValueError("REQUEST_MISMATCH")
        if any(value not in ("continue", "close", "hold", "retry") for value in reply.values()):
            raise ValueError("INVALID_ACTION")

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


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("DUPLICATE_KEY")
        result[key] = value
    return result


def check_json(expected, replies_json):
    """Handle untrusted JSON without returning its content or a partial assessment."""
    try:
        if not isinstance(replies_json, str) or len(replies_json) > 65536 or len(replies_json.encode()) > 65536:
            raise ValueError("INVALID_SIZE")
        return compare(expected, json.loads(replies_json, object_pairs_hook=_unique))
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        reason = "INVALID_JSON"
    except ValueError as error:
        reason = str(error)
        if not re.fullmatch("[A-Z_]+", reason):
            reason = "INVALID_JSON"
    return {"status": "REJECTED", "reason": reason, "writes_authorized": False}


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
