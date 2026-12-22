"""Pin the expected Reference Agent sessions from explicitly named, stopped ledgers."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from integrations.jiuwenswarm.saved_files import SHA256
from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent_investigation import verify_session
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION, canonical, digest, strict

from .batch_report import read_report, save_report

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "runproof.session-scope/v1"
MAX_SESSIONS = 32


def checked_session(path, expected):
    """Return the verified session and Witness from the same bound read transaction."""
    product = AgentProduct(Path(path))
    # The Reference Agent admits one session per owner. Check the reservation and
    # consume the row in the same read-only transaction, never opening a target.
    with product.read_bound_ledger() as (db, counts, identity):
        if identity["instance"] != expected:
            raise ValueError("OWNER_ID_MISMATCH")
        if counts != (1, 1):
            raise ValueError("EXPECTED_ONE_SESSION")
        raw, witness = db.execute("SELECT payload, witness FROM sessions").fetchone()
        session = strict(raw)
        verify_session(session)
        if session["status"] == "COMPLETED":
            if not witness or "assessment" in verify(witness) or digest(strict(witness)["session"]) != digest(session):
                raise ValueError("WITNESS_PAIR_MISMATCH")
        elif witness is not None:
            raise ValueError("WITNESS_PAIR_MISMATCH")
        return product, session, witness


def _scope(rows):
    if not 1 <= len(rows) <= MAX_SESSIONS:
        raise ValueError("SCOPE_SIZE")
    for row in rows:
        if (set(row) != {"owner_id", "session_id", "record_sha256"}
                or not SESSION.fullmatch(row["owner_id"]) or not SESSION.fullmatch(row["session_id"])
                or not SHA256.fullmatch(row["record_sha256"])):
            raise ValueError("SCOPE_RECORD")
    if any(len({r[key] for r in rows}) != len(rows) for key in ("owner_id", "session_id", "record_sha256")):
        raise ValueError("SCOPE_DUPLICATE")
    return {"schema": SCHEMA, "records": sorted(rows, key=lambda row: row["session_id"])}


def from_ledgers(owners):
    if not 1 <= len(owners) <= MAX_SESSIONS:
        raise ValueError("SCOPE_SIZE")
    rows = []
    for index, (path, expected) in enumerate(owners, 1):
        try:
            _, session, _ = checked_session(path, expected)
            rows.append({"owner_id": expected, "session_id": session["session_id"], "record_sha256": digest(session)})
        except (AttributeError, IndexError, KeyError, OSError, OverflowError, RecursionError,
                sqlite3.Error, TypeError, ValueError) as exc:
            # Never echo a path, ledger contents or an untrusted exception.
            raise ValueError(f"SCOPE_OWNER_{index}_UNCONFIRMED") from exc
    return _scope(rows)


def read_scope(path, pin):
    try:
        raw = read_report(Path(path), pin.lower(), maximum=16 * 1024)
        scope = _scope(strict(raw)["records"])
        if raw != canonical(scope) + b"\n":
            raise ValueError
        return scope["records"]
    except (ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError, OSError) as exc:
        raise ValueError("INVALID_SESSION_SCOPE") from exc


def coverage(scope, before, after):
    path, pin = scope
    expected = read_scope(path, pin)
    ids = {r["session_id"] for r in expected}
    outside = []

    def inspect(records, row):
        matches = [r for r in records if r["session_id"] == row["session_id"]]
        if not matches:
            return "ABSENT"
        if len(matches) != 1 or matches[0]["record_sha256"] != row["record_sha256"]:
            return "RECORD_DIFFERS"
        if matches[0]["owner_id"] != row["owner_id"]:
            raise ValueError("SCOPE_OWNER_MISMATCH")
        return "WITNESS_ONLY" if "MISSING_INVESTIGATION" in matches[0]["blockers"] else "INVESTIGATED"

    for side, records in (("before", before), ("after", after)):
        outside.extend({"side": side, "session_id": r["session_id"], "record_sha256": r["record_sha256"]}
                       for r in records if r["session_id"] not in ids)
    rows = [dict(row, before=inspect(before, row), after=inspect(after, row)) for row in expected]
    missing = sum(r["before"] == r["after"] == "ABSENT" for r in rows)
    count = sum(r["after"] == "INVESTIGATED" for r in rows)
    needs_check = count != len(rows) or bool(outside) or any(r["before"] == "RECORD_DIFFERS" for r in rows)
    return {"scope_sha256": pin.lower(), "records": rows, "outside": outside, "missing_both": missing,
            "after_investigated": count, "needs_review": needs_check}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", nargs=2, action="append", required=True, metavar=("DIRECTORY", "INSTANCE_ID"))
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--save-scope", type=Path)
    output.add_argument("--check-scope", nargs=2, metavar=("FILE", "SHA256"))
    args = parser.parse_args(argv)
    try:
        scope = from_ledgers(args.owner)
        raw = canonical(scope) + b"\n"
        if args.check_scope:
            if scope["records"] != read_scope(*args.check_scope):
                raise ValueError("SESSION_SCOPE_MISMATCH")
        else:
            if args.save_scope.resolve().is_relative_to(product_local_session.ROOT.resolve()):
                raise ValueError("SCOPE_OUTPUT_INSIDE_OWNER_ROOT")
            save_report(ROOT, args.save_scope, raw)
    except (ValueError, OSError, RuntimeError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "SCOPE_FILE_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps({"status": "SCOPE_MATCHED" if args.check_scope else "SCOPE_SAVED",
                      "sessions": len(scope["records"]), "scope_sha256": sha256(raw).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
