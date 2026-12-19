# SPDX-License-Identifier: Apache-2.0
"""Read a saved retry audit without giving an Agent the request IDs or file controls."""

from pathlib import Path
import re

from .peer_risk import recompute_audit


PAGE_SIZE = 8
PRIORITIES = ("MAJORITY_RETRY", "RETRY_PROPOSED", "UNSUPPORTED_MAJORITY", "NO_MATCH", "DIFFERENCE")
DESCRIPTION = (
    "Review a host-pinned retry audit. Start with selection='queue', then copy an inspect or next token. "
    "Positions start at 1. Check the original evidence with the operator before any action. No writes."
)


def _priority(case):
    if case["majority"]["action"] == "retry":
        return "MAJORITY_RETRY"
    if case["retry_replies"]:
        return "RETRY_PROPOSED"
    if case["majority"]["finding"] == "UNSUPPORTED":
        return "UNSUPPORTED_MAJORITY"
    if case["no_match"]:
        return "NO_MATCH"
    return "DIFFERENCE"


def _binding(pair):
    if (not isinstance(pair, (tuple, list)) or len(pair) != 2 or not isinstance(pair[0], (str, Path))
            or not isinstance(pair[1], str) or not re.fullmatch("[0-9a-f]{64}", pair[1])):
        raise ValueError("EXPECTED_FILE_AND_DIGEST")
    # Keep the original path components for peer_risk's local-file and symlink checks.
    return Path(pair[0]).absolute(), pair[1]


def bind_review(reference, replies, audit, *, example=False):
    """Freeze the operator's file choices, never their contents. Recheck on every valid query."""
    if type(example) is not bool or not isinstance(replies, (tuple, list)) or len(replies) not in (2, 3):
        raise ValueError("INVALID_REVIEW_BINDING")
    reference, replies, audit = _binding(reference), tuple(map(_binding, replies)), _binding(audit)
    mode = "example" if example else "host"
    prefix = f"{mode}:{audit[1]}:"
    rejection = {"status": "REJECTED", "reason": "INVALID_SELECTION", "mode": mode, "writes_authorized": False}

    def review(selection):
        if selection == "queue":
            kind, number = "page", 1
        elif isinstance(selection, str) and len(selection) <= 82 and selection.startswith(prefix):
            match = re.fullmatch(r"(page|case):([1-9][0-9]{0,2})", selection[len(prefix):])
            if not match:
                return dict(rejection)
            kind, number = match[1], int(match[2])
        else:
            return dict(rejection)

        checked = recompute_audit(reference, replies, audit)
        if checked["status"] != "AUDIT_RECOMPUTED":
            return checked | {"mode": mode}
        cases = checked["cases"]
        rows = [(pos, _priority(row)) for pos, row in enumerate(cases, 1) if row["unsupported_replies"]]
        result = {
            "mode": mode, "audit_sha256": audit[1], "total": len(cases), "differences": len(rows),
            "counts": checked["counts"], "issuer": "NOT_ESTABLISHED", "writes_authorized": False,
            "next_step": "CHECK_ORIGINAL_EVIDENCE" if rows else "NO_DIFFERENCES_IN_SUPPLIED_ADVICE",
        }
        if kind == "case":
            if number > len(cases) or not cases[number - 1]["unsupported_replies"]:
                return dict(rejection)
            row = cases[number - 1]
            return result | {
                "status": "REVIEW_DETAIL", "position": number, "priority": _priority(row),
                "retry_replies": row["retry_replies"], "unsupported_replies": row["unsupported_replies"],
                "majority": row["majority"], "distinct_majority": row["distinct_majority"],
                "distinct_positions": checked["distinct_positions"], "no_match": row["no_match"],
                "copy_sensitive": row["copy_sensitive"],
            }

        start = (number - 1) * PAGE_SIZE
        if start and start >= len(rows):
            return dict(rejection)
        rows.sort(key=lambda item: PRIORITIES.index(item[1]))
        return result | {
            "status": "REVIEW_QUEUE", "page": number,
            "items": [{"position": pos, "priority": priority, "inspect": f"{prefix}case:{pos}"}
                      for pos, priority in rows[start:start + PAGE_SIZE]],
            "next": f"{prefix}page:{number + 1}" if start + PAGE_SIZE < len(rows) else None,
        }

    return review


def make_review_tool(reference, replies, audit, *, example=False):
    """Bind paths before registering this read-only tool with openJiuwen."""
    from openjiuwen.core.foundation.tool import tool

    review = bind_review(reference, replies, audit, example=example)

    @tool(name="review_retry_advice", description=DESCRIPTION)
    def review_retry_advice(selection: str) -> dict:
        """Use queue for the first page, or an exact token returned by that queue."""
        return review(selection)

    return review_retry_advice
