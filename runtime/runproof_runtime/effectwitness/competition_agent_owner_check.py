"""Check one stopped Reference Agent owner's reservation structure locally."""
import json
from pathlib import Path
import sqlite3
import sys

from .competition_agent_session import AgentProduct
from .product_local_ports import SQLITE_WAL_UNSUPPORTED
from .product_local_session import ReservationCountMismatch


REASONS = {
    "OWNER_SCOPE", "OWNER_REQUIRED", "OWNER_REPARSE", "OWNER_HARDLINK",
    "OWNER_BINDING", "OWNER_BINDING_MISSING", "RESERVATION_BINDING",
    "LEDGER_SCHEMA", "LEDGER_CONTENT", "SESSION_BINDING", SQLITE_WAL_UNSUPPORTED,
}
PRESERVE = "PRESERVE_OWNER_AND_REVIEW_NO_REPLAY"


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(json.dumps({"status": "CHECK_UNAVAILABLE", "reason": "INVALID_ARGUMENTS"}))
        return 3
    try:
        sessions, reservations = AgentProduct(Path(args[0])).reservation_counts()
    except ReservationCountMismatch as error:
        print(json.dumps({
            "status": "STRUCTURE_MISMATCH", "reason": "RESERVATION_COUNT",
            "session_rows": error.session_rows, "reservation_entries": error.reservation_entries,
            "next": PRESERVE,
        }))
        return 1
    except (OSError, sqlite3.Error, ValueError, RecursionError) as error:
        reason = str(error)
        print(json.dumps({"status": "CHECK_UNAVAILABLE",
                          "reason": reason if reason in REASONS else "LEDGER_UNREADABLE",
                          "next": PRESERVE}))
        return 3
    print(json.dumps({"status": "STRUCTURE_OK", "session_rows": sessions, "reservation_entries": reservations}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
