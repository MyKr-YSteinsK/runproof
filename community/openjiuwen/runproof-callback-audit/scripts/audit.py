# SPDX-License-Identifier: Apache-2.0
"""Offline callback audit. Output record positions only, never a retry decision."""
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys

TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
LIMIT = 1024 * 1024


def audit(data):
    if len(data) > LIMIT:
        raise ValueError
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["source", "event", "payload", "receipt"]:
        raise ValueError
    groups = defaultdict(list)
    owners = defaultdict(set)
    for index, row in enumerate(rows, 1):
        if index > 4096 or len(row) != 4:
            raise ValueError
        source, event, payload, receipt = row
        if not all(TOKEN.fullmatch(v) for v in row[:3]) or (receipt != "?" and not TOKEN.fullmatch(receipt)):
            raise ValueError
        groups[source, event].append((index, payload, receipt))
        if receipt != "?":
            owners[source, receipt].add(event)
    if not groups:
        raise ValueError

    findings = []
    for (source, _), entries in groups.items():
        receipts = {r for _, _, r in entries if r != "?"}
        flags = []
        if len(receipts) > 1:
            flags.append("MULTIPLE_RECEIPTS")
        if any(len(owners[source, r]) > 1 for r in receipts):
            flags.append("REUSED_RECEIPT")
        if len({p for _, p, _ in entries}) > 1:
            flags.append("PAYLOAD_CHANGED")
        if any(r == "?" for _, _, r in entries):
            flags.append("UNKNOWN")
        findings.append({
            "rows": [i for i, _, _ in entries],
            "delivery": "REDELIVERY" if len(entries) > 1 else "SINGLE",
            "distinct_receipts": len(receipts),
            "flags": flags,
        })
    return {
        "status": "CHECKED", "sha256": hashlib.sha256(data).hexdigest(),
        "review_events": sum(bool(item["flags"]) for item in findings),
        "events": findings, "writes_authorized": False,
    }


def main(args):
    try:
        if len(args) != 1:
            raise ValueError
        path = Path(args[0])
        if path.is_symlink() or not path.is_file():
            raise ValueError
        with path.open("rb") as stream:
            report = audit(stream.read(LIMIT + 1))
    except (OSError, ValueError, csv.Error):
        print(json.dumps({"status": "INVALID", "writes_authorized": False,
                          "check": "local CSV, header, row length, aliases and size limits"}))
        return 3
    print(json.dumps(report, separators=(",", ":")))
    return 2 if report["review_events"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
