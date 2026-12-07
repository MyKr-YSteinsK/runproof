"""Generate a read-only investigation for one session of a stopped Reference Agent owner."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .competition_agent_investigation import verify_investigation_session
from .competition_agent_session import AgentProduct
from .competition_agent_verify import verify
from .product_local_contracts import REQUEST, SESSION, canonical
from .product_local_ports import SQLITE_WAL_UNSUPPORTED
from .product_local_verify import MAX_WITNESS


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("INVALID_ARGUMENTS")


def _reject(reason, code):
    print(json.dumps({"status": "INVESTIGATION_UNAVAILABLE", "reason": reason}), file=sys.stderr)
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
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _reject("INVALID_ARGUMENTS", 2)
    if len(args.owner) != 1 or len(args.expected_sha256) > 1 or len(args.expected_owner_id) > 1:
        return _reject("INVALID_ARGUMENTS", 2)
    expected_owner = args.expected_owner_id[0] if args.expected_owner_id else None
    if expected_owner is not None and (args.from_report is not None or not SESSION.fullmatch(expected_owner)):
        return _reject("INVALID_ARGUMENTS", 2)
    saved = None
    owner_mismatch = "OWNER_ID_MISMATCH"
    if args.from_report is not None:
        if len(args.from_report) != 1:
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
        with AgentProduct(args.owner[0]).open(readonly=True) as app:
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
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, sqlite3.Error, TypeError, ValueError) as error:
        reason = str(error)
        if reason not in {SQLITE_WAL_UNSUPPORTED, "INVESTIGATION_SOURCE_MISMATCH", "SESSION_READBACK_UNCONFIRMED"}:
            reason = "READBACK_UNAVAILABLE"
        return _reject(reason, 3)
    sys.stdout.buffer.write(canonical(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
