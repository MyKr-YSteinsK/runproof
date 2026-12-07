"""Investigate a stopped Reference Agent session or recover its stored original Witness."""
import argparse
from contextlib import contextmanager
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from .competition_agent_archive import (WORK_PREFIX, ReadbackUnavailable, read_bound_session,
                                        readback_in_snapshot, runtime_snapshot, verify_in_snapshot)
from .competition_agent_investigation import verify_investigation_session
from .competition_agent_session import SCHEMA, AgentProduct
from .competition_agent_source_match import (CandidateUnavailable, artifact_source, checked_source, commit_source,
                                             runtime_archive, valid_commit)
from .competition_agent_verify import verify
from .product_local_contracts import REQUEST, SESSION, canonical, strict
from .product_local_ports import SQLITE_WAL_UNSUPPORTED
from .product_local_verify import MAX_WITNESS


EVIDENCE_SOURCE_ERRORS = {
    "REPORT": {"INVESTIGATION_SOURCE_MISMATCH", "INVESTIGATION_LEGACY_SCHEMA"},
    "WITNESS": {"WITNESS_SOURCE_MISMATCH"},
}


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("INVALID_ARGUMENTS")


class _OutputUnavailable(ValueError):
    """The requested evidence path could not be used."""


def _reject(reason, code, *, status="INVESTIGATION_UNAVAILABLE"):
    print(json.dumps({"status": status, "reason": reason}), file=sys.stderr)
    return code


def _output_destination(path, owner):
    try:
        folder = path.parent.resolve(strict=True)
        if not folder.is_dir() or path.name in {"", ".."}:
            raise _OutputUnavailable("OUTPUT_UNAVAILABLE")
        output = folder / path.name
        if output.is_relative_to(owner.resolve()):
            raise _OutputUnavailable("OUTPUT_INSIDE_OWNER")
        if os.path.lexists(output):
            raise _OutputUnavailable("OUTPUT_EXISTS")
        return output
    except (OSError, RuntimeError) as error:
        raise _OutputUnavailable("OUTPUT_UNAVAILABLE") from error


def _write_evidence(raw, output):
    if output is None:
        sys.stdout.buffer.write(raw)
        return 0
    try:
        with TemporaryDirectory(prefix=".runproof-save-", dir=output.parent, ignore_cleanup_errors=True) as work:
            staged = Path(work) / "evidence"
            with staged.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            # Publish atomically against concurrent writers. Windows rename refuses an existing
            # destination. POSIX rename replaces it, so create a link to the complete file there.
            if os.name == "nt":
                staged.rename(output)
            else:
                os.link(staged, output)
    except FileExistsError:
        return _reject("OUTPUT_EXISTS", 3, status="EVIDENCE_SAVE_UNAVAILABLE")
    except OSError:
        return _reject("OUTPUT_UNAVAILABLE", 3, status="EVIDENCE_SAVE_UNAVAILABLE")
    return 0


def _read_saved_evidence(path, kind):
    try:
        with path.open("rb") as stream:
            return stream.read(MAX_WITNESS + 1)
    except (OSError, ValueError) as error:
        raise ValueError(f"{kind}_UNREADABLE") from error


def _session_from_evidence(raw, anchor, verifier, kind):
    try:
        result = verifier(raw, anchor)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, OSError, RecursionError) as error:
        reason = str(error)
        if reason not in EVIDENCE_SOURCE_ERRORS[kind] | {"WITNESS_DIGEST", "HISTORICAL_VERIFIER_UNAVAILABLE"}:
            reason = f"{kind}_INVALID"
        raise ValueError(reason) from error
    if ("assessment" in result) != (kind == "REPORT"):
        raise ValueError(f"{kind}_REQUIRED")
    return json.loads(raw)["session"]


def _check_report_session(record, saved):
    events = record.get("events")
    if (any(record.get(key) != saved[key] for key in ("session_id", "owner_id", "request_id", "source"))
            or not isinstance(events, list) or events[:len(saved["events"])] != saved["events"]):
        raise ReadbackUnavailable("REPORT_SESSION_MISMATCH")


def _read_bound_evidence_session(owner, saved, kind):
    try:
        app, record = read_bound_session(owner, "id", saved["session_id"], saved["owner_id"])
    except ReadbackUnavailable as error:
        if str(error) == "OWNER_ID_MISMATCH":
            raise ReadbackUnavailable(f"{kind}_OWNER_MISMATCH") from error
        raise
    if kind == "REPORT":
        _check_report_session(record, saved)
    elif canonical(record) != canonical(saved):
        # An original Witness contains the complete record of the finished execution.
        raise ReadbackUnavailable("WITNESS_SESSION_MISMATCH")
    return app, record


def _witness_unavailable(reason, code=3):
    return _reject(reason, code, status="WITNESS_UNAVAILABLE")


def _recover_witness(app, field, identity, expected_owner, output):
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
    return _write_evidence(witness, output)


@contextmanager
def _matching_snapshot(commit, declared):
    try:
        actual = commit_source(commit)
    except CandidateUnavailable as error:
        raise ReadbackUnavailable("SOURCE_COMMIT_UNAVAILABLE") from error
    if declared != actual:
        raise ReadbackUnavailable("SOURCE_COMMIT_MISMATCH")
    try:
        runtime_zip = runtime_archive(commit)
    except (CandidateUnavailable, UnicodeError) as error:
        raise ReadbackUnavailable("SOURCE_EXPORT_FAILED") from error
    try:
        with runtime_snapshot(runtime_zip, WORK_PREFIX) as location:
            yield location
    except (BadZipFile, OSError) as error:
        raise ReadbackUnavailable("HISTORICAL_READBACK_UNAVAILABLE") from error


def _investigate_at_commit(owner, field, identity, expected_owner, commit):
    app, record = read_bound_session(owner, field, identity, expected_owner)
    try:
        declared = checked_source(record["source"])
    except ValueError as error:
        raise ReadbackUnavailable(str(error)) from error
    with _matching_snapshot(commit, declared) as location:
        return readback_in_snapshot(location, app.owner, record)


def _investigate_evidence_at_commit(owner, raw, anchor, commit, kind):
    if len(raw) > MAX_WITNESS or (anchor is not None and sha256(raw).hexdigest() != anchor):
        raise ValueError("WITNESS_DIGEST")
    try:
        declared = artifact_source(raw)
    except ValueError as error:
        raise ValueError(f"{kind}_INVALID") from error
    with _matching_snapshot(commit, declared) as location:
        saved = _session_from_evidence(raw, anchor, partial(verify_in_snapshot, location), kind)
        app, record = _read_bound_evidence_session(owner, saved, kind)
        return readback_in_snapshot(location, app.owner, record)


def main(argv=None):
    parser = _ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", type=Path, required=True, action="append")
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--request", action="append")
    selector.add_argument("--session", action="append")
    selector.add_argument("--from-report", type=Path, action="append",
                          help="locate the session named by a verified saved investigation")
    selector.add_argument("--from-witness", type=Path, action="append",
                          help="locate the completed session named by a verified original Agent Witness")
    parser.add_argument("--expected-owner-id", action="append", default=[],
                        help="original data directory ID for a request or session lookup")
    parser.add_argument("--expected-sha256", action="append", default=[],
                        help="independently saved SHA-256 of the file passed to --from-report or --from-witness")
    parser.add_argument("--original-witness", action="store_true",
                        help="export stored Witness bytes for --request or --session without reading business state")
    parser.add_argument("--source-commit", action="append", default=[],
                        help="investigate with a trusted matching full SHA from local Git")
    parser.add_argument("--output", type=Path, action="append", default=[],
                        help="save evidence bytes to a new file outside the data directory")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _reject("INVALID_ARGUMENTS", 2)
    if len(args.owner) != 1 or any(len(values) > 1 for values in (args.expected_sha256, args.expected_owner_id, args.output)):
        return _reject("INVALID_ARGUMENTS", 2)
    if args.source_commit and (len(args.source_commit) != 1 or not valid_commit(args.source_commit[0])
                               or args.original_witness):
        return _reject("INVALID_ARGUMENTS", 2)
    commit = args.source_commit[0].lower() if args.source_commit else None
    expected_owner = args.expected_owner_id[0] if args.expected_owner_id else None
    kind = "WITNESS" if args.from_witness is not None else "REPORT"
    evidence = args.from_witness if kind == "WITNESS" else args.from_report
    if expected_owner is not None and (evidence is not None or not SESSION.fullmatch(expected_owner)):
        return _reject("INVALID_ARGUMENTS", 2)
    try:
        output = _output_destination(args.output[0], args.owner[0]) if args.output else None
    except _OutputUnavailable as error:
        return _reject(str(error), 3, status="EVIDENCE_SAVE_UNAVAILABLE")
    saved = None
    owner_mismatch = "OWNER_ID_MISMATCH"
    if evidence is not None:
        if len(evidence) != 1 or args.original_witness:
            return _reject("INVALID_ARGUMENTS", 2)
        anchor = args.expected_sha256[0] if args.expected_sha256 else None
        try:
            raw = _read_saved_evidence(evidence[0], kind)
            if commit is not None:
                report_bytes = _investigate_evidence_at_commit(args.owner[0], raw, anchor, commit, kind)
                return _write_evidence(report_bytes, output)
            saved = _session_from_evidence(raw, anchor, verify, kind)
        except ValueError as error:
            return _reject(str(error), 1 if str(error) == "SESSION_NOT_FOUND" else 3)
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
        if kind == "WITNESS":
            app, record = _read_bound_evidence_session(args.owner[0], saved, kind)
            verify_investigation_session(record)
            return _write_evidence(canonical(app.investigate(record)), output)
        if commit is not None:
            report_bytes = _investigate_at_commit(args.owner[0], field, identity, expected_owner, commit)
            return _write_evidence(report_bytes, output)
        app = AgentProduct(args.owner[0])
        if args.original_witness:
            return _recover_witness(app, field, identity, expected_owner, output)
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
            if saved is not None:
                _check_report_session(record, saved)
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
    return _write_evidence(canonical(report), output)


if __name__ == "__main__":
    raise SystemExit(main())
