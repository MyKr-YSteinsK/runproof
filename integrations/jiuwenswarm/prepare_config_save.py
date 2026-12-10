"""Verify a ConfigCenter handoff and prepare a local JiuwenSwarm entry."""
import argparse
import json
from pathlib import Path
import sys

from integrations.config_center.save_evidence import InvalidEvidence, recheck_additional_snapshot, recheck_handoff

from .config_save import read_pinned_handoff
from .saved_files import DEFAULT_SCOPE, PreparationError, prepare_entry, read_saved_file, require_scope


ROOT = Path(__file__).resolve().parents[2]


def prepare(handoff, intent, snapshot, handoff_sha256, *, scope, additional_snapshot=None,
            additional_snapshot_sha256=None, save_entry=False):
    require_scope(scope)
    if (additional_snapshot is None) != (additional_snapshot_sha256 is None):
        raise PreparationError("ADDITIONAL_SNAPSHOT_AND_SHA256_REQUIRED")
    raw_note, note = read_pinned_handoff(handoff, handoff_sha256)
    captured = {}

    def remember(path, maximum):
        raw = read_saved_file(path, maximum)
        captured[path] = raw
        return raw

    try:
        result, checked, bound_intent = recheck_handoff(note, intent, snapshot, read_bytes=remember)
    except OSError as error:
        raise InvalidEvidence("ORIGINAL_INTENT_UNAVAILABLE") from error
    if checked is None:
        raise InvalidEvidence(result["reason"])

    files = {"handoff.txt": raw_note, "intent.json": captured[intent]}
    if snapshot is not None:
        files["snapshot.json"] = captured[snapshot]
    arguments = ["--request-id=" + checked["requestNumber"], "--config-handoff-sha256", handoff_sha256]
    if additional_snapshot is not None:
        result, additional = recheck_additional_snapshot(bound_intent, checked["intentSha256"], additional_snapshot,
                                                         additional_snapshot_sha256, read_bytes=remember)
        if additional is None:
            raise InvalidEvidence(result["reason"])
        files["additional-snapshot.json"] = captured[additional_snapshot]
        arguments.extend(("--config-additional-snapshot-sha256", additional_snapshot_sha256))
    return prepare_entry(ROOT, scope, "runproof-config-save", arguments, files, save_entry=save_entry)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("handoff", type=Path, help="saved v1 handoff text")
    parser.add_argument("intent", type=Path, help="original intent JSON")
    parser.add_argument("--handoff-sha256", required=True, type=str.lower, help="SHA-256 from the trusted sender")
    parser.add_argument("--snapshot", type=Path, help="snapshot listed in the handoff")
    parser.add_argument("--additional-snapshot", type=Path, help="extra snapshot JSON for the same request")
    parser.add_argument("--additional-snapshot-sha256", type=str.lower, help="trusted SHA-256 of the extra snapshot")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="directory name under .local for the new entry")
    parser.add_argument("--save-entry", action="store_true", help="also write entry.json beside the verified evidence")
    args = parser.parse_args(argv)
    try:
        entry = prepare(args.handoff, args.intent, args.snapshot, args.handoff_sha256, scope=args.scope,
                        additional_snapshot=args.additional_snapshot, additional_snapshot_sha256=args.additional_snapshot_sha256,
                        save_entry=args.save_entry)
    except (InvalidEvidence, PreparationError, OSError) as error:
        reason = "MCP_PREPARATION_FAILED" if isinstance(error, OSError) else str(error)
        print(json.dumps({"status": "REJECTED", "reason": reason}), file=sys.stderr)
        return 3
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
