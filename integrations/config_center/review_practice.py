"""Rebuild the CHECKOUT-71 practice folders. Only the bundled synthetic inputs are used."""

import argparse
from base64 import b64decode
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from . import review_diff, save_followup
from .save_evidence import InvalidEvidence, Once, SUMMARY
from .save_handoff import parse_handoff


ROOT = Path(__file__).resolve().parents[2]
EXERCISE = "web/src/features/effectwitness/seriesPractice.json"
EXERCISE_SHA256 = "e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d"


def _digest(raw):
    return sha256(raw).hexdigest()


def _sample():
    # The complete package keeps the public exercise in source/, beside app/.
    source = ROOT.parent / "source" if (ROOT / "bundle-manifest.json").is_file() else ROOT
    raw = read_saved_file(source / EXERCISE, 64 * 1024)
    if _digest(raw) != EXERCISE_SHA256:
        raise InvalidEvidence("PRACTICE_DIGEST_MISMATCH")
    kit = json.loads(raw)
    row = next(r for r in kit["dossier"]["series"]["cases"] if r["request_id"] == "CHECKOUT-71")
    first, middle, last = (batch["evidence"] for batch in row["batches"])

    def member(pin):
        data = b64decode(kit["files"][pin], validate=True)
        if _digest(data) != pin:
            raise InvalidEvidence("PRACTICE_MEMBER_MISMATCH")
        return data

    # A new exercise order, not a chronology inferred from the three handoffs.
    common = {"handoff.txt": member(middle["handoffSha256"]), "intent.json": member(middle["intentSha256"])}
    return common, member(last["snapshotSha256"]), member(first["snapshotSha256"])


def rebuild():
    """Recompute both records and the ordinary report. Never copy a verdict from the exercise."""
    common, rolled, saved = _sample()
    note = parse_handoff(common["handoff.txt"])
    pin = _digest(common["handoff.txt"])
    files = {}

    def read(raw, maximum):
        # The pinned members are in memory. Keep the ordinary verifier's size bound.
        if len(raw) > maximum:
            raise InvalidEvidence("FILE_TOO_LARGE")
        return raw

    def group(side, steps):
        members = common.copy()
        inputs = []
        for slot, raw in enumerate(steps, 1):
            if raw not in members.values():
                members[f"follow-up-{slot}.json"] = raw
            inputs.append((raw, _digest(raw)))
        record = save_followup.review(note, common["intent.json"], None, inputs, read_bytes=read)
        members["record.json"] = save_followup._canonical(record)
        files.update({side + "/" + name: raw for name, raw in members.items()})
        return _digest(members["record.json"]), list(members.values())

    result = review_diff.compare(pin, group("A", [rolled, saved]), group("B", [saved, saved]), read_bytes=read)
    if "report" not in result:
        raise InvalidEvidence("PRACTICE_RECOMPUTATION_FAILED")
    files["difference.json"] = save_followup._canonical(result["report"])
    return result, files


def _layout(folder):
    require_received_directory(ROOT, folder)
    expected = {"A", "B", "difference.json"}
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name not in expected:
                raise InvalidEvidence("PRACTICE_EXTRA_MEMBER")
            expected.remove(entry.name)
    if expected:
        raise InvalidEvidence("PRACTICE_MISSING_MEMBER")
    report = (folder / "difference.json").lstat()
    groups = {side: save_followup._inventory(folder / side) for side in ("A", "B")}
    return groups, (report.st_dev, report.st_ino, report.st_size, report.st_mtime_ns)


def _check(folder, files):
    layout = _layout(folder)
    groups, _ = layout
    keys = {side + "/" + path.name for side, group in groups.items() for path in group}
    if keys | {"difference.json"} != files.keys():
        raise InvalidEvidence("PRACTICE_MEMBER_SET")
    for name, raw in files.items():
        if read_saved_file(folder / name, len(raw)) != raw:
            raise InvalidEvidence("PRACTICE_MISMATCH " + name)
    if _layout(folder) != layout:
        raise InvalidEvidence("RECEIVE_FOLDER_CHANGED")


def execute(path, verify):
    folder = Path(os.path.abspath(path))
    local = ROOT / ".local"
    if folder == local or not folder.is_relative_to(local):
        raise InvalidEvidence("PRACTICE_DIRECTORY_SCOPE")
    result, files = rebuild()
    if not verify:
        if folder.parent == local:
            local.mkdir(exist_ok=True)
        require_received_directory(ROOT, folder.parent, allow_local_root=True)
        try:
            folder.mkdir()
        except FileExistsError:
            raise InvalidEvidence("PRACTICE_ALREADY_EXISTS") from None
        for side in ("A", "B"):
            (folder / side).mkdir()
        for name, raw in files.items():
            save_followup._write_new(folder / name, raw)
    _check(folder, files)
    return result | {"reportAction": "MATCHED" if verify else "SAVED"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--run", type=Path, action=Once, help="create a new practice folder under .local")
    actions.add_argument("--verify", type=Path, action=Once, help="rebuild and check an existing practice folder read-only")
    parser.add_argument("--summary", choices=tuple(SUMMARY), action=Once)
    args = parser.parse_args(argv)
    try:
        result = execute(args.verify or args.run, args.verify is not None)
    except (OSError, ValueError) as error:
        reason = str(error) if isinstance(error, InvalidEvidence) else "PRACTICE_UNAVAILABLE"
        result = {"status": "REJECTED", "reason": reason}
    if args.summary:
        zh = args.summary == "zh-CN"
        if "report" in result:
            report = result["report"]
            context = ("合成练习。两组最后一份快照相同。B 的两份成功快照是同一副本。"
                       "SAVED 和 MATCHED 只指练习文件，未写入业务库。" if zh else
                       "Synthetic exercise. Both end on the same snapshot. B repeats one success. "
                       "SAVED and MATCHED refer to practice files only. No business writes.")
            print("CHECKOUT-71 · " + context, file=sys.stderr)
            print(("交接说明" if zh else "Handoff") + " · " + report["handoffSha256"], file=sys.stderr)
            for side, key in (("A", "before"), ("B", "after")):
                print(side + " · " + report[key]["recordSha256"], file=sys.stderr)
        review_diff._summary(result, args.summary, review_diff._Diagnostics())
    print(json.dumps(result, sort_keys=True))
    return {"CONSISTENT": 0, "NEEDS_REVIEW": 2, "REJECTED": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
