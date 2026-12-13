"""Read only a stopped, unsealed interactive session. Never resume or certify it."""
import argparse
from hashlib import sha256
from pathlib import Path

from demo import openjiuwen_session as session
from demo.verify_refunds import BadTurn, ERRORS, FILES, _reason, _regular
from runtime.runproof_runtime.effectwitness import timeout_experiment as experiment
from runtime.runproof_runtime.effectwitness.competition_agent_session import append
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain, _scoped
from runtime.runproof_runtime.effectwitness.product_local_contracts import SESSION, canonical, strict


def _folders(root):
    experiment.require(not _plain(root / "manifest.json").exists(), "MANIFEST_PRESENT")
    turns = _plain(root / "turns")
    names = {p.name for p in turns.iterdir()}
    experiment.require(1 <= len(names) <= session.MAX_TURNS
                       and names == {f"{i:02d}" for i in range(1, len(names) + 1)}, "SESSION_TURNS")
    return [_plain(turns / name) for name in sorted(names)]


def _cell(folder, run_id, seen):
    path = _plain(folder / "events.jsonl")
    if not path.exists():
        return None
    raw = _regular(path)
    # A final, unterminated write is never evidence of closure.
    lines = raw.split(b"\n")[:-1]
    if not lines:
        return None
    order = experiment.EVENT_ORDER
    experiment.require(len(lines) <= len(order), "EVENT_COUNT")
    first = strict(lines[0])
    data = first["data"]
    cell = {key: data[key] for key in ("case", "policy", "session_id")}
    key = cell["session_id"]
    experiment.require(SESSION.fullmatch(key) and key not in seen, "DUPLICATE_OR_INVALID_SESSION")
    experiment.require((cell["case"], cell["policy"]) in experiment.cell_keys("openjiuwen")
                       and data["run_id"] == run_id, "CELL_BINDING")
    seen.add(key)
    chain = {"session_id": key, "events": []}
    for line, (kind, origin) in zip(lines, order):
        append(chain, kind, origin, strict(line)["data"])
        experiment.require(canonical(chain["events"][-1]) == line, "EVENT_CHAIN")
    if len(lines) < len(order):
        return None
    experiment.require(raw.endswith(b"\n"), "TRAILING_EVENT_DATA")
    return cell, sha256(raw).hexdigest()


def inspect(path, run_id):
    experiment.require(SESSION.fullmatch(run_id), "RUN_ID_FORMAT")
    root = _scoped(path, session.SCOPE, "rpf-463")
    folders = _folders(root)
    context = {"engine": "openjiuwen", "run_id": run_id, "source": experiment.runtime_source()}
    checked, seen, tail = [], set(), None
    for number, folder in enumerate(folders, 1):
        try:
            cell = _cell(folder, run_id, seen)
            if cell is None:
                experiment.require(number == len(folders), "UNCLOSED_BEFORE_LAST")
                tail = number
                break
            record, events_pin = cell
            experiment.require({p.name for p in folder.iterdir()} == FILES, "TURN_FILES")
            for name in FILES:
                _regular(folder / name)
            row = session.describe(experiment.verify_cell(folder, context, record))
            experiment.require(row["events_sha256"] == events_pin, "EVENT_CHAIN")
            checked.append(row | {"directory_number": number})
        except ERRORS as error:
            raise BadTurn(number, _reason(error)) from error
    experiment.require(_folders(root) == folders, "SESSION_CHANGED")
    return {"status": "INCOMPLETE", "run_id": run_id, "closed_records": len(checked),
            "unresolved_tail": tail, "checked": checked, "scope": "PRESENT_CLOSED_RECORDS_ONLY",
            "batch_verified": False, "issuer": "NOT_ESTABLISHED"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path, help="stopped session without a final manifest")
    parser.add_argument("--run-id", required=True, action="append", help="ID saved from SESSION_READY")
    args = parser.parse_args(argv)
    try:
        experiment.require(len(args.run_id) == 1, "RUN_ID_FORMAT")
        report = inspect(args.folder, args.run_id[0])
    except ERRORS as error:
        report = {"status": "REJECTED", "reason": _reason(error)}
        if isinstance(error, BadTurn):
            report["turn"] = error.turn
    print(canonical(report | {"action": "MANUAL_REVIEW_NO_REPLAY", "writes_authorized": False}).decode())
    return 2 if report["status"] == "INCOMPLETE" else 3


if __name__ == "__main__":
    raise SystemExit(main())
