"""Prepare local evidence-desk input from a previously verified RunProof handover."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import sys

SIDES = ("before", "review")
MAX_BYTES = 16 * 1024 * 1024


def check(condition):
    if not condition:
        raise ValueError("invalid handover or inventory")


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def digest(pin):
    check(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin))
    return pin


def regular(path):
    info = path.lstat()
    check(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    check(not stat.S_ISLNK(info.st_mode))
    return info.st_mode


def read(path):
    check(stat.S_ISREG(regular(path)))
    with path.open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    check(len(raw) <= MAX_BYTES)
    return raw


def inventory(folder, needed):
    """Read a dedicated folder with at most one level of case directories."""
    pending = [folder]
    count = total = 0
    found = set()
    while pending:
        parent = pending.pop()
        check(stat.S_ISDIR(regular(parent)))
        for path in parent.iterdir():
            count += 1
            check(count <= 1024)
            if stat.S_ISDIR(regular(path)):
                check(parent == folder)
                pending.append(path)
                continue
            raw = read(path)
            total += len(raw)
            check(total <= 128 * 1024 * 1024)
            pin = sha256(raw).hexdigest()
            if pin in needed:
                found.add(pin)
    return sorted(found)


def references(report):
    check(report["schema"] == "runproof.session-readback-audit/v2")
    grade = report["grading"]
    check(grade["schema"] == "runproof.session-exam-result/v1")
    for key in ("exam_sha256", "suite_sha256"):
        check(digest(report[key]) == grade[key])
    slots = {}
    for case in grade["cases"]:
        for slot in case["slots"]:
            key = slot["id"]
            check(key not in slots and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,63}", key))
            slots[key] = (case["id"], digest(slot["record_sha256"]), slot["operation"])
    result = []
    for field, suffix in (("configs", "-ops"), ("refunds", "-order")):
        for row in report[field]:
            key = row["id"]
            check(row["operation"].endswith(suffix))
            check(slots.pop(key) == (row["case"], row["record_sha256"], row["operation"]))
            selected = {side: set() for side in SIDES}
            witnesses = row["witnesses"]
            check(type(witnesses) is dict and set(witnesses) <= set(SIDES))
            for side, pin in witnesses.items():
                if pin is not None:
                    selected[side].add(digest(pin))
            for item in row["observations"]:
                sides = item["selections"]
                check(type(sides) is list and sides and set(sides) <= witnesses.keys())
                for side in sides:
                    selected[side].add(digest(item["sha256"]))
            # Never turn a slot with no inventory into an all-clear.
            check(any(selected.values()))
            result.append([key, "unknown", *(sorted(selected[side]) for side in SIDES)])
    check(not slots and 0 < len(result) <= 1024)
    return result


def prepare(path, pin, folder, received=None):
    raw = read(path)
    check(sha256(raw).hexdigest() == digest(pin))
    rows = references(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    needed = {value for row in rows for group in row[2:] for value in group}
    data = dict(references=rows, available=inventory(folder, needed))
    if received is not None:
        data["received"] = inventory(received, needed)
    encoded = json.dumps(data, separators=(",", ":")).encode("ascii") + b"\n"
    check(len(encoded) <= 256 * 1024 and len(needed) <= 1024)
    return encoded


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path)
    parser.add_argument("sha256", help="trusted digest of the previously verified v2 report")
    parser.add_argument("folder", type=Path, help="dedicated inventory, one level of subdirectories allowed")
    parser.add_argument("--received", type=Path, help="separate supplement directory")
    args = parser.parse_args()
    try:
        result = prepare(args.report, args.sha256, args.folder, args.received)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        print("Invalid handover, digest or inventory. Check originals and folder limits.", file=sys.stderr)
        return 3
    sys.stdout.buffer.write(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
