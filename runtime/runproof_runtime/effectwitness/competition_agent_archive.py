"""Use a matched local Runtime for read-only investigation and file verification."""
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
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


@contextmanager
def runtime_snapshot(runtime_zip, prefix):
    local = OWNER_ROOT.parent
    local.mkdir(exist_ok=True)
    if local.resolve() != local:
        raise OSError("Runtime snapshot requires the repository's .local directory")
    with TemporaryDirectory(prefix=prefix, dir=local) as location:
        with ZipFile(BytesIO(runtime_zip)) as archive:
            archive.extractall(location)
        yield Path(location)


def run_readback(runtime_zip, owner, record):
    from .product_local_contracts import digest

    # Isolation keeps imports in the archive. The worker still confines the owner to this repository.
    try:
        with runtime_snapshot(runtime_zip, WORK_PREFIX) as location:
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


_VERIFY_FILE = """
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path.cwd()))
from runtime.runproof_runtime.effectwitness.competition_agent_verify import verify

try:
    checked = verify(sys.stdin.buffer.read(), sys.argv[1] or None)
except (AttributeError, IndexError, KeyError, OSError, RecursionError, TypeError, ValueError) as error:
    reason = str(error) if isinstance(error, ValueError) else ""
    print(reason if re.fullmatch(r"[A-Z][A-Z_0-9]{2,63}", reason) else "INVALID_ARTIFACT")
    sys.exit(3)
print(json.dumps(checked))
"""


def verify_in_snapshot(location, raw, anchor):
    try:
        job = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", _VERIFY_FILE, anchor or ""],
                             cwd=location, input=raw, capture_output=True, timeout=45)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError("HISTORICAL_VERIFIER_UNAVAILABLE") from error
    if job.returncode == 3 and re.fullmatch(rb"[A-Z][A-Z_0-9]{2,63}", job.stdout.strip()):
        raise ValueError(job.stdout.strip().decode("ascii"))
    if job.returncode != 0:
        raise ValueError("HISTORICAL_VERIFIER_UNAVAILABLE")
    try:
        checked = json.loads(job.stdout)
    except (ValueError, RecursionError) as error:
        raise ValueError("HISTORICAL_VERIFIER_UNAVAILABLE") from error
    status = "VERIFIED_ANCHORED" if anchor is not None else "CONTENT_CHECKED_LOCAL"
    if (not isinstance(checked, dict) or checked.get("status") != status
            or checked.get("sha256") != sha256(raw).hexdigest()):
        raise ValueError("HISTORICAL_VERIFIER_UNAVAILABLE")
    return checked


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
