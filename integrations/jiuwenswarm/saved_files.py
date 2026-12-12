"""Read and prepare ordinary files for one local evidence registration."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
from uuid import uuid4


SHA256 = re.compile(r"[a-f0-9]{64}")
SAVED_SCOPE = re.compile(r"[a-z][a-z0-9-]{0,62}")
DEFAULT_SCOPE = "jiuwenswarm-handoff"
OWNER_ENV_KEYS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                  "UV_CACHE_DIR", "PIP_CACHE_DIR", "TEMP", "TMP")


def read_saved_file(path, maximum):
    original = path.lstat()
    if (not stat.S_ISREG(original.st_mode) or original.st_nlink != 1
            or getattr(original, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("ARTIFACT_UNREADABLE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if ((opened.st_dev, opened.st_ino) != (original.st_dev, original.st_ino)
                or not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1):
            raise OSError("ARTIFACT_UNREADABLE")
        return stream.read(maximum + 1)


class PreparationError(ValueError):
    """An evidence registration could not be prepared."""


def require_scope(scope):
    if not SAVED_SCOPE.fullmatch(scope):
        raise PreparationError("INVALID_MCP_SCOPE")


def _require_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise PreparationError("MCP_DIRECTORY_INVALID")


def require_saved_owner(root, directory):
    owner = directory.resolve()
    local = root / ".local"
    if (owner != directory or not owner.is_relative_to(local) or len(owner.relative_to(local).parts) != 3
            or owner.parent.name != "jiuwenswarm" or not SAVED_SCOPE.fullmatch(owner.parents[1].name)
            or not re.fullmatch(r"[0-9a-f]{32}", owner.name) or not owner.is_dir()):
        raise RuntimeError("TASK_OWNER_CWD_REQUIRED")
    for part in (owner, *owner.parents):
        if getattr(part.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise RuntimeError("TASK_OWNER_CWD_REQUIRED")
    if os.path.lexists(owner / ".env"):
        raise RuntimeError("TASK_OWNER_DOTENV_PRESENT")
    return owner


def require_received_directory(root, directory, *, allow_local_root=False):
    """Validate an operator-selected copy without consulting the sender's directory."""
    local = root / ".local"
    directory = Path(os.path.abspath(directory))
    if not directory.is_relative_to(local) or (directory == local and not allow_local_root):
        raise PreparationError("RECEIVED_DIRECTORY_SCOPE")
    try:
        for part in (directory, *directory.parents):
            _require_directory(part)
    except (OSError, PreparationError) as error:
        raise PreparationError("RECEIVED_DIRECTORY_INVALID") from error
    return directory


def owner_environment(root, owner):
    return dict.fromkeys(OWNER_ENV_KEYS, str(owner)) | {"PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}


def workswarm_connector(entry):
    connector = {"command": entry["command"], "args": [*entry["args"], "--owner-directory", entry["cwd"]],
                 "env": entry["env"]}
    return {"mcpServers": {entry["name"]: connector}}


def registration_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def read_connector_bytes(root, path, digest):
    """Treat the previous desktop configuration strictly as data, even with a matching pin."""
    if not SHA256.fullmatch(digest.lower()):
        raise ValueError("CONNECTOR_DIGEST_INVALID")
    path = Path(path).absolute()
    try:
        parent = require_received_directory(root, path.parent, allow_local_root=True)
        raw = read_saved_file(parent / path.name, 65536)
    except (OSError, ValueError) as error:
        raise ValueError("CONNECTOR_FILE_UNAVAILABLE") from error
    if len(raw) > 65536:
        raise ValueError("CONNECTOR_FILE_TOO_LARGE")
    if sha256(raw).hexdigest() != digest.lower():
        raise ValueError("CONNECTOR_DIGEST_MISMATCH")
    return raw


def local_registration(root, owner, name, arguments):
    return {"name": name, "enabled": True, "transport": "stdio", "command": sys.executable,
            "args": ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly", *arguments],
            "cwd": str(owner), "env": owner_environment(root, owner)}


def prepare_entry(root, scope, name, arguments, files, *, save_entry=False, desktop=False):
    """Publish one registration after all checked bytes have been copied."""
    require_scope(scope)
    local = root / ".local"
    task = local / scope
    parent = task / "jiuwenswarm"
    for part in (root, *root.parents):
        _require_directory(part)
    for part in (local, task, parent):
        part.mkdir(mode=0o700, exist_ok=True)
        _require_directory(part)
    owner = parent / uuid4().hex
    entry = local_registration(root, owner, name, arguments)
    if save_entry:
        files = files | {"entry.json": registration_bytes(entry)}
        if desktop:
            files["workswarm.json"] = registration_bytes(workswarm_connector(entry))
    with ExitStack() as cleanup:
        owner.mkdir(mode=0o700)
        cleanup.callback(owner.rmdir)
        for filename, raw in files.items():
            path = owner / filename
            with path.open("xb") as handle:
                cleanup.callback(path.unlink)
                handle.write(raw)
        cleanup.pop_all()

    return entry
