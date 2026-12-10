"""Check that the two previously verified competition archives match one source."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile


FORMATS = {
    "review": ("review-manifest.json", "runproof-competition-review/v1"),
    "web": ("bundle-manifest.json", "runproof-competition-complete/v1"),
}


def package_identity(kind, path, expected_sha256):
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("PACKAGE_SHA256_FORMAT")
    try:
        with path.open("rb") as raw:
            size = raw.seek(0, 2)
            raw.seek(0)
            actual = file_digest(raw, "sha256").hexdigest()
            if actual != expected_sha256:
                raise ValueError("PACKAGE_SHA256_MISMATCH")
            raw.seek(0)
            with ZipFile(raw) as archive:
                name, schema = FORMATS[kind]
                members = [member for member in archive.infolist() if member.filename == name]
                if len(members) != 1 or members[0].file_size > 4 * 1024 * 1024:
                    raise ValueError("PACKAGE_MANIFEST")
                manifest = json.loads(archive.read(members[0]))
    except OSError:
        raise ValueError("PACKAGE_UNREADABLE") from None
    except (BadZipFile, UnicodeError, json.JSONDecodeError, NotImplementedError, RuntimeError):
        raise ValueError("PACKAGE_MANIFEST") from None
    if not isinstance(manifest, dict) or manifest.get("schema") != schema:
        raise ValueError("PACKAGE_MANIFEST")
    source = manifest.get("source_commit")
    if not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{40}", source):
        raise ValueError("PACKAGE_SOURCE_FORMAT")
    return {"source_commit": source, "sha256": actual, "bytes": size}


def check_candidate(source, review, web):
    if not re.fullmatch(r"[a-f0-9]{40}", source):
        return {"status": "REJECTED", "reason": "CANDIDATE_SOURCE_FORMAT"}
    identities = {}
    for kind, (path, pin) in (("review", review), ("web", web)):
        try:
            identities[kind] = package_identity(kind, path, pin)
        except ValueError as error:
            return {"status": "REJECTED", "reason": str(error), "artifact": kind}
    result = {"expected_source": source, **identities}
    if any(identity["source_commit"] != source for identity in identities.values()):
        return result | {"status": "REJECTED", "reason": "CANDIDATE_SOURCE_MISMATCH"}
    return result | {"status": "CANDIDATE_PACKAGE_IDENTITIES_MATCHED"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", required=True, help="full Git SHA of the selected candidate")
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--review-sha256", required=True)
    parser.add_argument("--web", required=True, type=Path)
    parser.add_argument("--web-sha256", required=True)
    args = parser.parse_args(argv)
    result = check_candidate(args.source, (args.review, args.review_sha256), (args.web, args.web_sha256))
    print(json.dumps(result, sort_keys=True))
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
