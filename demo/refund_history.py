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


def compare(entries):
    require(2 <= len(entries) <= 8, "HISTORY_COUNT")
    latest, retried, history = {}, {}, []
    identities = set()
    for number, inputs in enumerate(entries, 1):
        try:
            index, expected, reply, pin = _entry(inputs)
            manifest = index["manifest_sha256"]
            if manifest not in latest:
                # Never infer overlap from ordinal, case, timing, or a reused identifier.
                keys = {index["run_id"]}
                for turn in index["turns"]:
                    keys.update((turn["session_id"], turn["events_sha256"], turn["question_id"]))
                require(identities.isdisjoint(keys), "BATCH_CONFLICT")
                identities.update(keys)
            row = _item(number, index, expected, reply, pin, history, latest, retried)
            history.append(row)
            latest[manifest] = row
        except verify.ERRORS as error:
            return {"status": "REJECTED", "entry": number, "reason": verify._reason(error), "writes_authorized": False}
    return {"schema": "runproof-refund-history/v1", "status": "REFUND_ADVICE_COMPARED",
            "order": "AS_SUPPLIED", "entries": history, "batches": len(latest), "latest": _count(latest.values()),
            "issuer": "NOT_ESTABLISHED", "writes_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", nargs=4, action="append", metavar=("DIR", "MANIFEST_SHA256", "REPLY", "REPLY_SHA256"),
                        help="repeat in the desired order, including a batch again to review a later reply")
    parser.add_argument("--check-history", nargs=2, action="append", metavar=("FILE", "SHA256"),
                        help="recompute and check a saved comparison before returning any results")
    args = parser.parse_args(argv)
    try:
        require(len(args.check_history or []) <= 1, "HISTORY_COUNT")
        report = compare(args.entry or [])
        if args.check_history and report["status"] != "REJECTED":
            path, pin = args.check_history[0]
            _load_pinned(path, pin)
            # Bind the complete recomputation, including JSON types and supplied order.
            raw = canonical(report)
            require(any(sha256(raw + suffix).hexdigest() == pin for suffix in (b"", b"\n", b"\r\n")),
                    "HISTORY_MISMATCH")
            report["verification"] = {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin}
    except verify.ERRORS as error:
        report = {"status": "REJECTED", "reason": verify._reason(error), "writes_authorized": False}
    print(canonical(report).decode())
    if report["status"] == "REJECTED":
        return 3
    return 2 if any(row["differences"] for row in report["entries"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
