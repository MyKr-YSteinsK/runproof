"""Generate a read-only investigation for one session of a stopped Reference Agent owner."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .competition_agent_investigation import verify_session
from .competition_agent_session import AgentProduct
from .product_local_contracts import REQUEST, SESSION, canonical
from .product_local_ports import SQLITE_WAL_UNSUPPORTED


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("INVALID_ARGUMENTS")


def _reject(reason, code):
    print(json.dumps({"status": "INVESTIGATION_UNAVAILABLE", "reason": reason}), file=sys.stderr)
    return code


def main(argv=None):
    parser = _ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", type=Path, required=True, action="append")
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--request", action="append")
    selector.add_argument("--session", action="append")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _reject("INVALID_ARGUMENTS", 2)
    if args.request is not None:
        field, identities, pattern = "request", args.request, REQUEST
    else:
        field, identities, pattern = "id", args.session, SESSION
    if len(args.owner) != 1 or len(identities) != 1 or not pattern.fullmatch(identities[0]):
        return _reject("INVALID_ARGUMENTS", 2)

    try:
        with AgentProduct(args.owner[0]).open(readonly=True) as app:
            record, _ = app.lookup(field, identities[0])
            if record is None:
                return _reject("SESSION_NOT_FOUND", 1)
            try:
                verify_session(record)
            except (AttributeError, IndexError, KeyError, RecursionError, TypeError, ValueError) as error:
                reason = str(error)
                if reason != "INVESTIGATION_SOURCE_MISMATCH":
                    reason = "SESSION_READBACK_UNCONFIRMED"
                return _reject(reason, 3)
            report = app.investigate(record)
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, sqlite3.Error, TypeError, ValueError) as error:
        reason = str(error)
        if reason not in {SQLITE_WAL_UNSUPPORTED, "INVESTIGATION_SOURCE_MISMATCH"}:
            reason = "READBACK_UNAVAILABLE"
        return _reject(reason, 3)
    sys.stdout.buffer.write(canonical(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
