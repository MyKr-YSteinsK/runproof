"""Create four offline session handoffs with synthetic Reference Agent executions."""

import argparse
from hashlib import sha256
import json
import sqlite3
from uuid import uuid4

from runtime.runproof_runtime.effectwitness import product_local_session
from runtime.runproof_runtime.effectwitness.competition_agent import MODE
from runtime.runproof_runtime.effectwitness.competition_agent_session import AgentProduct
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

from .review_sessions import compare_folder, review
from .session_scope import from_ledgers


def _capture(root, *, single=False):
    owners, originals = [], {}
    for label in ("a" if single else "abcd"):
        owner = root / "ledgers" / label
        AgentProduct.initialize(owner)
        with AgentProduct(owner).open() as writer:
            record = writer.create({"mode": MODE, "request_id": f"practice-{label}"})
        if record["status"] != "COMPLETED" or record["provider_reservations"] != 0:
            raise ValueError("PRACTICE_SESSION_FAILED")
        owners.append((owner, record["owner_id"]))
        with AgentProduct(owner).open(readonly=True) as reader:
            session, witness = reader.lookup("id", record["session_id"])
            originals[f"{label}-witness.json"] = witness
            originals[f"{label}-report.json"] = canonical(reader.investigate(session))

    # Two byte encodings of ONE observation. No extra readback or independent issuer.
    originals["a-export.json"] = originals["a-report.json"] + b"\n"
    return originals, canonical(from_ledgers(owners)) + b"\n"


def _save(folder, name, data):
    path = product_local_session.safe_path(folder / name)
    with path.open("xb") as stream:
        stream.write(data)
    return path, sha256(data).hexdigest()


def _list(files, selection):
    reports, witnesses = [], []
    for name in sorted(selection):
        (witnesses if name.endswith("-witness.json") else reports).append(files[name])
    return canonical(review(reports, witnesses)) + b"\n"


def capture(*, single=False):
    root = product_local_session.safe_path(product_local_session.ROOT / f"practice-{uuid4().hex}")
    root.mkdir(parents=True)
    originals, scope = _capture(root, single=single)
    return root, originals, scope


def generate():
    root, originals, scope = capture()
    all_files = set(originals)
    three = all_files - {"d-witness.json", "d-report.json"}
    extra = {"a-export.json"}
    cases = {}
    for name, before, after in (
        ("full", three, all_files),
        ("lost", all_files, all_files - extra),
        ("absent", three - {"c-report.json", "c-witness.json"}, three),
        ("both", three, three - extra),
    ):
        folder = product_local_session.safe_path(root / name)
        folder.mkdir()
        files = {key: _save(folder, key, originals[key]) for key in sorted(before | after)}
        pins = []
        for role, data in (("before", _list(files, before)), ("review", _list(files, after)), ("scope", scope)):
            _, pin = _save(folder, role + ".json", data)
            pins.append(f"{role}={pin}")
        line = " ".join(pins)
        result = compare_folder(folder, line)
        if (result["manual_count"] or len(result["removed"]) != int("a-export.json" not in after)
                or result["coverage"]["missing_both"] != int("d-report.json" not in after)):
            raise ValueError("PRACTICE_COMPARISON_FAILED")
        cases[name] = line
    return root, cases


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="Print the directory and exercise fingerprints as JSON.")
    args = parser.parse_args(argv)
    try:
        root, cases = generate()
    except (OSError, sqlite3.Error, ValueError):
        print(json.dumps({"status": "REJECTED", "reason": "PRACTICE_GENERATION_FAILED"}))
        return 3
    if args.json:
        print(json.dumps({"directory": str(root), "pins": cases}))
    else:
        print("Synthetic practice only / 合成练习 · Provider 0")
        print(root)
        for name, line in cases.items():
            print(f"\n{name}\n{line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
