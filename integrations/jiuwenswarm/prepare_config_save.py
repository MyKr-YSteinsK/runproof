"""Verify a ConfigCenter handoff and prepare a local JiuwenSwarm entry."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import stat
import sys
from uuid import uuid4

from integrations.config_center.save_evidence import InvalidEvidence, recheck_handoff

from .config_save import read_pinned_handoff
from .saved_files import OWNER_ENV_KEYS, SAVED_SCOPE, read_saved_file


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCOPE = "jiuwenswarm-handoff"


def _require_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise InvalidEvidence("MCP_DIRECTORY_INVALID")


def _owner_path(scope):
    local = ROOT / ".local"
    task = local / scope
    parent = task / "jiuwenswarm"
    for part in (ROOT, *ROOT.parents):
        _require_directory(part)
    for part in (local, task, parent):
        part.mkdir(mode=0o700, exist_ok=True)
        _require_directory(part)
    return parent / uuid4().hex


def prepare(handoff, intent, snapshot, handoff_sha256, *, scope):
    if not SAVED_SCOPE.fullmatch(scope):
        raise InvalidEvidence("INVALID_MCP_SCOPE")
    raw_note, note = read_pinned_handoff(handoff, handoff_sha256)
    captured = {}

    def remember(path, maximum):
        raw = read_saved_file(path, maximum)
        captured[path] = raw
        return raw

    try:
        result, checked, _ = recheck_handoff(note, intent, snapshot, read_bytes=remember)
    except OSError as error:
        raise InvalidEvidence("ORIGINAL_INTENT_UNAVAILABLE") from error
    if checked is None:
        raise InvalidEvidence(result["reason"])

    files = {"handoff.txt": raw_note, "intent.json": captured[intent]}
    if snapshot is not None:
        files["snapshot.json"] = captured[snapshot]
    owner = _owner_path(scope)
    with ExitStack() as cleanup:
        owner.mkdir(mode=0o700)
        cleanup.callback(owner.rmdir)
        for name, raw in files.items():
            path = owner / name
            with path.open("xb") as handle:
                cleanup.callback(path.unlink)
                handle.write(raw)
        cleanup.pop_all()

    env = dict.fromkeys(OWNER_ENV_KEYS, str(owner)) | {"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
    return {"name": "runproof-config-save", "enabled": True, "transport": "stdio", "command": sys.executable,
            "args": ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", "--request-id=" + checked["requestNumber"],
                     "--config-handoff-sha256", handoff_sha256], "cwd": str(owner), "env": env}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("handoff", type=Path, help="saved v1 handoff text")
    parser.add_argument("intent", type=Path, help="original intent JSON")
    parser.add_argument("--handoff-sha256", required=True, type=str.lower, help="SHA-256 from the trusted sender")
    parser.add_argument("--snapshot", type=Path, help="snapshot listed in the handoff")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="directory name under .local for the new entry")
    args = parser.parse_args(argv)
    try:
        entry = prepare(args.handoff, args.intent, args.snapshot, args.handoff_sha256, scope=args.scope)
    except (InvalidEvidence, OSError) as error:
        reason = str(error) if isinstance(error, InvalidEvidence) else "MCP_PREPARATION_FAILED"
        print(json.dumps({"status": "REJECTED", "reason": reason}), file=sys.stderr)
        return 3
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
