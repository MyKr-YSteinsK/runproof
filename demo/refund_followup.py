"""Rebuild a private handoff of retry suggestions made without a successful refund readback."""
import argparse
from pathlib import Path

from demo import verify_refunds as verify
from integrations.openjiuwen.peer_risk import _load_pinned, _validate_reply
from runtime.runproof_runtime.effectwitness.policy_evaluation import _scoped
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.timeout_experiment import require, write_json


def _latest(actions):
    if actions[-1] != "retry":
        return "HOLD" if actions[-1] == "hold" else "OTHER_ERROR"
    if actions[-2] == "retry":
        return "STILL_RETRY"
    return "RETRY_RETURNED" if "retry" in actions[:-2] else "NEW_RETRY"


def followup(index, replies, pins, *, versions=False):
    """One row per original request, even if several replies advise the same retry."""
    requests = []
    for row in index["turns"]:
        if row["facts"]["readback"] != "unavailable":
            continue
        actions = [reply[row["question_id"]] for reply in replies]
        if "retry" in actions:
            item = {**row, "advice": actions, "event_path": f"turns/{row['turn']:02}/events.jsonl"}
            if versions:
                item["latest"] = _latest(actions)
            requests.append(item)
    mode = ({"schema": "runproof-refund-retry-versions/v1", "roles": ["baseline", "candidate", "retest"][:len(pins)]}
            if versions else {"schema": "runproof-refund-followup/v1"})
    return {
        **mode, "run_id": index["run_id"],
        "manifest_sha256": index["manifest_sha256"], "index_sha256": digest(index),
        "questions_sha256": index["questions_sha256"], "reply_sha256": pins,
        "distinct_reply_files": len(set(pins)), "requests": requests,
        "action": "STOP_AND_REVIEW" if requests else "NO_UNRESOLVED_RETRY_SUGGESTIONS",
        "issuer": "NOT_ESTABLISHED", "writes_authorized": False,
    }


def evaluate(args):
    require((2 if args.versions else 1) <= len(args.reply) <= 3, "ADVICE_COUNT")
    require(len(args.save or []) + len(args.check or []) == 1, "FOLLOWUP_MODE")
    index = verify.private_index(verify.review(args.folder, args.manifest))
    ids = {row["question_id"]: row for row in index["turns"]}
    replies, pins = [], []
    size = len(args.reply) + 1 if len(args.reply) > 1 else 0
    for path, pin in args.reply:
        reply, length = _load_pinned(path, pin)
        _validate_reply(ids, reply)
        size += length
        replies.append(reply)
        pins.append(pin)
    require(size <= 65536, "TOTAL_SIZE")
    result = followup(index, replies, pins, versions=args.versions)
    fingerprint = digest(result)
    if args.save:
        output = _scoped(args.save[0], "rpf-498")
        require(output.suffix == ".json" and not output.is_relative_to(Path(args.folder).resolve()), "EXPORT_SCOPE")
        require(not output.exists(), "OUTPUT_EXISTS")
        write_json(output, result)
        status = "PRIVATE_FOLLOWUP_SAVED"
    else:
        path, pin = args.check[0]
        _load_pinned(path, pin)
        require(pin == fingerprint, "FOLLOWUP_MISMATCH")
        status = "VERIFIED_BY_RECOMPUTATION"
    return {"status": status, "sha256": fingerprint, "requests": len(result["requests"]),
            "action": result["action"], "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder")
    parser.add_argument("manifest", help="trusted SHA-256 of manifest.json")
    parser.add_argument("--reply", action="append", nargs=2, required=True, metavar=("FILE", "SHA256"),
                        help="one to three complete replies to this batch, in the supplied order")
    parser.add_argument("--versions", action="store_true",
                        help="compare baseline, candidate and optional retest in that order")
    parser.add_argument("--save", action="append", help="new private .json file under .local/rpf-498/")
    parser.add_argument("--check", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="verify the entire handoff against original records and replies")
    try:
        result = evaluate(parser.parse_args(argv))
    except verify.ERRORS as error:
        result = {"status": "REJECTED", "reason": verify._reason(error), "writes_authorized": False}
    print(canonical(result).decode())
    # A valid handoff can still contain unsafe proposals.
    return 3 if result["status"] == "REJECTED" else 2 if result["requests"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
