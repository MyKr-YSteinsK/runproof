"""Check the source and file identities of a local competition candidate."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile


FORMATS = {
    "review": ("review-manifest.json", "runproof-competition-review/v1"),
    "web": ("bundle-manifest.json", "runproof-competition-complete/v1"),
}
SOURCE_SHA = re.compile(r"[a-f0-9]{40}")
FILE_SHA = re.compile(r"[a-f0-9]{64}")
MATERIAL_NAMES = (
    "RunProof-EffectWitness-Demo.mp4",
    "RunProof-EffectWitness-Defense.pptx",
    "RunProof-EffectWitness-Technical-Guide.md",
)
RECEIPT_LIMIT = 64 * 1024


def package_identity(kind, path, expected_sha256, *, require_refund_report=False):
    if not FILE_SHA.fullmatch(expected_sha256):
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
    if not isinstance(source, str) or not SOURCE_SHA.fullmatch(source):
        raise ValueError("PACKAGE_SOURCE_FORMAT")
    identity = {"source_commit": source, "sha256": actual, "bytes": size}
    if require_refund_report:
        report = manifest.get("refund_report_sha256")
        if not isinstance(report, str) or not FILE_SHA.fullmatch(report):
            raise ValueError("PACKAGE_REFUND_REPORT_FORMAT")
        identity["refund_report_sha256"] = report
    return identity


def read_materials_receipt(path, pin):
    if not FILE_SHA.fullmatch(pin):
        raise ValueError("MATERIAL_RECEIPT_SHA256_FORMAT")
    try:
        with path.open("rb") as receipt:
            raw = receipt.read(RECEIPT_LIMIT + 1)
    except OSError:
        raise ValueError("MATERIAL_RECEIPT_UNREADABLE") from None
    if len(raw) > RECEIPT_LIMIT:
        raise ValueError("MATERIAL_RECEIPT_TOO_LARGE")
    if sha256(raw).hexdigest() != pin:
        raise ValueError("MATERIAL_RECEIPT_SHA256_MISMATCH")
    try:
        data = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise ValueError("MATERIAL_RECEIPT_FORMAT") from None
    if not isinstance(data, dict):
        raise ValueError("MATERIAL_RECEIPT_FORMAT")
    source, report, files = data.get("checkout"), data.get("report_sha256"), data.get("materials")
    if (not isinstance(source, str) or not SOURCE_SHA.fullmatch(source)
            or not isinstance(report, str) or not FILE_SHA.fullmatch(report)
            or not isinstance(files, dict) or set(files) != set(MATERIAL_NAMES)):
        raise ValueError("MATERIAL_RECEIPT_FORMAT")
    return {"source_commit": source, "refund_report_sha256": report, "receipt_sha256": pin, "files": files}


def check_material_files(path, identity):
    for name in MATERIAL_NAMES:
        expected = identity["files"][name]
        if (not isinstance(expected, dict) or set(expected) != {"sha256", "bytes"}
                or type(expected["bytes"]) is not int or expected["bytes"] < 1
                or not isinstance(expected["sha256"], str) or not FILE_SHA.fullmatch(expected["sha256"])):
            return {"status": "REJECTED", "reason": "MATERIAL_FILE_RECORD_FORMAT", "artifact": name}
        try:
            with path.with_name(name).open("rb") as raw:
                size = raw.seek(0, 2)
                raw.seek(0)
                if size != expected["bytes"] or file_digest(raw, "sha256").hexdigest() != expected["sha256"]:
                    return {"status": "REJECTED", "reason": "MATERIAL_FILE_IDENTITY_MISMATCH", "artifact": name}
        except FileNotFoundError:
            return {"status": "REJECTED", "reason": "MATERIAL_FILE_MISSING", "artifact": name}
        except OSError:
            return {"status": "REJECTED", "reason": "MATERIAL_FILE_UNREADABLE", "artifact": name}
    return None


def check_candidate(source, review, web, *, materials=None):
    if not SOURCE_SHA.fullmatch(source):
        return {"status": "REJECTED", "reason": "CANDIDATE_SOURCE_FORMAT"}
    identities = {}
    for kind, (path, pin) in (("review", review), ("web", web)):
        try:
            identities[kind] = package_identity(
                kind, path, pin, require_refund_report=kind == "review" and materials is not None,
            )
        except ValueError as error:
            return {"status": "REJECTED", "reason": str(error), "artifact": kind}
    result = {"expected_source": source, **identities}
    if any(identity["source_commit"] != source for identity in identities.values()):
        return result | {"status": "REJECTED", "reason": "CANDIDATE_SOURCE_MISMATCH"}
    if materials is None:
        return result | {"status": "CANDIDATE_PACKAGE_IDENTITIES_MATCHED"}

    path, pin = materials
    try:
        material_identity = read_materials_receipt(path, pin)
    except ValueError as error:
        return result | {"status": "REJECTED", "reason": str(error), "artifact": "materials_receipt"}
    failure = check_material_files(path, material_identity)
    if failure:
        return result | failure
    result["materials"] = material_identity
    mismatches = [field for field in ("source_commit", "refund_report_sha256")
                  if material_identity[field] != identities["review"][field]]
    if mismatches:
        return result | {"status": "REJECTED", "reason": "CANDIDATE_MATERIALS_MISMATCH", "mismatches": mismatches}
    return result | {"status": "CANDIDATE_MATERIAL_IDENTITIES_MATCHED"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--source", required=True, help="full Git SHA of the selected candidate")
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--review-sha256", required=True)
    parser.add_argument("--web", required=True, type=Path)
    parser.add_argument("--web-sha256", required=True)
    parser.add_argument("--materials-receipt", type=Path, help="materials.json beside the three preserved attachments")
    parser.add_argument("--materials-receipt-sha256", help="trusted SHA-256 of that receipt")
    args = parser.parse_args(argv)
    if (args.materials_receipt is None) != (args.materials_receipt_sha256 is None):
        parser.error("--materials-receipt and --materials-receipt-sha256 must be supplied together")
    materials = (args.materials_receipt, args.materials_receipt_sha256) if args.materials_receipt is not None else None
    result = check_candidate(args.source, (args.review, args.review_sha256), (args.web, args.web_sha256),
                             materials=materials)
    print(json.dumps(result, sort_keys=True))
    return 3 if result["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
