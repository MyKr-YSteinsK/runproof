"""Investigate a stopped Reference Agent session or recover its stored original Witness."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .competition_agent_archive import ReadbackUnavailable, read_bound_session, run_readback
from .competition_agent_investigation import verify_investigation_session
from .competition_agent_session import SCHEMA, AgentProduct
from .competition_agent_source_match import CandidateUnavailable, checked_source, commit_source, git_read, valid_commit
from .competition_agent_verify import verify
from .product_local_contracts import REQUEST, SESSION, canonical, strict
from .product_local_ports import SQLITE_WAL_UNSUPPORTED
from .product_local_verify import MAX_WITNESS


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("INVALID_ARGUMENTS")


def _reject(reason, code, *, status="INVESTIGATION_UNAVAILABLE"):
    print(json.dumps({"status": status, "reason": reason}), file=sys.stderr)
    return code


def _session_from_report(path, anchor):
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_WITNESS + 1)
    except (OSError, ValueError) as error:
        raise ValueError("REPORT_UNREADABLE") from error
    try:
        result = verify(raw, anchor)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, OSError, RecursionError) as error:
        reason = str(error)
        if reason not in {"WITNESS_DIGEST", "INVESTIGATION_SOURCE_MISMATCH", "INVESTIGATION_LEGACY_SCHEMA"}:
            reason = "REPORT_INVALID"
        raise ValueError(reason) from error
    if "assessment" not in result:
        raise ValueError("REPORT_REQUIRED")
    return json.loads(raw)["session"]


def _witness_unavailable(reason, code=3):
    return _reject(reason, code, status="WITNESS_UNAVAILABLE")


def _recover_witness(app, field, identity, expected_owner):
    # Read the row within the transaction that checked the owner and session bindings.
    with app.read_bound_ledger() as (db, _, binding):
        if expected_owner is not None and binding["instance"] != expected_owner:
            return _witness_unavailable("OWNER_ID_MISMATCH")
        row = db.execute(f"SELECT payload,witness FROM sessions WHERE {field}=?", (identity,)).fetchone()
    if row is None:
        return _witness_unavailable("SESSION_NOT_FOUND", 1)
    payload, witness = row
    record = strict(payload)
    if record["status"] != "COMPLETED":
        return _witness_unavailable("SESSION_NOT_COMPLETED")
    if witness is None:
        return _witness_unavailable("ORIGINAL_WITNESS_MISSING")
    if type(witness) is not bytes or not 0 < len(witness) <= MAX_WITNESS:
        return _witness_unavailable("ORIGINAL_WITNESS_INVALID")
    try:
        envelope = strict(witness)
    except (RecursionError, ValueError):
        return _witness_unavailable("ORIGINAL_WITNESS_INVALID")
    if (type(envelope) is not dict or set(envelope) != {"schema", "issuer", "session"}
            or envelope["schema"] != SCHEMA or envelope["issuer"] != "NOT_ESTABLISHED"
            or type(envelope["session"]) is not dict):
        return _witness_unavailable("ORIGINAL_WITNESS_INVALID")
    if canonical(envelope["session"]) != canonical(record):
        return _witness_unavailable("ORIGINAL_WITNESS_SESSION_MISMATCH")
    sys.stdout.buffer.write(witness)
    return 0


def _investigate_at_commit(owner, field, identity, expected_owner, commit):
    app, record = read_bound_session(owner, field, identity, expected_owner)
    try:
        declared = checked_source(record["source"])
        actual = commit_source(commit)
    except CandidateUnavailable as error:
        raise ReadbackUnavailable("SOURCE_COMMIT_UNAVAILABLE") from error
    except ValueError as error:
        raise ReadbackUnavailable(str(error)) from error
    if declared != actual:
        raise ReadbackUnavailable("SOURCE_COMMIT_MISMATCH")
    try:
        repo = git_read("SOURCE_EXPORT_FAILED", "rev-parse", "--show-toplevel").decode("utf-8").rstrip("\r\n")
        runtime_zip = git_read("SOURCE_EXPORT_FAILED", "archive", "--format=zip", commit, "--",
                               "runtime/__init__.py", "runtime/runproof_runtime", cwd=repo)
    except CandidateUnavailable as error:
        raise ReadbackUnavailable("SOURCE_EXPORT_FAILED") from error
    return run_readback(runtime_zip, app.owner, record)


def main(argv=None):
    parser = _ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", type=Path, required=True, action="append")
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--request", action="append")
    selector.add_argument("--session", action="append")
    selector.add_argument("--from-report", type=Path, action="append",
                          help="locate the session named by a verified saved investigation")
    parser.add_argument("--expected-owner-id", action="append", default=[],
                        help="original data directory ID for a request or session lookup")
    parser.add_argument("--expected-sha256", action="append", default=[],
                        help="independently saved SHA-256 of the file passed to --from-report")
    parser.add_argument("--original-witness", action="store_true",
                        help="export stored Witness bytes for --request or --session without reading business state")
    parser.add_argument("--source-commit", action="append", default=[],
                        help="investigate with a trusted matching full SHA from local Git")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _reject("INVALID_ARGUMENTS", 2)
    if len(args.owner) != 1 or len(args.expected_sha256) > 1 or len(args.expected_owner_id) > 1:
        return _reject("INVALID_ARGUMENTS", 2)
    if args.source_commit and (len(args.source_commit) != 1 or not valid_commit(args.source_commit[0])
                               or args.original_witness or args.from_report is not None):
        return _reject("INVALID_ARGUMENTS", 2)
    expected_owner = args.expected_owner_id[0] if args.expected_owner_id else None
    if expected_owner is not None and (args.from_report is not None or not SESSION.fullmatch(expected_owner)):
        return _reject("INVALID_ARGUMENTS", 2)
    saved = None
    owner_mismatch = "OWNER_ID_MISMATCH"
    if args.from_report is not None:
        if len(args.from_report) != 1 or args.original_witness:
            return _reject("INVALID_ARGUMENTS", 2)
        anchor = args.expected_sha256[0] if args.expected_sha256 else None
        try:
            saved = _session_from_report(args.from_report[0], anchor)
        except ValueError as error:
            return _reject(str(error), 3)
        field, identity = "id", saved["session_id"]
        expected_owner = saved["owner_id"]
        owner_mismatch = "REPORT_OWNER_MISMATCH"
    else:
        if args.request is not None:
            field, identities, pattern = "request", args.request, REQUEST
        else:
            field, identities, pattern = "id", args.session, SESSION
        if args.expected_sha256 or len(identities) != 1 or not pattern.fullmatch(identities[0]):
            return _reject("INVALID_ARGUMENTS", 2)
        identity = identities[0]

    try:
        if args.source_commit:
            report_bytes = _investigate_at_commit(args.owner[0], field, identity, expected_owner,
                                                   args.source_commit[0].lower())
            sys.stdout.buffer.write(report_bytes)
            return 0
        app = AgentProduct(args.owner[0])
        if args.original_witness:
            return _recover_witness(app, field, identity, expected_owner)
        with app.open(readonly=True):
            if expected_owner is not None:
                with app.read_bound_ledger() as (_, _, binding):
                    if binding["instance"] != expected_owner:
                        return _reject(owner_mismatch, 3)
            record, _ = app.lookup(field, identity)
            if record is None:
                return _reject("SESSION_NOT_FOUND", 1)
            verify_investigation_session(record)
            if saved is None and expected_owner is not None and record["owner_id"] != expected_owner:
                return _reject(owner_mismatch, 3)
            if saved is not None and (
                (record["session_id"], record["owner_id"], record["request_id"]) !=
                (saved["session_id"], saved["owner_id"], saved["request_id"])
                or record["events"][:len(saved["events"])] != saved["events"]
            ):
                return _reject("REPORT_SESSION_MISMATCH", 3)
            report = app.investigate(record)
    except ReadbackUnavailable as error:
        return _reject(str(error), 1 if str(error) == "SESSION_NOT_FOUND" else 3)
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, sqlite3.Error, TypeError, ValueError) as error:
        reason = str(error)
        if args.original_witness:
            return _witness_unavailable(reason if reason == SQLITE_WAL_UNSUPPORTED else "LEDGER_UNAVAILABLE")
        if reason not in {SQLITE_WAL_UNSUPPORTED, "INVESTIGATION_SOURCE_MISMATCH", "SESSION_READBACK_UNCONFIRMED"}:
            reason = "READBACK_UNAVAILABLE"
        return _reject(reason, 3)
    sys.stdout.buffer.write(canonical(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
