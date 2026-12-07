"""Run one read-only investigation with a matched, locally archived Runtime."""
from io import BytesIO
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile


DRIVER = Path(__file__).resolve()
OWNER_ROOT = DRIVER.parents[3] / ".local" / "rpf-100-product"
WORK_PREFIX = "agent-readback-"
SOURCE_CHANGED = "SESSION_CHANGED_SINCE_SOURCE_MATCH"
WORKER_ERRORS = {
    "LEDGER_UNREADABLE", "SQLITE_WAL_UNSUPPORTED", "OWNER_ID_MISMATCH", "SESSION_NOT_FOUND",
    SOURCE_CHANGED, "INVESTIGATION_SOURCE_MISMATCH", "SESSION_READBACK_UNCONFIRMED",
}


class ReadbackUnavailable(ValueError):
    """Return a stable reason without leaking paths or implementation errors."""


def read_bound_session(owner, field, identity, expected_owner):
    from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
    from runtime.runproof_runtime.effectwitness.product_local_contracts import strict
    from runtime.runproof_runtime.effectwitness.product_local_ports import SQLITE_WAL_UNSUPPORTED

    try:
        app = AgentProduct(owner)
        with app.read_bound_ledger() as (db, _, binding):
            if expected_owner is not None and binding["instance"] != expected_owner:
                raise ReadbackUnavailable("OWNER_ID_MISMATCH")
            column = {"id": "id", "request": "request"}[field]
            row = db.execute(f"SELECT payload FROM sessions WHERE {column}=?", (identity,)).fetchone()
            if row is None:
                raise ReadbackUnavailable("SESSION_NOT_FOUND")
            return app, strict(row[0])
    except ReadbackUnavailable:
        raise
    except (AttributeError, IndexError, KeyError, OSError, RecursionError, sqlite3.Error, TypeError, ValueError) as error:
        reason = str(error)
        raise ReadbackUnavailable(reason if reason == SQLITE_WAL_UNSUPPORTED else "LEDGER_UNREADABLE") from error


def run_readback(runtime_zip, owner, record):
    from .product_local_contracts import digest

    # Isolation keeps imports in the archive. The worker still confines the owner to this repository.
    try:
        with TemporaryDirectory(prefix=WORK_PREFIX, dir=OWNER_ROOT.parent) as location:
            with ZipFile(BytesIO(runtime_zip)) as archive:
                archive.extractall(location)
            job = subprocess.run(
                [sys.executable, "-I", "-S", "-B", str(DRIVER), str(owner),
                 record["session_id"], record["owner_id"], digest(record)],
                cwd=location, stdin=subprocess.DEVNULL, capture_output=True, timeout=45,
            )
    except (BadZipFile, OSError, subprocess.SubprocessError) as error:
        raise ReadbackUnavailable("HISTORICAL_READBACK_UNAVAILABLE") from error
    if job.returncode == 0 and job.stdout:
        return job.stdout
    reason = job.stderr.decode("utf-8", errors="replace").strip()
    raise ReadbackUnavailable(reason if reason in WORKER_ERRORS else "HISTORICAL_READBACK_UNAVAILABLE")


def worker(owner, session, owner_id, expected_record):
    location = Path.cwd().resolve()
    if location.parent != OWNER_ROOT.parent or not location.name.startswith(WORK_PREFIX):
        raise ReadbackUnavailable("HISTORICAL_READBACK_UNAVAILABLE")
    sys.path.insert(0, str(location))
    from runtime.runproof_runtime.effectwitness import product_local_session
    from runtime.runproof_runtime.effectwitness.competition_agent_investigation import verify_session
    from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest

    # An exported package has a different installation root. Read the original owner under its existing boundary.
    product_local_session.ROOT = OWNER_ROOT
    app, record = read_bound_session(owner, "id", session, owner_id)
    if digest(record) != expected_record:
        raise ReadbackUnavailable(SOURCE_CHANGED)
    try:
        verify_session(record)
    except (AttributeError, IndexError, KeyError, RecursionError, TypeError, ValueError) as error:
        reason = str(error)
        raise ReadbackUnavailable(reason if reason == "INVESTIGATION_SOURCE_MISMATCH"
                                  else "SESSION_READBACK_UNCONFIRMED") from error
    return canonical(app.investigate(record))


if __name__ == "__main__":
    try:
        path, session_id, expected_owner, record_sha = sys.argv[1:]
        sys.stdout.buffer.write(worker(Path(path), session_id, expected_owner, record_sha))
    except ReadbackUnavailable as error:
        print(error, file=sys.stderr)
        sys.exit(3)
