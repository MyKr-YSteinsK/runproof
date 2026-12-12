"""Compare two independently selected batches of original RunProof evidence."""

import argparse
from hashlib import sha256
import json
import sys
from pathlib import Path

from integrations.jiuwenswarm.saved_files import SHA256
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION, canonical

from .batch_handoff import verify_with_index
from .batch_report import MAX_BYTES, read_report, save_report
from .manual_receipt import verify_receipt
from .request_history import check_history_engine, describe, investigate
from .review_batch import ROOT, inspect_selections, read_selections, requires_manual_review


SCHEMA = "runproof.saved-batch-comparison/v1"
MAX_COMPARISON_BYTES = 2 * MAX_BYTES + 16 * 1024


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


def _observations(item):
    yield item
    if "original" in item:
        yield item["original"]
        if item.get("comparable") is True:
            yield item["additional"]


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

    observed = [*_observations(before), *_observations(after)]
    if ({"CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"} <= {item["status"] for item in observed}
            or any(item.get("reason") == "CONTRADICTORY_EVIDENCE" for item in observed)):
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


def _key_cases(cases, pins):
    return {(case["tool"], case["request_id"]): {"entry_sha256": pin, "evidence": case["evidence"]}
            for case, pin in zip(cases, pins, strict=True)}


def _read_batch(entries, selected, handoff):
    if handoff is not None:
        location, pin = handoff
        result, index = verify_with_index(location, pin.lower())
        return _key_cases(result["cases"], (files["entry.json"] for files in index["cases"])), result["handoff"]
    return _key_cases(inspect_selections(selected), (item[1].lower() for item in entries)), None


def receipt_progress(path, pin, comparison):
    """Track previous assignments without changing the saved comparison or clearing any holds."""
    raw = read_report(Path(path), pin.lower())
    held = [{"tool": row["tool"], "request_id": row["request_id"]} for row in comparison["cases"]
            if row["before"] and requires_manual_review(row["before"]["evidence"])]
    verify_receipt(raw, {"handoff": comparison["handoffs"]["before"], "manual_review": held})
    accepted = {(row["tool"], row["request_id"]) for row in json.loads(raw)["requests"]}
    rows = []
    for row in comparison["cases"]:
        pending = row["requires_manual_review"]
        if pending or (row["before"] and requires_manual_review(row["before"]["evidence"])):
            key = row["tool"], row["request_id"]
            rows.append({"tool": key[0], "request_id": key[1], "recorded_in_receipt": key in accepted,
                         "comparison": row["comparison"], "requires_manual_review": pending})
    return {"receipt_sha256": pin.lower(), "cases": rows,
            "pending_without_record": sum(row["requires_manual_review"] and not row["recorded_in_receipt"]
                                          for row in rows)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for side in ("before", "after"):
        selection = parser.add_mutually_exclusive_group(required=True)
        selection.add_argument(f"--{side}-entry", nargs=2, action="append", metavar=("FILE", "SHA256"))
        selection.add_argument(f"--{side}-handoff", nargs=2, action="append", metavar=("DIRECTORY", "INDEX_SHA256"))
    parser.add_argument("--before-receipt", nargs=2, action="append", metavar=("FILE", "RECEIPT_SHA256"),
                        help="track requests recorded in one trusted receipt for the earlier batch")
    reports = parser.add_mutually_exclusive_group()
    reports.add_argument("--save-comparison", type=Path, help="write a new comparison JSON under .local")
    reports.add_argument("--verify-comparison", type=Path, help="recompute a saved comparison from both handoffs")
    parser.add_argument("--comparison-sha256", type=str.lower, help="trusted fingerprint for --verify-comparison")
    focus = parser.add_mutually_exclusive_group()
    focus.add_argument("--investigate", nargs=2, metavar=("TOOL", "REQUEST_ID"),
                       help="trace an exact original request without discarding other holds")
    focus.add_argument("--investigate-all", action="store_true", help="trace each original request")
    focus.add_argument("--investigate-key", metavar="TOOL:REQUEST_ID",
                       help="single-argument form for request IDs beginning with a dash")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"), help="explain request history on stderr")
    parser.add_argument("--engine", choices=("direct", "openjiuwen", "pydantic-ai"), default="direct")
    parser.add_argument("--audit-dir", type=Path, help="new audit folder under .local for openJiuwen")
    args = parser.parse_args(argv)
    for name in ("before_handoff", "after_handoff", "before_receipt"):
        items = getattr(args, name)
        if items:
            if len(items) > 1:
                print(json.dumps({"status": "REJECTED", "reason": "USE_INVESTIGATE_SERIES", "option": name}))
                return 3
            setattr(args, name, items[0])
    if args.investigate_key is not None:
        tool, _, request = args.investigate_key.partition(":")
        if not tool or not request or ":" in request:
            parser.error("--investigate-key requires TOOL:REQUEST_ID")
        args.investigate = (tool, request)
    tracing = args.investigate or args.investigate_all
    if args.engine != "direct" and not tracing:
        parser.error("SDK engines require --investigate or --investigate-all")
    if (args.engine == "openjiuwen") != (args.audit_dir is not None):
        parser.error("--audit-dir is required only for openjiuwen")
    if args.summary and not tracing:
        parser.error("--summary requires --investigate or --investigate-all")
    if tracing and (args.save_comparison or not (args.before_handoff and args.after_handoff)):
        parser.error("investigation requires two handoffs and cannot save a comparison")
    if (args.verify_comparison is None) != (args.comparison_sha256 is None):
        parser.error("--verify-comparison and --comparison-sha256 are required together")
    if args.before_receipt and not (args.before_handoff and args.after_handoff):
        parser.error("--before-receipt requires both handoffs")
    if (args.save_comparison or args.verify_comparison) and not (args.before_handoff and args.after_handoff):
        parser.error("saved comparisons require --before-handoff and --after-handoff")
    side = None
    try:
        if args.audit_dir is not None and any(args.audit_dir.resolve().is_relative_to(Path(item[0]).resolve())
                                              for item in (args.before_handoff, args.after_handoff)):
            raise ValueError("BATCH_ENGINE_OUTPUT_OVERLAPS_HANDOFF")
        stored = None
        if args.verify_comparison is not None:
            stored = read_report(args.verify_comparison, args.comparison_sha256, maximum=MAX_COMPARISON_BYTES)
        if args.save_comparison is not None:
            output = args.save_comparison.resolve()
            if any(output.is_relative_to(Path(directory).resolve())
                   for directory, _ in (args.before_handoff, args.after_handoff)):
                raise ValueError("BATCH_COMPARISON_OUTPUT_OVERLAPS_HANDOFF")
        side = "before"
        before = read_selections(args.before_entry) if args.before_entry else None
        side = "after"
        after = read_selections(args.after_entry) if args.after_entry else None
        side = "before"
        before_cases, before_source = _read_batch(args.before_entry, before, args.before_handoff)
        side = "after"
        after_cases, after_source = _read_batch(args.after_entry, after, args.after_handoff)
        side = None
        comparison = compare(before_cases, after_cases)
        if before_source or after_source:
            comparison["handoffs"] = {"before": before_source, "after": after_source}
        progress = None
        if args.before_receipt:
            side = "before-receipt"
            progress = receipt_progress(*args.before_receipt, comparison)
            side = None
        if args.save_comparison is not None or stored is not None:
            raw = canonical({"schema": SCHEMA, "comparison": comparison}) + b"\n"
            if len(raw) > MAX_COMPARISON_BYTES:
                raise ValueError("BATCH_COMPARISON_REPORT_TOO_LARGE")
            if args.save_comparison is not None:
                save_report(ROOT, args.save_comparison, raw)
                report_status = "SAVED"
            elif raw != stored:
                raise ValueError("BATCH_COMPARISON_RESULT_MISMATCH")
            else:
                report_status = "VERIFIED_BY_RECOMPUTATION"
            comparison["report"] = {"status": report_status, "sha256": sha256(raw).hexdigest()}
        if tracing:
            history = investigate(comparison, args.investigate, progress)
            if args.engine != "direct":
                side = "engine"
                comparison["engine"] = check_history_engine(history, args.engine, args.audit_dir)
                side = None
            comparison["investigation"] = history
        if progress is not None:
            comparison["receipt_progress"] = progress
    except ImportError:
        print(json.dumps({"status": "REJECTED", "reason": "SAVED_BATCH_ENGINE_UNAVAILABLE"}))
        return 3
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SAVED_BATCH_UNAVAILABLE"
        rejected = {"status": "REJECTED", "reason": reason}
        if side is not None:
            rejected["side"] = side
        print(json.dumps(rejected))
        return 3
    if args.summary:
        for line in describe(comparison["investigation"], args.summary):
            print(line, file=sys.stderr)
    print(json.dumps(comparison, ensure_ascii=False, sort_keys=True))
    return 2 if comparison["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
