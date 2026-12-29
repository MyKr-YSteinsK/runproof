"""Check, explicitly install, or exercise the pinned Windows SDK from a trusted checkout."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = Path("spikes/rpf-129/requirements-win-py312.lock")
LOCK_PIN = "3d218ec92d15b52eb58e795861da1be8fb54c0395d76637e1e4050d83eebcb6c"


def local(root, relative):
    path = root / relative
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError("UNSAFE_DESTINATION")
    for part in path.relative_to(root).parts:
        root = root / part
        if root.is_symlink() or getattr(root, "is_junction", lambda: False)():
            raise ValueError("UNSAFE_DESTINATION")
    return path


def layout(root):
    root = root.resolve()
    lock = root / LOCK_PATH
    if sha256(lock.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != LOCK_PIN:
        raise ValueError("SDK_LOCK_CHANGED")
    base = local(root, ".local/rpf-128-129")
    return {"root": root, "lock": lock, "sdk": local(root, base / "sdk"),
            "python": local(root, base / "sdk/Scripts/python.exe"),
            "cache": local(root, base / "uv-cache")}


def child_env():
    # Never forward ambient credentials, alternate indexes or Python overrides.
    return {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH",
                                       "USERPROFILE", "LOCALAPPDATA", "APPDATA", "COMSPEC")
            if k in os.environ}


def install(paths, uv):
    if not uv or not uv.is_absolute() or uv.name.lower() != "uv.exe" or not uv.is_file():
        raise ValueError("SUPPLY_ABSOLUTE_UV_EXE")
    args = [str(uv), "--no-config", "--no-python-downloads", "--cache-dir", str(paths["cache"])]
    sdk = paths["sdk"]
    sdk.parent.mkdir(parents=True, exist_ok=True)
    sdk.mkdir(exist_ok=False)
    for step in (["venv", "--python", sys.executable, str(sdk)],
                 ["pip", "sync", "--python", str(paths["python"]), "--default-index",
                  "https://pypi.org/simple", "--only-binary", ":all:", "--require-hashes", str(paths["lock"])],
                 ["pip", "check", "--python", str(paths["python"])]):
        subprocess.run([*args, *step], cwd=paths["root"], env=child_env(), timeout=900,
                       stdout=sys.stderr, check=True)


def score(exe, *args, sdk=False):
    result = subprocess.run([str(exe), "-E", "-s" if sdk else "-S", "-B", "-X", "utf8",
                             "-m", "demo.openjiuwen_score", *args],
                            cwd=ROOT, env=child_env(), stdout=subprocess.PIPE, timeout=360)
    data = json.loads(result.stdout)
    if not isinstance(data, dict):
        raise ValueError("INVALID_SDK_REPLY")
    if result.returncode:
        raise ValueError(data.get("reason", "SDK_COMMAND_FAILED"))
    return data


def expect_counts(data):
    expected = {"sessions": 6, "refused_config_proposals": 2, "refund_retries": 0, "provider_requests": 0}
    if not isinstance(data, dict) or any(type(data.get(k)) is not int or data[k] != v for k, v in expected.items()):
        raise ValueError("REHEARSAL_MISMATCH")


def rehearse(paths, progress):
    """Choose the only location we can suggest inspecting, before a possibly lost response."""
    folder = local(paths["root"], paths["sdk"].parent / ("openjiuwen-" + uuid4().hex))
    if os.path.lexists(folder):
        raise ValueError("OUTPUT_EXISTS")
    relative = folder.relative_to(paths["root"]).as_posix()
    progress.update(stage="rehearse", original=relative,
                    inspect="python -E -S -B -X utf8 -m demo.openjiuwen_score verify " + relative)
    print(json.dumps(progress), file=sys.stderr, flush=True)
    run = score(paths["python"], "rehearse", str(folder), sdk=True)
    expect_counts(run)
    locations = {"folder": folder, "reference": folder / "run", "html": folder / "index.html",
                 "score_html": folder / "score.html"}
    if (run.get("status") != "OPENJIUWEN_SCORE_REHEARSED"
            or any(run.get(k) != path.as_posix() for k, path in locations.items())
            or not re.fullmatch("[0-9a-f]{32}", run.get("run_id") or "")
            or not all(re.fullmatch("[0-9a-f]{64}", run.get(k) or "")
                       for k in ("report_sha256", "score_html_sha256"))):
        raise ValueError("REHEARSAL_MISMATCH")
    pin = run["report_sha256"]
    progress.update(stage="verify", inspect=progress["inspect"] + " --expect-report-sha256 " + pin)
    print(json.dumps(progress), file=sys.stderr, flush=True)
    check = score(sys.executable, "verify", str(folder), "--expect-report-sha256", pin)
    expect_counts(check)
    page = {"status": "CHECKED", "sha256": run["score_html_sha256"]}
    if (check.get("status") != "OPENJIUWEN_FOLDER_CHECKED" or check.get("run_id") != run["run_id"]
            or check.get("report_sha256") != pin or check.get("score_html") != page
            or type(check.get("refund_attempts")) is not int or check["refund_attempts"] != 6):
        raise ValueError("REHEARSAL_MISMATCH")
    return run, check["status"]


def prepare(paths, args, progress=None):
    if progress is None:
        progress = {}
    progress["stage"] = "environment"
    if not paths["sdk"].exists():
        if not args.install:
            raise ValueError("SDK_MISSING_USE_INSTALL_WITH_UV")
        progress["stage"] = "install"
        install(paths, args.uv)
        progress["stage"] = "environment"
    if not paths["python"].is_file() or not (paths["sdk"] / "pyvenv.cfg").is_file():
        raise ValueError("EXISTING_ENVIRONMENT_INCOMPLETE")
    info = score(paths["python"], "check-environment", sdk=True)
    if (not isinstance(info, dict) or info.get("status") != "OPENJIUWEN_ENVIRONMENT_CHECKED"
            or info.get("lock_sha256") != LOCK_PIN):
        raise ValueError("SDK_ENVIRONMENT_NOT_VERIFIED")
    if args.rehearse:
        info["run"], info["verified"] = rehearse(paths, progress)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--plan", action="store_true", help="print paths only, never install or run")
    parser.add_argument("--install", action="store_true", help="create a missing environment only")
    parser.add_argument("--uv", type=Path, help="trusted absolute path to uv.exe for first install")
    parser.add_argument("--rehearse", action="store_true", help="run six fixed replies and independently recheck")
    args = parser.parse_args()
    progress = {"stage": "preflight"}
    try:
        paths = layout(ROOT)
        print(json.dumps({"interpreter": sys.executable, **paths}, default=str), file=sys.stderr)
        if args.plan:
            return 0
        if (sys.platform != "win32" or platform.machine().upper() != "AMD64"
                or sys.version_info[:2] != (3, 12) or sys.implementation.name != "cpython"
                or sys.base_prefix != sys.prefix):
            raise ValueError("USE_BASE_WINDOWS_X64_CPYTHON_312")
        print(json.dumps(prepare(paths, args, progress)))
        return 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError, KeyboardInterrupt) as error:
        known = type(error) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(error))
        reason = str(error) if known else type(error).__name__
        print(json.dumps({"status": "SETUP_STOPPED", "reason": reason, **progress}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
