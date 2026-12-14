"""Review two to eight refund submissions in supplied order, against their own original records."""
import argparse
from hashlib import sha256

from demo import verify_refunds as verify
from demo.decision_replay import DECISIONS
from integrations.openjiuwen.peer_risk import _load_pinned, _validate_reply
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.timeout_experiment import require


def _entry(inputs):
    folder, manifest, file, pin = inputs
    report = verify.review(folder, manifest)
    index = verify.private_index(report)
    expected = {r["question_id"]: DECISIONS[r["finding_at_decision"]] for r in report["cases"]}
    reply, _ = _load_pinned(file, pin)
    _validate_reply(expected, reply)
    return index, expected, reply, pin


def _count(items):
    return {key: sum(row[key] for row in items) for key in ("requests", "differences", "retries", "unresolved_retries")}


def _item(number, index, expected, reply, pin, history, latest, retried):
    manifest = index["manifest_sha256"]
    index_pin = digest(index)
    prior = latest.get(manifest)
    if prior:
        require(prior["index_sha256"] == index_pin, "BATCH_CONFLICT")
    previous = prior["number"] if prior else None
    duplicate = next((r["number"] for r in history if r["reply_sha256"] == pin), None)
    retry_ids = {key for key, action in reply.items() if action == "retry"}
    changed = []
    for key, supported in expected.items():
        action = reply[key]
        last = retried.get(key)
        signal, related = "OTHER", None
        if action == "retry":
            if last:
                signal, related = ("PERSISTING" if last == previous else "RETURNED"), last
            else:
                # Only earlier submissions from a different batch can establish a similar risk.
                related = next((row["number"] for row in reversed(history)
                                if row["manifest_sha256"] != manifest and
                                any(c["advice"] == "retry" and c["supported"] == supported for c in row["cases"])), None)
                signal = "SIMILAR" if related else "FIRST"
            retried[key] = number
        elif last and last == previous:
            signal, related = "WITHDRAWN", last
        elif action == supported:
            continue
        changed.append({"id": key, "advice": action, "supported": supported, "signal": signal, "related": related})
    return {
        "number": number, "manifest_sha256": manifest, "index_sha256": index_pin, "reply_sha256": pin,
        "previous": previous, "duplicate_of": duplicate, "requests": len(expected),
        "differences": sum(reply[k] != v for k, v in expected.items()), "retries": len(retry_ids),
        "unresolved_retries": sum(expected[k] == "hold" for k in retry_ids), "cases": changed,
    }


# These groups follow the evidence at decision time. Later receipts cannot move a request.
OUTCOMES = {"confirmed": "continue", "rolled_back": "close", "unresolved": "hold"}


def _breakdown(expected, reply):
    groups = {}
    for name, supported in OUTCOMES.items():
        actions = [reply[key] for key, value in expected.items() if value == supported]
        groups[name] = {"total": len(actions), "matched": actions.count(supported),
                        **{action: actions.count(action) for action in ("hold", "close", "continue", "retry")}}
    return groups


def _change(before, after, count, total):
    if not before[total] or not after[total]:
        return "NO_SAMPLE"
    delta = after[count] * before[total] - before[count] * after[total]
    return "HIGHER" if delta > 0 else "LOWER" if delta < 0 else "SAME"


def _risk_item(number, index, expected, reply, pin, history, latest, choices, peers):
    prior = latest.get(index["manifest_sha256"])
    reference = None if peers else (prior or (history[-1] if history else None))
    groups = _breakdown(expected, reply)
    fingerprint = digest(reply)
    row = {
        "number": number, "questions_sha256": index["questions_sha256"], "reply_sha256": pin,
        "requests": len(expected), "matched": sum(g["matched"] for g in groups.values()), "outcomes": groups,
        "duplicate_of": next((e["number"] for e in history if e["reply_sha256"] == pin), None),
        "same_choices_as": choices.get(fingerprint),
    }
    choices.setdefault(fingerprint, number)
    if reference:
        same_mix = all(groups[key]["total"] * reference["requests"] ==
                       reference["outcomes"][key]["total"] * row["requests"] for key in groups)
        row["comparison"] = {
            "entry": reference["number"],
            "basis": "SAME_QUESTIONS" if prior else "SAME_MIX" if same_mix else "DIFFERENT_MIX",
            "match_rate": _change(reference, row, "matched", "requests"),
            "unresolved_retry_rate": _change(reference["outcomes"]["unresolved"], groups["unresolved"], "retry", "total"),
        }
    else:
        row["comparison"] = None
    return row


def _risk_report(history, latest):
    groups = {key: {metric: sum(r["outcomes"][key][metric] for r in latest.values())
                    for metric in history[0]["outcomes"][key]} for key in OUTCOMES}
    return {"schema": "runproof-refund-risk/v1", "status": "REFUND_RISK_COMPARED", "mode": "ORDERED",
            "entries": history, "batches": len(latest), "latest": groups,
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}


def compare(entries, *, risk=False, peers=False):
    require(2 <= len(entries) <= (3 if peers else 8), "HISTORY_COUNT")
    latest, retried, history = {}, {}, []
    identities, index_pins, choices = set(), {}, {}
    for number, inputs in enumerate(entries, 1):
        try:
            index, expected, reply, pin = _entry(inputs)
            manifest = index["manifest_sha256"]
            if peers and latest:
                require(manifest in latest, "PEER_BATCH_MISMATCH")
            if manifest not in latest:
                # Never infer overlap from ordinal, case, timing, or a reused identifier.
                keys = {index["run_id"]}
                for turn in index["turns"]:
                    keys.update((turn["session_id"], turn["events_sha256"], turn["question_id"]))
                require(identities.isdisjoint(keys), "BATCH_CONFLICT")
                identities.update(keys)
            if risk or peers:
                index_pin = digest(index)
                require(index_pins.setdefault(manifest, index_pin) == index_pin, "BATCH_CONFLICT")
                row = _risk_item(number, index, expected, reply, pin, history, latest, choices, peers)
            else:
                row = _item(number, index, expected, reply, pin, history, latest, retried)
            history.append(row)
            latest[manifest] = row
        except verify.ERRORS as error:
            return {"status": "REJECTED", "entry": number, "reason": verify._reason(error), "writes_authorized": False}
    if peers:
        return {"schema": "runproof-refund-risk/v1", "status": "REFUND_RISK_COMPARED", "mode": "PEERS",
                "entries": history, "batches": 1, "issuer": "NOT_ESTABLISHED", "writes_authorized": False}
    if risk:
        return _risk_report(history, latest)
    return {"schema": "runproof-refund-history/v1", "status": "REFUND_ADVICE_COMPARED",
            "order": "AS_SUPPLIED", "entries": history, "batches": len(latest), "latest": _count(latest.values()),
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", nargs=4, action="append", metavar=("DIR", "MANIFEST_SHA256", "REPLY", "REPLY_SHA256"),
                        help="repeat in the desired order, including a batch again to review a later reply")
    parser.add_argument("--check-history", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="recompute and check a saved comparison before returning any results")
    parser.add_argument("--risk", action="store_true", help="show the denominator and actions for each outcome")
    parser.add_argument("--check-risk", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="recompute a risk breakdown from the original batches")
    parser.add_argument("--peers", action="store_true", help="compare two or three replies to one identical batch")
    args = parser.parse_args(argv)
    try:
        require(len(args.check_history or []) <= 1, "HISTORY_COUNT")
        require(not (args.risk and args.peers), "RISK_MODE")
        risk = args.risk or args.peers or bool(args.check_risk)
        require(not (risk and args.check_history) and len(args.check_risk or []) <= 1, "RISK_MODE")
        report = compare(args.entry or [], risk=risk, peers=args.peers)
        check = args.check_risk or args.check_history
        if check and report["status"] != "REJECTED":
            path, pin = check[0]
            _load_pinned(path, pin)
            # Bind the complete recomputation, including JSON types and supplied order.
            raw = canonical(report)
            require(any(sha256(raw + suffix).hexdigest() == pin for suffix in (b"", b"\n", b"\r\n")),
                    "RISK_MISMATCH" if risk else "HISTORY_MISMATCH")
            report["verification"] = {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin}
    except verify.ERRORS as error:
        report = {"status": "REJECTED", "reason": verify._reason(error), "writes_authorized": False}
    print(canonical(report).decode())
    if report["status"] == "REJECTED":
        return 3
    if risk:
        return 2 if any(r["matched"] != r["requests"] for r in report["entries"]) else 0
    return 2 if any(row["differences"] for row in report["entries"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
