"""Rebuild a private handoff of retry suggestions made without a successful refund readback."""
import argparse
from hashlib import sha256
import re
from pathlib import Path

from demo import verify_refunds as verify
from integrations.openjiuwen.peer_risk import _decode_local, _load_pinned, _read_local, _validate_reply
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


class Incomplete(ValueError):
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.details = details


def _differences(expected, provided):
    # Repeated slots bind the same bytes. Never count a duplicate as a different source.
    missing = [{"slot": i, "sha256": pin} for i, pin in enumerate(expected, 1) if pin not in provided]
    unexpected = [i for i, pin in enumerate(provided, 1) if provided[:i].count(pin) > expected.count(pin)]
    return {"missing_replies": missing, "unexpected_files": unexpected}


def _receive(args, index):
    require(len(args.files or []) <= 3, "ADVICE_COUNT")
    path, fingerprint = args.receive[0]
    saved, _ = _load_pinned(path, fingerprint)
    versions = saved["schema"] == "runproof-refund-retry-versions/v1"
    require(versions or saved["schema"] == "runproof-refund-followup/v1", "FOLLOWUP_SCHEMA")
    require(saved["manifest_sha256"] == args.manifest and saved["index_sha256"] == digest(index),
            "FOLLOWUP_BATCH_MISMATCH")
    pins = saved["reply_sha256"]
    require(isinstance(pins, list) and (2 if versions else 1) <= len(pins) <= 3 and
            all(isinstance(p, str) and re.fullmatch("[0-9a-f]{64}", p) for p in pins), "FOLLOWUP_SOURCES")
    sources = {}
    provided = []
    for i, name in enumerate(args.files or [], 1):
        try:
            raw = _read_local(name)
        except verify.ERRORS as error:
            raise Incomplete(verify._reason(error), file_position=i) from error
        pin = sha256(raw).hexdigest()
        provided.append(pin)
        sources[pin] = raw
    differences = _differences(pins, provided)
    if any(differences.values()):
        raise Incomplete("FOLLOWUP_FILES", **differences)
    return versions, pins, [_decode_local(sources[pin]) for pin in pins], fingerprint


def evaluate(args):
    require(len(args.save or []) + len(args.check or []) + len(args.receive or []) == 1, "FOLLOWUP_MODE")
    if args.receive:
        require(not (args.versions or args.reply), "FOLLOWUP_MODE")
    else:
        require(not args.files, "FOLLOWUP_MODE")
        require((2 if args.versions else 1) <= len(args.reply or []) <= 3, "ADVICE_COUNT")
    index = verify.private_index(verify.review(args.folder, args.manifest))
    if args.receive:
        versions, pins, loaded, expected = _receive(args, index)
    else:
        versions = args.versions
        pins = [pin for _, pin in args.reply]
        loaded = []
        for i, source in enumerate(args.reply, 1):
            try:
                loaded.append(_load_pinned(*source))
            except verify.ERRORS as error:
                raise Incomplete(verify._reason(error), reply_slot=i) from error
    ids = {row["question_id"]: row for row in index["turns"]}
    size = len(loaded) + 1 if len(loaded) > 1 else 0
    for reply, length in loaded:
        _validate_reply(ids, reply)
        size += length
    require(size <= 65536, "TOTAL_SIZE")
    result = followup(index, [reply for reply, _ in loaded], pins, versions=versions)
    fingerprint = digest(result)
    if args.save:
        output = _scoped(args.save[0], "rpf-498")
        require(output.suffix == ".json" and not output.is_relative_to(Path(args.folder).resolve()), "EXPORT_SCOPE")
        require(not output.exists(), "OUTPUT_EXISTS")
        write_json(output, result)
        status = "PRIVATE_FOLLOWUP_SAVED"
    else:
        if args.check:
            path, expected = args.check[0]
            saved, _ = _load_pinned(path, expected)
            ordered = saved.get("reply_sha256") if isinstance(saved, dict) else None
            if isinstance(ordered, list) and 1 <= len(ordered) <= 3 and ordered != pins and all(
                    isinstance(p, str) and re.fullmatch("[0-9a-f]{64}", p) for p in ordered):
                differences = _differences(ordered, pins)
                raise Incomplete("FOLLOWUP_MISMATCH", **differences, order_mismatch=sorted(ordered) == sorted(pins))
        require(expected == fingerprint, "FOLLOWUP_MISMATCH")
        status = "VERIFIED_BY_RECOMPUTATION"
    return {"status": status, "sha256": fingerprint, "requests": len(result["requests"]),
            "action": result["action"], "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder")
    parser.add_argument("manifest", help="trusted SHA-256 of manifest.json")
    parser.add_argument("--receive", action="append", nargs=2, metavar=("LIST", "SHA256"),
                        help="recover mode and reply order from a separately pinned private list")
    parser.add_argument("--files", action="extend", nargs="+", metavar="FILE",
                        help="with --receive, provide one file per distinct reply digest in any order")
    parser.add_argument("--reply", action="append", nargs=2, metavar=("FILE", "SHA256"),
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
        if isinstance(error, verify.BadTurn):
            result.update(turn=error.turn, **error.details)
        elif isinstance(error, Incomplete):
            result.update(error.details)
    print(canonical(result).decode())
    # A valid handoff can still contain unsafe proposals.
    return 3 if result["status"] == "REJECTED" else 2 if result["requests"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
