"""Collect one missing investigation from a stopped owner after recomputing both pinned reviews."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import sys

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest
from runtime.runproof_runtime.effectwitness.product_local_verify import MAX_WITNESS

from .batch_report import MAX_BYTES, read_report
from .review_sessions import MAX_FILES, ROOT, compare, comparison_summary, review
from .session_scope import checked_session


def _destination(path):
    directory = Path(os.path.abspath(path))
    local = ROOT / ".local"
    if (not directory.is_relative_to(local) or directory == local or not directory.parent.is_dir()
            or directory.resolve().is_relative_to(product_local_session.ROOT.resolve())
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", directory.name) or directory.is_reserved()):
        raise ValueError("SUPPLEMENT_OUTPUT_SCOPE")
    _plain(directory)
    if os.path.lexists(directory):
        raise ValueError("SUPPLEMENT_OUTPUT_EXISTS")
    return directory


def _target(check, ident):
    entries = check["records"]
    if check["outside"] or any("RECORD_DIFFERS" in (row["before"], row["after"]) for row in entries):
        raise ValueError("RECONCILE_SCOPE_FIRST")
    for row in entries:
        if row["session_id"] == ident:
            if "INVESTIGATED" in (row["before"], row["after"]):
                raise ValueError("USE_EXISTING_INVESTIGATION")
            return row
    raise ValueError("SESSION_OUTSIDE_SCOPE")


def _save(path, data, cleanup):
    with path.open("xb") as stream:
        cleanup.callback(path.unlink)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    return str(path), sha256(data).hexdigest()


def supplement(reports, investigations, witnesses, scope, ident, owner, output, *, details=None):
    directory = _destination(output)
    original = compare(reports, investigations, witnesses, scope)
    expected = _target(original["coverage"], ident)
    # Retain every distinct original, including adverse readings missing from the latest list.
    selected = {}
    for role, files in (("investigation", investigations), ("witness", witnesses)):
        for path, pin in files:
            selected[pin.lower()] = role, read_report(Path(path), pin.lower(), maximum=MAX_WITNESS)
    latest = read_report(Path(reports[2]), reports[3].lower())
    scope_bytes = read_report(Path(scope[0]), scope[1].lower())
    try:
        product, session, witness = checked_session(owner, expected["owner_id"])
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError,
            IndexError, RecursionError, OverflowError) as exc:
        raise ValueError("STOPPED_OWNER_UNCONFIRMED") from exc
    if session["session_id"] != ident or digest(session) != expected["record_sha256"]:
        raise ValueError("SCOPE_RECORD_CHANGED")
    if witness is not None:
        selected[sha256(witness).hexdigest()] = "witness", witness
    if len(selected) + 1 > MAX_FILES:
        raise ValueError("SUPPLEMENT_FILE_LIMIT")

    with ExitStack() as cleanup:
        directory.mkdir(mode=0o700)
        cleanup.callback(directory.rmdir)
        baseline = _save(directory / "before.json", latest, cleanup)
        assignment = _save(directory / "scope.json", scope_bytes, cleanup)
        files = {"investigation": [], "witness": []}
        for index, pin in enumerate(sorted(selected), 1):
            role, raw = selected[pin]
            name = "original-witness.json" if role == "witness" and raw == witness else f"{role}-{index:02d}.json"
            files[role].append(_save(directory / name, raw, cleanup))

        # Only this call touches business targets. It uses the exact checked record, not a second lookup.
        report = canonical(product.investigate(session))
        added = _save(directory / "supplement.json", report, cleanup)
        files["investigation"].append(added)
        updated = canonical(review(files["investigation"], files["witness"])) + b"\n"
        if len(updated) > MAX_BYTES:
            raise ValueError("BATCH_REPORT_TOO_LARGE")
        saved = _save(directory / "review.json", updated, cleanup)
        result = compare([*baseline, *saved], files["investigation"], files["witness"], assignment, details=details)
        result["supplement"] = {"session_id": ident, "investigation_sha256": added[1],
                                "witness_sha256": sha256(witness).hexdigest() if witness else None,
                                "prior_before_sha256": original["before_sha256"]}
        cleanup.pop_all()
        return result


def _hint(reason, zh):
    if reason in {"STOPPED_OWNER_UNCONFIRMED", "SCOPE_RECORD_CHANGED"}:
        return ("请保留现场并核对停写目录、实例编号和登记时的完整执行记录。"
                if zh else "Preserve the files. Check the stopped owner, instance ID and registered record.")
    if reason == "USE_EXISTING_INVESTIGATION":
        return "已有调查，请先找回原报告。" if zh else "Use the existing investigation from the two lists."
    if reason == "SUPPLEMENT_FILE_LIMIT":
        return "合并后超过 32 份原件，保留全部材料并转人工。" if zh else "Over 32 originals. Keep both sets for review."
    if reason.startswith("SUPPLEMENT_OUTPUT"):
        return "请指定 .local 下账本目录外的新目录。" if zh else "Use a new directory under .local outside the owner root."
    return ("请核对范围、两份清单、原件与输出位置，勿重试业务写入。"
            if zh else "Check scope, both reviews, originals and destination. Do not retry business writes.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for flag in ("investigation", "witness"):
        parser.add_argument("--" + flag, action="append", nargs=2, metavar=("FILE", "SHA256"), default=[])
    parser.add_argument("--compare-reports", nargs=4, action="append", required=True,
                        metavar=("BEFORE", "SHA256", "AFTER", "SHA256"))
    parser.add_argument("--scope", nargs=2, action="append", required=True, metavar=("FILE", "SHA256"))
    parser.add_argument("--owner", action="append", required=True, help="Stopped Reference Agent owner directory")
    parser.add_argument("--session", action="append", required=True, help="Session ID with no investigation in either list")
    parser.add_argument("--output", action="append", required=True, help="New directory under .local outside the owner root")
    parser.add_argument("--summary", choices=("zh-CN", "en-US"))
    args = parser.parse_args(argv)
    try:
        if any(len(values) != 1 for values in (args.compare_reports, args.scope, args.owner, args.session, args.output)):
            raise ValueError("AMBIGUOUS_SUPPLEMENT_ARGUMENTS")
        details = {}
        result = supplement(args.compare_reports[0], args.investigation, args.witness, args.scope[0],
                            args.session[0], args.owner[0], args.output[0], details=details)
    except (ValueError, OSError, sqlite3.Error, RuntimeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch("[A-Z_0-9]{1,90}", str(exc)) else "SUPPLEMENT_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        if args.summary:
            print(_hint(reason, args.summary == "zh-CN"), file=sys.stderr)
        return 3
    if args.summary:
        zh = args.summary == "zh-CN"
        print(comparison_summary(result, zh, details=details))
        info = result["supplement"]
        print("补查已保存" if zh else "Supplement saved", info["session_id"])
        print("supplement.json", info["investigation_sha256"])
        if info["witness_sha256"]:
            print("original-witness.json", info["witness_sha256"])
        print("review.json", result["after_sha256"])
        print("单独传给接收人的指纹" if zh else "Share this line separately with the recipient")
        print(f"before={result['before_sha256']} review={result['after_sha256']} scope={result['coverage']['scope_sha256']}")
    else:
        print(json.dumps(result))
    return 2 if result["status"] == "MANUAL_REVIEW_REQUIRED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
