"""Retest disputed refunds or unanimous mistakes, then recheck the original batch."""
import argparse
from hashlib import sha256
from pathlib import Path

from demo import verify_refunds as verify
from demo.decision_replay import DECISIONS
from integrations.openjiuwen.decision_handout import refund_task
from integrations.openjiuwen.peer_risk import _load_pinned, _validate_reply
from integrations.openjiuwen.refund_pair import task_for, verify_pair
from runtime.runproof_runtime.effectwitness.policy_evaluation import _scoped
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.timeout_experiment import require, write_json


def _reply(pair, expected):
    data, size = _load_pinned(*pair)
    _validate_reply(expected, data)
    return data, size


def select(public, replies, pins, *, shared_reference=None):
    """Only shared mistakes require the decision-time reference. Never use later receipts."""
    shared = shared_reference is not None
    namespace = "runproof-refund-shared/v1" if shared else "runproof-refund-focus/v1"
    parent = digest(public)
    original = {row["id"] for row in public["questions"]}
    mapping = {}
    questions = []
    for row in public["questions"]:
        key = row["id"]
        choices = {reply[key] for reply in replies}
        if shared:
            if len(choices) != 1 or shared_reference[key] in choices:
                continue
        elif len(choices) == 1:
            continue
        alias = digest([namespace, parent, pins, key])[:24]
        require(alias not in mapping and alias not in original, "QUESTION_CONFLICT")
        mapping[alias] = key
        questions.append({"id": alias, "facts": row["facts"]})
    return refund_task(sorted(questions, key=lambda q: q["id"])), mapping


def _score(expected, replies, current, pin, selected):
    ids = sorted(current)
    wrong = {key for key in ids if current[key] != expected[key]}
    changes = []
    for old in replies:
        errors = {key for key in ids if old[key] != expected[key]}
        changes.append({
            "corrections": sorted(errors - wrong), "regressions": sorted(wrong - errors),
            "outside_regressions": sorted(wrong - errors - selected),
            "new_retries": [key for key in ids if current[key] == "retry" and old[key] != "retry"],
        })
    return {"reply_sha256": pin, "requests": len(ids), "matched": len(ids) - len(wrong),
            "errors": sorted(wrong), "by_source": changes}


def evaluate(args):
    require(2 <= len(args.reply) <= 3, "ADVICE_COUNT")
    export = args.export or args.export_pair
    require(not (args.export and args.export_pair) and len(export or []) + len(args.focus or []) + len(args.pair or []) == 1
            and len(args.full or []) <= 1 and (not args.full or args.focus)
            and len(args.check_record or []) <= 1 and not (export and args.check_record), "RETEST_MODE")
    rows = verify.review(args.folder, args.manifest)["cases"]
    expected = {row["question_id"]: DECISIONS[row["finding_at_decision"]] for row in rows}
    public = verify.public_task(rows)
    replies, sizes = zip(*(_reply(pair, expected) for pair in args.reply))
    require(sum(sizes) + len(sizes) + 1 <= 65536, "TOTAL_SIZE")
    pins = [pin for _, pin in args.reply]
    task, mapping = select(public, replies, pins, shared_reference=expected if args.shared else None)
    require(mapping, "NO_SHARED_MISTAKES" if args.shared else "NO_DISAGREEMENTS")
    task_pin = digest(task)
    if export:
        scope = "rpf-490" if args.export_pair else "rpf-487"
        target = _scoped(export[0], "rpf-493" if args.shared else scope)
        require(target.suffix == ".json" and not target.is_relative_to(Path(args.folder).resolve()), "EXPORT_SCOPE")
        require(not target.exists(), "OUTPUT_EXISTS")
        if args.export_pair:
            paired = task_for(task, public)
            write_json(target, paired)
            return {"status": "PAIR_TASK_SAVED", "focus": len(mapping), "full": len(expected),
                    "sha256": digest(paired), "writes_authorized": False}, 0
        write_json(target, task)
        return {"status": "FOCUS_SAVED", "questions": len(mapping), "sha256": task_pin,
                "writes_authorized": False}, 0

    pair = None
    if args.pair:
        pair_file, pair_pin = args.pair[0]
        record, _ = _load_pinned(pair_file, pair_pin)
        pair = verify_pair(task_for(task, public), record, pair_pin)
        choices, pin = pair["focus"]["choices"], pair["focus"]["reply_sha256"]
    else:
        supplied, path, pin = args.focus[0]
        require(supplied == task_pin, "FOCUS_MISMATCH")
        choices, _ = _reply((path, pin), mapping)
    subset = {mapping[key]: action for key, action in choices.items()}
    selected = set(subset)
    focus = _score(expected, replies, subset, pin, selected)
    report = {"schema": "runproof-refund-retest/v1", "status": "FOCUS_ONLY", "questions_sha256": digest(public),
              "source_replies": pins, "focus_sha256": task_pin, "selected": sorted(selected), "requests": len(rows),
              "focus": focus, "full": None, "issuer": "NOT_ESTABLISHED", "writes_authorized": False}
    if args.shared:
        report["shared_mistakes"] = {
            "distinct_files": len(set(pins)),
            "unresolved_retries": sorted(k for k in selected if expected[k] == "hold" and replies[0][k] == "retry"),
        }
    if pair:
        report["pair"] = {"run": pair["run"], "file_sha256": pair_pin,
                          "resumed_from": (pair["full"] or {}).get("resumed_from"),
                          "status": "CONSISTENT_WITH_POLICY"}
        if pair["full"] is None:
            return report, 2
        full, full_pin = pair["full"]["choices"], pair["full"]["reply_sha256"]
    elif args.full:
        full, _ = _reply(args.full[0], expected)
        full_pin = args.full[0][1]
    else:
        return report, 2
    report["status"] = "FULL_CHECKED"
    report["full"] = {
        **_score(expected, replies, full, full_pin, selected),
        "outside_errors": sorted(key for key in expected if key not in selected and full[key] != expected[key]),
        "changed_since_focus": sorted(key for key in subset if full[key] != subset[key]),
        "duplicate_of": pins.index(full_pin) + 1 if full_pin in pins else None,
        "same_choices_as": replies.index(full) + 1 if full in replies else None,
    }
    return report, 2 if focus["errors"] or report["full"]["errors"] else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder")
    parser.add_argument("manifest", help="independently received SHA-256 of the original manifest")
    parser.add_argument("--reply", action="append", nargs=2, metavar=("FILE", "SHA256"), required=True,
                        help="two or three complete source replies, in original order")
    parser.add_argument("--shared", action="store_true",
                        help="select unanimous mistakes instead of disagreements, export under .local/rpf-493/")
    parser.add_argument("--export", action="append", help="save public questions (default folder .local/rpf-487/)")
    parser.add_argument("--export-pair", action="append", help="save both handouts (default folder .local/rpf-490/)")
    parser.add_argument("--focus", action="append", nargs=3, metavar=("TASK_SHA256", "FILE", "SHA256"),
                        help="check the focused reply, exit 2 until a full reply is checked")
    parser.add_argument("--pair", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="check a complete pair or its focused checkpoint against the original evidence")
    parser.add_argument("--full", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="separate reply to the original full handout")
    parser.add_argument("--check-record", action="append", nargs=2, metavar=("FILE", "SHA256"),
                        help="recompute and verify the complete saved retest record in the same scope")
    args = parser.parse_args(argv)
    try:
        result, code = evaluate(args)
        if args.check_record:
            path, pin = args.check_record[0]
            _load_pinned(path, pin)
            raw = canonical(result)
            require(any(sha256(raw + suffix).hexdigest() == pin for suffix in (b"", b"\n", b"\r\n")),
                    "RETEST_MISMATCH")
            result["verification"] = {"status": "VERIFIED_BY_RECOMPUTATION", "sha256": pin}
    except verify.ERRORS as error:
        result, code = {"status": "REJECTED", "reason": verify._reason(error), "writes_authorized": False}, 3
    print(canonical(result).decode())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
