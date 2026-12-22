"""Compare a first attempt and optional correction with a separately pinned exam offline."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict

from . import review_sessions, session_exam, session_feedback, session_practice, session_suite
from .batch_report import save_report
from .session_folder import new_directory, save_file
from .session_resend import separate


class _History:
    """Collect identities during the same verified read used for grading."""

    def __init__(self):
        self.pins = {}
        self.identities = {}

    def observe(self, name, result, details):
        scope = result["coverage"]
        self.pins[name] = (result["before_sha256"], result["after_sha256"], scope["scope_sha256"])
        keys = set()

        def include(record):
            for field in ("session_id", "record_sha256", "owner_id"):
                if field in record:
                    keys.add((field, record[field]))

        # Include absent assignments, out-of-scope observations and superseded records.
        for row in scope["records"]:
            include(row)
        for pair in details.values():
            for item in pair:
                if item:
                    include(item[0])
        self.identities[name] = keys

    def classify(self, name, earlier):
        keys = self.identities[name]
        shared = sorted(k for k, other in earlier.identities.items() if keys & other)
        peers = sorted(k for k, other in self.identities.items() if k != name and keys & other)
        repeated = [k for k in shared if earlier.pins[k] == self.pins[name]]
        kind = ("SAME_INPUTS" if repeated else "SHARED_HISTORY" if shared else
                "SHARED_IN_BATCH" if peers else "DISJOINT")
        return {"case": name, "kind": kind, "same_inputs": repeated, "earlier": shared, "peers": peers}


def compare(base, first, later, answer, *, feedback=None, revision=None):
    if (feedback is None) != (revision is None):
        raise ValueError("FEEDBACK_AND_REVISION_REQUIRED_TOGETHER")
    prior, current = _History(), _History()
    correction = None
    if revision is not None:
        result = session_feedback.regrade(*base, first, feedback, revision, observe=prior.observe)
        original = result.pop("grading")
        correction = result
    else:
        original = session_exam.grade(*base, [("first", *first)], observe=prior.observe)
    test = session_exam.grade(*later, [("later", *answer)], observe=current.observe)
    rows = []
    for case in test["cases"]:
        row = current.classify(case["id"], prior)
        rows.append(dict(row, question=case["question"], status=case["results"][0]["status"]))
    separate_cases = [r for r in rows if r["kind"] == "DISJOINT"]
    matched = sum(r["status"] == "MATCH" for r in separate_cases)
    status = ("NO_SEPARATE_CASES" if not separate_cases else
              "MATCH" if matched == len(separate_cases) else "DIFFERENCES")
    return {"schema": "runproof.session-transfer/v1", "status": status,
            "separate_cases": len(separate_cases), "separate_matches": matched if separate_cases else None,
            "excluded": len(rows) - len(separate_cases), "cases": rows,
            "original": original, "correction": correction, "later": test}


def summary(report, zh):
    labels = (("首卷", "订正", "后卷全部") if zh else ("First", "Revision", "All later cases"))
    versions = report["original"]["versions"]
    lines = []
    for title, item in zip(labels, [versions[0], versions[1] if len(versions) > 1 else None,
                                   report["later"]["versions"][0]], strict=True):
        if item is not None:
            counts = item["counts"]
            lines.append(f"{title} · {counts['MATCH']}/{sum(counts.values())}")
    kinds = {"SAME_INPUTS": "原材料相同", "SHARED_HISTORY": "复用过往记录",
             "SHARED_IN_BATCH": "后卷内部重合", "DISJOINT": "未发现重合"}
    for row in report["cases"]:
        items = [row["case"], kinds[row["kind"]] if zh else row["kind"], row["status"]]
        for key, label in (("earlier", "前卷"), ("peers", "同卷")):
            if row[key]:
                items.append((label if zh else key) + " " + ", ".join(row[key]))
        lines.append(" · ".join(items))
    if report["separate_cases"]:
        lines.append(("无重合案例匹配 " if zh else "Disjoint matches ")
                     + f"{report['separate_matches']}/{report['separate_cases']}")
    else:
        lines.append("没有可单列的无重合案例。" if zh else "No disjoint cases to score.")
    lines.append("只检查所选记录，不证明工具从未见过题目，不授权重试。" if zh else
                 "Selected records only. Prior exposure is unknown. No retry authorized.")
    return "\n".join(lines)


def _mkdir(path, cleanup):
    path.mkdir(mode=0o700)
    cleanup.callback(path.rmdir)
    return path


def _practice_case(folder, label, mode, originals, scope, cleanup):
    files = {}
    for kind in ("report", "witness"):
        name = f"{label}-{kind}.json"
        files[name] = save_file(folder / name, originals[name], cleanup)
    session = strict(originals[f"{label}-report.json"])["session"]
    records = [r for r in scope["records"] if r["session_id"] == session["session_id"]]
    if len(records) != 1:
        raise ValueError("PRACTICE_SCOPE_MISMATCH")
    # Scope is for this one synthetic owner only. Never use a variant of a real investigation.
    before, review = set(files), {f"{label}-witness.json" if mode == "drop_read" else f"{label}-report.json"}
    if mode == "fill":
        before, review = review, before
    pins = []
    for role, data in (("before", session_practice._list(files, before)),
                       ("review", session_practice._list(files, review)),
                       ("scope", canonical(dict(scope, records=records)) + b"\n")):
        _, digest = save_file(folder / (role + ".json"), data, cleanup)
        pins.append(role + "=" + digest)
    return " ".join(pins)


def practice(output):
    target = new_directory(review_sessions.ROOT, output)
    groups = {"base": [("one", "a", "fill")], "renamed": [("two", "a", "fill")],
              "changed": [("three", "a", "drop_witness")],
              "later": [("four", "b", "drop_witness"), ("five", "c", "drop_read"), ("six", "d", "fill")]}
    receipts = {}
    with ExitStack() as cleanup:
        _mkdir(target, cleanup)
        ledger_root, originals, raw = session_practice.capture()
        scope = strict(raw)
        for name, cases in groups.items():
            root = _mkdir(target / name, cleanup)
            evidence = _mkdir(root / "evidence", cleanup)
            rows = [(key, _practice_case(_mkdir(evidence / key, cleanup), label, mode, originals, scope, cleanup))
                    for key, label, mode in cases]
            suite = root / "suite.json"
            _, pin = save_file(suite, session_suite.registry(rows), cleanup)
            packet = session_exam.write_packet(suite, pin, evidence, root / "packet", cleanup)
            receipts[name] = dict(packet, suite_sha256=pin)
        save_file(target / "receipts.json", canonical(receipts) + b"\n", cleanup)
        cleanup.pop_all()
    return {"status": "SYNTHETIC_PRACTICE", "owners": str(ledger_root), "sets": receipts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("practice", allow_abbrev=False)
    create.add_argument("--output", type=Path, required=True)
    run = sub.add_parser("compare", allow_abbrev=False)
    for key in ("base", "later"):
        run.add_argument("--" + key, nargs=3, required=True, metavar=("SUITE", "SHA256", "EVIDENCE"))
    for key in ("first", "feedback", "revision", "answer"):
        run.add_argument("--" + key, nargs=2, required=key in ("first", "answer"), metavar=("FILE", "SHA256"))
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if args.command == "practice":
            print(json.dumps(practice(args.output)))
            return 0
        base = Path(args.base[0]), args.base[1], Path(args.base[2])
        later = Path(args.later[0]), args.later[1], Path(args.later[2])
        separate(args.output, base[2], later[2], product_local_session.ROOT)
        result = compare(base, args.first, later, args.answer, feedback=args.feedback, revision=args.revision)
        data = canonical(result) + b"\n"
        save_report(review_sessions.ROOT, args.output, data)
        receipt = {"status": result["status"], "report_sha256": sha256(data).hexdigest(),
                   "separate_cases": result["separate_cases"], "separate_matches": result["separate_matches"],
                   "excluded": result["excluded"]}
        if args.summary:
            print(summary(result, args.summary == "zh-CN"))
            print("SHA-256 " + receipt["report_sha256"])
        else:
            print(json.dumps(receipt))
        return 0 if result["status"] == "MATCH" else 2
    except (OSError, sqlite3.Error, ValueError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Za-z_0-9-]{1,100}", str(exc)) else "FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
