"""Compare an artifact or a stopped Reference Agent ledger with explicit local Git commits."""

import argparse
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
import subprocess
import sys

from .competition_agent_archive import read_bound_session
from .competition_agent_investigation import SCHEMA as INVESTIGATION_SCHEMA
from .competition_agent_session import SCHEMA as WITNESS_SCHEMA, SOURCES
from .product_local_contracts import REQUEST, SESSION, strict
from .product_local_verify import MAX_WITNESS


EFFECTWITNESS = "runtime/runproof_runtime/effectwitness"
# Base filenames from product_local_contracts.source_identity(). Keep the verifier's
# fingerprinted files intact and resolve these paths only in the candidate Git tree.
SOURCE_PATHS = {
    name: f"{EFFECTWITNESS}/{name}"
    for name in (
        "product_local_contracts.py", "product_local_ports.py", "product_local_session.py",
        "product_local_gateway.py", "product_local_verify.py", "effect_oracle.py", "ops_oracle.py",
        *SOURCES,
    )
} | {"models.py": "runtime/runproof_runtime/models.py"}

SEARCH_HINTS = {
    "en-US": {
        "NO_MATCH": (
            "None of the supplied commits matched. Try more local candidates or ask the sender for "
            "the full original commit SHA or the exact source package from the handoff record."
        ),
        "INCOMPLETE": (
            "Some candidates could not be compared. Check the matches and unavailable lists. "
            "If the required version is still missing, obtain its Git objects or ask the sender for the matching source package."
        ),
    },
    "zh-CN": {
        "NO_MATCH": "本批候选均未匹配。可扩大本地候选范围，或请原交接人提供交接记录中的完整原提交 SHA 或对应源码包。",
        "INCOMPLETE": "部分候选无法比较。请查看匹配和不可用列表。如仍缺所需版本，请取得对应 Git 对象或向原交接人索取对应源码包。",
    },
}

LEDGER_HINTS = {
    "en-US": {
        "LEDGER_UNREADABLE": "Keep the original directory and confirm that the ledger and its identity records are readable.",
        "OWNER_ID_MISMATCH": "Use the original data directory named in the request handoff.",
        "SESSION_NOT_FOUND": "Confirm the original request or session ID before trying the lookup again.",
        "SQLITE_WAL_UNSUPPORTED": "Keep the ledger and its SQLite sidecar files for separate review.",
    },
    "zh-CN": {
        "LEDGER_UNREADABLE": "请保全原目录，确认账本和目录身份文件是否可读。",
        "OWNER_ID_MISMATCH": "请按原请求交接说明选择原数据目录。",
        "SESSION_NOT_FOUND": "请核对原请求或会话编号后再查找。",
        "SQLITE_WAL_UNSUPPORTED": "请一并保全账本和 SQLite 附属文件，供单独核对。",
    },
}


class CandidateUnavailable(ValueError):
    """The candidate cannot be compared using the available local Git objects."""


def declared_source(path):
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_WITNESS + 1)
    except OSError as error:
        raise ValueError("ARTIFACT_UNREADABLE") from error
    return artifact_source(raw)


def artifact_source(raw):
    if len(raw) > MAX_WITNESS:
        raise ValueError("ARTIFACT_SIZE")
    try:
        artifact = strict(raw)
    except (ValueError, RecursionError) as error:
        raise ValueError("INVALID_ARTIFACT") from error
    if not isinstance(artifact, dict) or artifact.get("schema") not in (WITNESS_SCHEMA, INVESTIGATION_SCHEMA):
        raise ValueError("UNSUPPORTED_SCHEMA")
    session = artifact.get("session")
    source = session.get("source") if isinstance(session, dict) else None
    return checked_source(source)


def checked_source(source):
    if not isinstance(source, dict) or source.keys() != SOURCE_PATHS.keys():
        raise ValueError("INVALID_SOURCE_LAYOUT")
    if any(not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value) for value in source.values()):
        raise ValueError("INVALID_SOURCE_FINGERPRINT")
    return source


def valid_commit(sha):
    return re.fullmatch(r"[0-9a-fA-F]{40}", sha) is not None


def git_read(unavailable, *args, cwd=None):
    try:
        result = subprocess.run(
            ["git", "--no-lazy-fetch", "--no-replace-objects", "--no-optional-locks", "--literal-pathspecs", *args],
            cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
        )
    except OSError as error:
        raise CandidateUnavailable("GIT_UNAVAILABLE") from error
    if result.returncode:
        raise CandidateUnavailable(unavailable)
    return result.stdout


def commit_source(sha):
    kind = git_read("COMMIT_UNAVAILABLE", "cat-file", "-t", sha)
    if kind.strip() != b"commit":
        raise CandidateUnavailable("UNSUPPORTED_OBJECT_TYPE")

    tree = git_read("TREE_UNAVAILABLE", "ls-tree", "-rz", "--full-tree", sha, "--", *SOURCE_PATHS.values())
    paths = {path.encode("ascii"): name for name, path in SOURCE_PATHS.items()}
    entries = tree.split(b"\0")[:-1]
    if len(entries) != len(paths):
        raise CandidateUnavailable("UNSUPPORTED_SOURCE_LAYOUT")
    blobs = {}
    for entry in entries:
        metadata, _, path = entry.partition(b"\t")
        mode, kind, oid = metadata.split()
        if path not in paths or kind != b"blob" or mode not in (b"100644", b"100755"):
            raise CandidateUnavailable("UNSUPPORTED_SOURCE_LAYOUT")
        blobs[path] = oid.decode("ascii")
    if blobs.keys() != paths.keys():
        raise CandidateUnavailable("UNSUPPORTED_SOURCE_LAYOUT")

    source = {}
    for path, name in paths.items():
        raw = git_read("BLOB_UNAVAILABLE", "cat-file", "blob", blobs[path])
        source[name] = sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    return source


def runtime_archive(sha):
    repo = git_read("SOURCE_EXPORT_FAILED", "rev-parse", "--show-toplevel").decode("utf-8").rstrip("\r\n")
    return git_read("SOURCE_EXPORT_FAILED", "archive", "--format=zip", sha, "--",
                    "runtime/__init__.py", "runtime/runproof_runtime", cwd=repo)


def print_hint(hint):
    if isinstance(sys.stderr, TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8")
    print(hint, file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", metavar="FILE_OR_SHA",
                        help="artifact followed by candidate SHAs, or only candidate SHAs with --owner")
    parser.add_argument("--owner", type=Path, action="append", default=[])
    selector = parser.add_mutually_exclusive_group()
    selector.add_argument("--request", action="append")
    selector.add_argument("--session", action="append")
    parser.add_argument("--expected-owner-id", action="append", default=[])
    parser.add_argument("--summary", choices=tuple(SEARCH_HINTS),
                        help="show guidance for an unsuccessful or incomplete search on stderr")
    args = parser.parse_intermixed_args(argv)
    if not args.owner and len(args.inputs) < 2:
        parser.error("an artifact and at least one candidate are required without --owner")
    candidates = args.inputs if args.owner else args.inputs[1:]
    result = {"kind": "SOURCE_MATCH_ONLY"}
    try:
        if any(not valid_commit(sha) for sha in candidates):
            raise ValueError("INVALID_CANDIDATE_SHA")
        if args.owner:
            field, values, pattern = ("request", args.request, REQUEST) if args.request is not None else (
                "id", args.session, SESSION)
            expected = args.expected_owner_id
            if (len(args.owner) != 1 or not values or len(values) != 1 or not pattern.fullmatch(values[0])
                    or len(expected) > 1 or (expected and not SESSION.fullmatch(expected[0]))):
                raise ValueError("INVALID_ARGUMENTS")
            _, record = read_bound_session(args.owner[0], field, values[0], expected[0] if expected else None)
            declared = checked_source(record["source"])
            result["session"] = {key: record[key] for key in ("owner_id", "request_id", "session_id")}
        else:
            if args.request is not None or args.session is not None or args.expected_owner_id:
                raise ValueError("INVALID_ARGUMENTS")
            declared = declared_source(Path(args.inputs[0]))
    except ValueError as error:
        reason = str(error)
        print(json.dumps(result | {"status": "INVALID_INPUT", "reason": reason}))
        if args.owner and args.summary and (hint := LEDGER_HINTS[args.summary].get(reason)):
            print_hint(hint)
        return 3

    matches, non_matches, unavailable = [], [], []
    for sha in dict.fromkeys(value.lower() for value in candidates):
        try:
            actual = commit_source(sha)
        except CandidateUnavailable as error:
            unavailable.append({"sha": sha, "reason": str(error)})
            continue
        differences = sorted(name for name in declared if declared[name] != actual[name])
        if differences:
            non_matches.append({"sha": sha, "different_files": differences})
        else:
            matches.append(sha)

    if unavailable:
        status, exit_code = "INCOMPLETE", 4
    elif not matches:
        status, exit_code = "NO_MATCH", 1
    else:
        status, exit_code = ("MULTIPLE_MATCHES" if len(matches) > 1 else "MATCH"), 0
    print(json.dumps(result | {"status": status, "matches": matches,
                              "non_matches": non_matches, "unavailable": unavailable}))
    if args.summary and (hint := SEARCH_HINTS[args.summary].get(status)):
        print_hint(hint)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
