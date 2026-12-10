"""Verify a saved Reference Agent investigation and prepare a local JiuwenSwarm entry."""
import argparse
import json
from pathlib import Path
import sys

from runtime.runproof_runtime.effectwitness.competition_agent_verify_file import witness_matches_session
from runtime.runproof_runtime.effectwitness.product_local_contracts import strict

from .saved_files import DEFAULT_SCOPE, PreparationError, prepare_entry, require_scope
from .saved_request import check_saved_artifact


ROOT = Path(__file__).resolve().parents[2]


def prepare(investigation, investigation_sha256, witness, witness_sha256, *, scope, save_entry=False):
    require_scope(scope)
    if (witness is None) != (witness_sha256 is None):
        raise PreparationError("WITNESS_AND_SHA256_REQUIRED")
    checked, report_raw = check_saved_artifact(investigation, investigation_sha256, investigation=True)
    if report_raw is None:
        raise PreparationError(checked["reason"])
    report = strict(report_raw)
    request = report["session"]["request_id"]
    files = {"investigation.json": report_raw}
    arguments = ["--request-id=" + request, "--investigation-sha256", investigation_sha256]
    if witness is not None:
        checked, witness_raw = check_saved_artifact(witness, witness_sha256, investigation=False)
        if witness_raw is None:
            raise PreparationError(checked["reason"])
        if not witness_matches_session(report, witness_raw):
            raise PreparationError("WITNESS_PAIR_MISMATCH")
        files["witness.json"] = witness_raw
        arguments.extend(("--witness-sha256", witness_sha256))
    return prepare_entry(ROOT, scope, "runproof-saved-request", arguments, files, save_entry=save_entry)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("investigation", type=Path, help="saved investigation JSON")
    parser.add_argument("--investigation-sha256", required=True, type=str.lower, help="trusted investigation SHA-256")
    parser.add_argument("--witness", type=Path, help="optional original Witness JSON")
    parser.add_argument("--witness-sha256", type=str.lower, help="trusted Witness SHA-256")
    parser.add_argument("--scope", default=DEFAULT_SCOPE, help="directory name under .local for the new entry")
    parser.add_argument("--save-entry", action="store_true", help="also write entry.json beside the verified evidence")
    args = parser.parse_args(argv)
    try:
        entry = prepare(args.investigation, args.investigation_sha256, args.witness, args.witness_sha256,
                        scope=args.scope, save_entry=args.save_entry)
    except (PreparationError, OSError) as error:
        reason = "MCP_PREPARATION_FAILED" if isinstance(error, OSError) else str(error)
        print(json.dumps({"status": "REJECTED", "reason": reason}), file=sys.stderr)
        return 3
    print(json.dumps(entry, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
