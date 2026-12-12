"""Record and verify an operator's selection of cases for manual review."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from .batch_handoff import verify as verify_handoff
from .batch_report import read_report, save_report
from .review_batch import MAX_REQUESTS, ROOT


SCHEMA = "runproof.batch-manual-review-receipt/v1"


def receipt_bytes(review, requests):
    wanted = {tuple(request) for request in requests}
    selected = [item for item in review["manual_review"] if (item["tool"], item["request_id"]) in wanted]
    if not 1 <= len(requests) <= MAX_REQUESTS or len(wanted) != len(requests) or len(selected) != len(wanted):
        raise ValueError("MANUAL_RECEIPT_REQUIRES_DISTINCT_PENDING_REQUESTS")
    handoff = review["handoff"]
    return canonical({"schema": SCHEMA, "index_sha256": handoff["index_sha256"],
                      "report_sha256": handoff["report_sha256"], "action": "MANUAL_REVIEW_NO_REPLAY",
                      "requests": selected}) + b"\n"


def verify_receipt(raw, review):
    return verify_against(raw, {review["handoff"]["index_sha256"]: review})


def verify_against(raw, indexed_reviews):
    """Match the original pending list before accepting any operator records."""
    try:
        value = strict(raw)
    except (ValueError, RecursionError) as error:
        raise ValueError("MANUAL_RECEIPT_INVALID") from error
    if not isinstance(value, dict) or not isinstance(value.get("requests"), list):
        raise ValueError("MANUAL_RECEIPT_INVALID")
    requests = []
    for item in value["requests"]:
        if (not isinstance(item, dict) or set(item) != {"tool", "request_id"}
                or not all(isinstance(text, str) for text in item.values())):
            raise ValueError("MANUAL_RECEIPT_INVALID")
        requests.append((item["tool"], item["request_id"]))
    index = value.get("index_sha256")
    review = indexed_reviews.get(index) if isinstance(index, str) else None
    if review is None or receipt_bytes(review, requests) != raw:
        raise ValueError("MANUAL_RECEIPT_MISMATCH")
    return index, requests


def save_receipt(directory, receipt, review, requests):
    raw = receipt_bytes(review, requests)
    if receipt.resolve().is_relative_to(directory.resolve()):
        raise ValueError("MANUAL_RECEIPT_OVERLAPS_HANDOFF")
    save_report(ROOT, receipt, raw)
    return raw


def receipt_summary(raw, status):
    return json.loads(raw) | {"sha256": sha256(raw).hexdigest(), "status": status}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ("create", "verify"):
        command = commands.add_parser(operation, allow_abbrev=False)
        command.add_argument("directory", type=Path)
        command.add_argument("--index-sha256", type=str.lower, required=True)
        command.add_argument("--receipt", type=Path, required=True)
        if operation == "create":
            command.add_argument("--request", nargs=2, action="append", required=True, metavar=("TOOL", "REQUEST_ID"))
        else:
            command.add_argument("--receipt-sha256", type=str.lower, required=True)
    args = parser.parse_args(argv)
    try:
        if args.operation == "verify":
            raw = read_report(args.receipt, args.receipt_sha256)
        review = verify_handoff(args.directory, args.index_sha256)
        if args.operation == "create":
            raw = save_receipt(args.directory, args.receipt, review, args.request)
        else:
            verify_receipt(raw, review)
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "MANUAL_RECEIPT_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    receipt = receipt_summary(raw, "SAVED" if args.operation == "create" else "VERIFIED")
    print(json.dumps({"status": "MANUAL_REVIEW_REQUIRED", "manual_review": review["manual_review"],
                      "receipt": receipt}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
