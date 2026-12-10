"""Compare two independently selected batches of original RunProof evidence."""

import argparse
import json

from integrations.jiuwenswarm.saved_files import SHA256
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION

from .review_batch import inspect_selections, read_selections, requires_manual_review


def _identity(tool, evidence):
    if tool == "inspect_config_save" and evidence.get("handoffVerification") == "VERIFIED_ANCHORED":
        intent = evidence.get("original", evidence).get("intentSha256")
        if isinstance(intent, str) and SHA256.fullmatch(intent):
            return (intent,)
    if tool == "inspect_saved_request" and evidence.get("investigation", {}).get("status") == "VERIFIED_ANCHORED":
        session, source = evidence.get("session_id"), evidence.get("source_sha256")
        if isinstance(session, str) and SESSION.fullmatch(session) and isinstance(source, str) and SHA256.fullmatch(source):
            return session, source
    return None


def _classify(tool, before, after):
    if before is None:
        return "ADDED_TO_SELECTION", requires_manual_review(after)
    if after is None:
        return "REMOVED_FROM_SELECTION", requires_manual_review(before)

    old_identity, new_identity = _identity(tool, before), _identity(tool, after)
    if old_identity is None or new_identity is None:
        return "ORIGINAL_IDENTITY_UNAVAILABLE", True
    if old_identity != new_identity:
        return "ORIGINAL_IDENTITY_MISMATCH", True

    if ({before["status"], after["status"]} == {"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}
            or any(item.get("reason") == "CONTRADICTORY_EVIDENCE" for item in (before, after))):
        return "CONTRADICTORY_EVIDENCE", True
    manual_before, manual_after = requires_manual_review(before), requires_manual_review(after)
    if manual_before != manual_after:
        return ("NEEDS_MORE_EVIDENCE" if manual_after else "CONFIRMED_AFTER_REVIEW"), manual_after
    return ("UNCHANGED" if before == after else "OBSERVATION_CHANGED"), manual_after


def compare(before, after):
    rows = []
    for tool, request in dict.fromkeys([*before, *after]):
        key = tool, request
        old, new = before.get(key), after.get(key)
        label, manual = _classify(tool, old["evidence"] if old else None, new["evidence"] if new else None)
        rows.append({"tool": tool, "request_id": request, "comparison": label, "before": old, "after": new,
                     "requires_manual_review": manual})
    manual = [{"tool": row["tool"], "request_id": row["request_id"], "reason": row["comparison"]}
              for row in rows if row["requires_manual_review"]]
    return {"status": "MANUAL_REVIEW_REQUIRED" if manual else "BATCH_COMPARISON_CHECKED",
            "checked": len(rows), "cases": rows, "manual_review": manual, "provider_requests": 0}


def _read_batch(entries, selected):
    return {(case["tool"], case["request_id"]): {"entry_sha256": item[1].lower(), "evidence": case["evidence"]}
            for item, case in zip(entries, inspect_selections(selected), strict=True)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--before-entry", nargs=2, required=True, action="append", metavar=("FILE", "SHA256"))
    parser.add_argument("--after-entry", nargs=2, required=True, action="append", metavar=("FILE", "SHA256"))
    args = parser.parse_args(argv)
    try:
        before, after = read_selections(args.before_entry), read_selections(args.after_entry)
        comparison = compare(_read_batch(args.before_entry, before), _read_batch(args.after_entry, after))
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SAVED_BATCH_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(comparison, ensure_ascii=False, sort_keys=True))
    return 2 if comparison["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
