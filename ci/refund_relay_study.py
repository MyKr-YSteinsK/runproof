"""Compare three delivery choices against the same event bytes from one verified refund case."""
from collections import Counter
from pathlib import Path
import subprocess

from community.openjiuwen import evidence, reply_evidence, review_refunds as io
from demo import refund_relay_files as files, verify_refunds
from integrations.openjiuwen.inquiry import refund_relay
from integrations.openjiuwen.inquiry.sources import canonical, need, strict


def offers(originals, target):
    # Place the correct file at each position once. A rotation is not a new refund.
    for i in range(len(originals)):
        yield "available", originals[i:] + originals[:i]
    yield "absent", [item for item in originals if item != target]
    yield "withheld", []


def compare(start, originals, target):
    need(len(originals) in (3, 6) and originals.count(target) == 1
         and len(set(originals)) == len(originals), "ORIGINALS")
    need(start.result["missing"] == ["events"] and len(start.files) == 1, "EXPECTED_TICKET")
    book = evidence.Register.load(start.origin.register(), start.book.sha256, ["events"])
    issued, = evidence.issued(start.current)
    raw = evidence.encode(start.current["requests"][issued["file"]])
    approved = evidence.check_request(raw, book, "operator", issued["reference"])
    need(approved == [evidence.digest(target)], "EVENT_REGISTRATION")
    results = {method: Counter() for method in ("all", "first", "requested")}
    rows = []
    for availability, candidates in offers(originals, target):
        selected = reply_evidence.select(book, approved, [evidence.digest(f) for f in candidates])
        chosen = [candidates[r["file"] - 1] for r in selected["selected"]]
        expected = [target] if target in candidates else []
        need(chosen == expected, "SELECTION")
        methods = {}
        for name, items in (("all", candidates), ("first", candidates[:1]), ("requested", chosen)):
            reply = evidence.manifest(issued["reference"], [1]) if name == "requested" and items else None
            checked = start.extend(items, parcel=reply) if items else start
            found = target in items
            unrelated = [f for f in items if f != target]
            need(checked.result["complete"] == found and len(checked.result["excluded"]) == len(unrelated)
                 and checked.result["check"] == start.result["check"]
                 and (found or not checked.result["inquiry"]), "UNEXPECTED_RESULT")
            measure = {"files": len(items), "bytes": sum(map(len, items)), "other_files": len(unrelated),
                       "other_bytes": sum(map(len, unrelated)), "complete": int(found),
                       "review": int(checked.result["review"])}
            results[name].update(measure)
            methods[name] = measure
        rows.append({"availability": availability, "offered": len(candidates), "selected": selected["selected"],
                     "results": methods})
    return {"decision": start.result["check"]["selected"]["decision"], "cells": len(originals),
            "metadata_bytes": {"register": len(start.origin.register()), "request": len(raw),
                               "reference": len(issued["reference"].encode("ascii")),
                               "positive_reply": len(evidence.manifest(issued["reference"], [1]))},
            "rows": rows, "totals": results, "metric": "event_file_bytes_only", "sent": False,
            "refund_attempts": 0, "provider_requests": 0, "writes_authorized": False}


def run(folder, pin):
    pair = folder, pin
    initial = files.case_files(pair)
    start = refund_relay.adopt(files.from_case(pair, "missing"))
    # Use the verified suite, never a candidate path supplied by a study report.
    need(files.case_files(pair) == initial, "CASE_CHANGED")
    case = strict(files.pinned(pair, "case.json"))
    names = [cell["cell"] for cell in case["cells"]]
    expected = [cell["events_sha256"] for cell in case["cells"]]
    originals = [files.read(folder / "source/run/cells" / n / "events.jsonl") for n in names]
    need([evidence.digest(item) for item in originals] == expected, "CELL_ORIGINALS")
    report = compare(start, originals, originals[case["turn"] - 1])
    need(files.case_files(pair) == initial, "CASE_CHANGED")
    return {"case_sha256": pin, "cell": case["cell"], **report}


def main():
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("case", type=Path)
    parser.add_argument("sha256")
    args = parser.parse_args()
    try:
        summary = run(args.case, args.sha256)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError):
        print('{"status":"CHECK_CASE_AND_ORIGINALS","writes_authorized":false}')
        return 3
    print(canonical(summary).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
