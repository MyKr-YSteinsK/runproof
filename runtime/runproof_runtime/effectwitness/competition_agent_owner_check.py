"""Check one stopped Reference Agent owner's reservations or recovery prefixes locally."""
import json
from pathlib import Path
import sqlite3
import sys

from .competition_agent_investigation import verify_session
from .competition_agent_session import AgentProduct
from .product_local_ports import SQLITE_WAL_UNSUPPORTED
from .product_local_session import ReservationCountMismatch, recovery_candidates


REASONS = {
    "OWNER_SCOPE", "OWNER_REQUIRED", "OWNER_REPARSE", "OWNER_HARDLINK",
    "OWNER_BINDING", "OWNER_BINDING_MISSING", "RESERVATION_BINDING",
    "LEDGER_SCHEMA", "LEDGER_CONTENT", "SESSION_BINDING", SQLITE_WAL_UNSUPPORTED,
    "RECOVERY_SOURCE_MISMATCH",
}
PREFIX_FAILURES = {"EVENT_CHAIN", "EVENT_ORDER", "ROUND_BINDING", "STATUS_BINDING"}
PRESERVE = "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"


def check_recovery(product):
    with product.read_bound_ledger() as (db, (sessions, reservations), identity):
        if identity.get("source") != product.source:
            raise sqlite3.DatabaseError("RECOVERY_SOURCE_MISMATCH")
        count = 0
        for _, record in recovery_candidates(db):
            try:
                verify_session(record)
            except (AttributeError, IndexError, KeyError, RecursionError, TypeError, ValueError) as error:
                reason = str(error)
                if reason == "INVESTIGATION_SOURCE_MISMATCH":
                    raise sqlite3.DatabaseError("RECOVERY_SOURCE_MISMATCH") from error
                result = {"status": "RECOVERY_PREFIX_UNCONFIRMED", "reason": "SESSION_READBACK_UNCONFIRMED",
                          "next": PRESERVE}
                if reason in PREFIX_FAILURES:
                    result["prefix_failure"] = reason
                return result, 1
            count += 1
        return {
            "status": "RECOVERY_PREFIXES_OK" if count else "NO_RECOVERY_CANDIDATES",
            "session_rows": sessions, "reservation_entries": reservations, "recovery_candidates": count,
        }, 0


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    recovery = bool(args and args[0] == "--check-recovery")
    if recovery:
        args = args[1:]
    if len(args) != 1:
        print(json.dumps({"status": "CHECK_UNAVAILABLE", "reason": "INVALID_ARGUMENTS"}))
        return 3
    try:
        product = AgentProduct(Path(args[0]))
        if recovery:
            result, code = check_recovery(product)
        else:
            sessions, reservations = product.reservation_counts()
            result = {"status": "STRUCTURE_OK", "session_rows": sessions, "reservation_entries": reservations}
            code = 0
    except ReservationCountMismatch as error:
        print(json.dumps({
            "status": "STRUCTURE_MISMATCH", "reason": "RESERVATION_COUNT",
            "session_rows": error.session_rows, "reservation_entries": error.reservation_entries,
            "next": PRESERVE,
        }))
        return 1
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, sqlite3.Error, TypeError, ValueError) as error:
        reason = str(error)
        print(json.dumps({"status": "CHECK_UNAVAILABLE",
                          "reason": reason if reason in REASONS else "LEDGER_UNREADABLE",
                          "next": PRESERVE}))
        return 3
    print(json.dumps(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
