"""Verify a saved Agent Witness or investigation report with the matching source."""
import argparse
import json
from pathlib import Path
import re

from .competition_agent_verify import verify
from .product_local_verify import MAX_WITNESS


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--expected-sha256")
    args = parser.parse_args(argv)

    try:
        with args.artifact.open("rb") as stream:
            raw = stream.read(MAX_WITNESS + 1)
    except OSError:
        print(json.dumps({"status": "INVALID_INPUT", "reason": "ARTIFACT_UNREADABLE"}))
        return 3

    try:
        result = verify(raw, args.expected_sha256)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, OSError, RecursionError) as error:
        # Keep the original verifier's public reasons for files that could be read.
        reason = str(error) if isinstance(error, ValueError) else ""
        if not re.fullmatch(r"[A-Z][A-Z_0-9]{2,63}", reason):
            reason = "INVALID_ARTIFACT"
        print(json.dumps({"status": "REJECTED", "reason": reason}))
        return 3
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
