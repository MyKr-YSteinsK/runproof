"""Prepare the fixed RPF-59 reviewed view using its original offline verifier."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from .lab_cross_domain_contracts import ROOT, strict_json
from .lab_cross_domain_projection import REVIEWED_SHA, projection, read_reviewed_bytes
from .lab_store import LabError

SOURCE_COMMIT = "7ec40ca457b7c749a1264a8f980ffaa8de395354"
WITNESS = "spikes/rpf-59/cross-domain-selection-evidence.json"
INPUTS = (
    "runtime",
    WITNESS,
    "spikes/rpf-59/probe.py",
    "spikes/rpf-53/probe.py",
    "spikes/rpf-55/probe.py",
    "spikes/rpf-53/rev-6/config-live-evidence.json",
)


def load_reviewed_archive():
    if sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 14):
        raise LabError(409, "REVIEWED_PYTHON_MISMATCH")
    raw = read_reviewed_bytes()
    try:
        archive = subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "--no-lazy-fetch",
             "--no-replace-objects", "--no-optional-locks", "--literal-pathspecs",
             "archive", "--format=tar", SOURCE_COMMIT, "--", *INPUTS],
            cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=True,
        ).stdout
        if len(archive) > 8 * 1024 * 1024:
            raise LabError(409, "REVIEWED_ARCHIVE_UNAVAILABLE")
        with TemporaryDirectory(prefix="runproof-rpf59-") as scratch:
            source = Path(scratch)
            with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as package:
                members = package.getmembers()
                if any(not (item.isdir() or item.isfile()) for item in members):
                    raise LabError(409, "REVIEWED_ARCHIVE_UNAVAILABLE")
                package.extractall(source, members=members, filter="data")
            if (source / WITNESS).read_bytes() != raw:
                raise LabError(409, "REVIEWED_WITNESS_DIGEST")
            environment = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")
                           if name in os.environ}
            run = subprocess.run(
                [sys.executable, "-E", "-S", "-B", "-m",
                 "runtime.runproof_runtime.effectwitness.pge_select_verify", WITNESS, "--sha256", REVIEWED_SHA],
                cwd=source, env=environment, stdin=subprocess.DEVNULL, capture_output=True, timeout=20,
            )
    except (OSError, tarfile.TarError, subprocess.SubprocessError) as error:
        raise LabError(409, "REVIEWED_ARCHIVE_UNAVAILABLE") from error
    if run.returncode:
        reason = "REVIEWED_PYTHON_MISMATCH" if run.stdout.strip() == b"ACTUAL_CALLABLE" else "REVIEWED_WITNESS_UNVERIFIED"
        raise LabError(409, reason)
    try:
        verdict = strict_json(run.stdout)
        if verdict["status"] != "PASS" or verdict["source_kind"] != "REAL_EXPLORER_CONTROLLED_TARGETS":
            raise ValueError("REVIEWED_VERDICT")
        envelope = strict_json(raw)
        verdict["verifier_identity"] = envelope["verifier_identity"] | {"source_commit": SOURCE_COMMIT}
        summary = projection(envelope["payload"], "REVIEWED", REVIEWED_SHA, len(raw), verdict)
    except (ValueError, TypeError, KeyError) as error:
        raise LabError(409, "REVIEWED_WITNESS_UNVERIFIED") from error
    return summary, raw
