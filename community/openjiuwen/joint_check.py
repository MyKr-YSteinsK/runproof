"""Compare independent checks without installing RunProof. Accept only the pinned standalone bundles."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

# Package metadata, distinct from the publication records in ECOSYSTEM.md.
CATALOG = {
    "blind-review": ("swarm-skill", "1.0.0", 13,
        "fac2a8268015901275e835f2509b940051de07da98c67fd95ce4081434d36d97"),
    "callback-audit": ("skill", "1.3.0", 5,
        "50184a2f4b33cd57e0188e84050f1c8f28a9c6f0c17991498f56916b8868c2cc"),
    "retry-audit": ("skill", "1.0.0", 7,
        "5fdb97b312f8f188a609b136a85b1dd88841a0746e55c90ca40e999f6ec39339"),
    "retry-review-1.0.0": ("mcp", "1.0.0", 16,
        "d0a11a0edf185bb94be2474eff52ad5e34c127b642a80ed77b0bc0a5dfb47c68"),
    "retry-review-1.0.1": ("mcp", "1.0.1", 18,
        "55b40ef5f97d8478c5543c045276d0c6aa4fc6baabbaf8fdab5d823ce59d671c"),
    "skill-preflight-1.0.0": ("plugin", "1.0.0", 6,
        "23783ae53a72c32b07b970669dbb4971b1faf85b7601760273d034860643e17f"),
    "evidence-desk-1.0.0": ("plugin", "1.0.0", 8,
        "5b9c62e85856c11ed610e4a35610871b4561612066e9baf2bdc9d08275b3e817"),
    "settlement-1.0.0": ("plugin", "1.0.0", 8,
        "9510ff3237551cf2e913764569782e31c8cee9aacdec44f903638a9aab3ff9b3"),
}
HOSTS = {"refund": "settlement-1.0.0", "handover": "evidence-desk-1.0.0"}
LIMIT = 256 * 1024


def inventory():
    assets = []
    for slug, (kind, version, members, pin) in CATALOG.items():
        name = "runproof-" + slug.removesuffix("-" + version)
        filename = "runproof-" + slug + ".zip"
        assets.append({"id": name, "type": kind, "version": version, "members": members,
                       "zip": filename, "sha256": pin, "license": "Apache-2.0",
                       "source": filename[:-4] + "/" + name + "/"})
    return {"distinct_assets": len({item["id"] for item in assets}), "packages": len(assets), "files": assets}


def need(test, reason):
    if not test:
        raise ValueError(reason)


def unique(pairs):
    doc = dict(pairs)
    need(len(doc) == len(pairs), "DUPLICATE_KEY")
    return doc


def read(path, limit=LIMIT):
    need(path.is_file() and not path.is_symlink(), "FILE")
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    need(0 < len(raw) <= limit, "SIZE")
    return raw


def decode(raw):
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    need(type(doc) is dict, "OBJECT")
    return doc


def tool_input(data):
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    need(len(payload) <= LIMIT, "PAYLOAD_LIMIT")
    return payload


def execute(script, action, data):
    target = script.with_name(action + ".json")
    payload = tool_input(data)
    target.write_bytes(payload)
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TMP", "TEMP", "LANG") if k in os.environ}
    proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", script, action, target],
                          cwd=script.parent, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=12)
    need(target.read_bytes() == payload, "INPUT_CHANGED")
    need(proc.returncode in (0, 2, 3) and not proc.stderr, "TOOL_ERROR")
    result = decode(proc.stdout)
    need(result.get("writes_authorized") is False, "UNEXPECTED_AUTHORITY")
    if proc.returncode == 3:
        need(result.get("status") == "INVALID", "INVALID_RESPONSE")
    else:
        need(result.get("status") == "CHECKED" and result.get("review") is (proc.returncode == 2),
             "INVALID_RESPONSE")
    return result


def perform(script, mode, expected, observed):
    if mode == "refund":
        need(set(expected) <= {"requests", "orders"} and expected and set(observed) == {"receipts"}, "REFUND_TABLES")
        checks = {}
        for action, key in (("match", "requests"), ("limits", "orders")):
            checks[action] = (execute(script, action, {key: expected[key], **observed}) if key in expected
                              else {"status": "NOT_RUN", "missing": key})
        return checks
    need(set(expected) == {"references"} and set(observed) in ({"available"}, {"available", "received"}),
         "HANDOVER_TABLES")
    common = {"available": observed["available"], **expected}
    checks = {name: execute(script, name, common) for name in ("changes", "request")}
    if "received" in observed:
        checks["reconcile"] = execute(script, "reconcile", {**expected, **observed})
    return checks


def summarize(checks):
    errors = [name for name, row in checks.items() if row["status"] == "INVALID"]
    missing = [name for name, row in checks.items() if row["status"] == "NOT_RUN"]
    unresolved = [key for key, row in checks.items() if row.get("review") is True]
    # A receipt supplement supersedes the initial request list only. It never repairs omitted citations.
    reconcile = checks.get("reconcile")
    if reconcile and reconcile["status"] == "CHECKED" and "request" in unresolved:
        unresolved.remove("request")
    requests = (reconcile.get("remaining") if reconcile else checks.get("request", {}).get("requests"))
    review = bool(errors or missing or unresolved)
    return {"status": "INVALID" if errors else "INCOMPLETE" if missing else "CHECKED",
            "review": review, "writes_authorized": False, "invalid": errors, "not_run": missing,
            "unresolved": unresolved, "requests_now": requests if not errors else None,
            "checks": checks, "scope": "SUPPLIED_TABLES_ONLY"}


def checked_script(mode, archive):
    """Return only the known plugin entry point, from the exact ZIP bytes we checked."""
    slug = HOSTS[mode]
    _, version, _, pin = CATALOG[slug]
    package = read(archive, 1024 * 1024)
    # Pin bytes before reading any executable, even when the supplied ZIP has the right name.
    need(sha256(package).hexdigest() == pin, "UNRECOGNIZED_PACKAGE")
    root = "runproof-" + slug + "/runproof-" + slug.removesuffix("-" + version) + "/"
    with ZipFile(BytesIO(package)) as bundle:
        return bundle.read(root + "tools/checks.py")


def inspect(mode, archive, expected, observed):
    code = checked_script(mode, archive)
    _, version, _, pin = CATALOG[HOSTS[mode]]
    first, second = read(expected), read(observed)
    with TemporaryDirectory(prefix="RunProof joint ") as tmp:
        script = Path(tmp) / "checks.py"
        script.write_bytes(code)
        result = summarize(perform(script, mode, decode(first), decode(second)))
    return result | {"version": version, "package_sha256": pin, "expected_sha256": sha256(first).hexdigest(),
                     "observed_sha256": sha256(second).hexdigest()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    modes.add_parser("catalog")
    for name in HOSTS:
        parser = modes.add_parser(name)
        for field in ("archive", "expected", "observed"):
            parser.add_argument(field, type=Path)
    args = cli.parse_args()
    if args.mode == "catalog":
        print(json.dumps(inventory(), indent=2))
        return 0
    try:
        report = inspect(args.mode, args.archive, args.expected, args.observed)
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and str(exc).replace("_", "").isupper() else "BAD_INPUT"
        report = {"status": "INVALID", "reason": reason, "review": True, "writes_authorized": False}
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 3 if report["status"] == "INVALID" else 2 if report["review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
