"""Compare explicit file choices for one custodian and delayed replies. No file transfers or model calls."""
from itertools import product
import json

from community.openjiuwen import evidence as desk, reply_evidence as sender


NAMES = ("state.json", "approval.bin")
ORIGINALS = (b'{"config":"A21","state":"green"}', b"approval for A21")
WRONG = (b'{"config":"A22","state":"green"}', b"approval for A22")
PINS = tuple(map(desk.digest, ORIGINALS))
OTHER = b"receipt for A21"
ROWS = [["snapshot", "config", [PINS[0]], [PINS[0]]],
        ["review", "config", [PINS[0]], [PINS[0]]],
        ["approval", "config", [PINS[1]], []],
        ["receipt", "operator", [desk.digest(OTHER)], [desk.digest(OTHER)]]]
NONEMPTY = ((0,), (1,), (0, 1))


def register(rows):
    raw = desk.encode({"references": rows})
    return desk.Register.load(raw, desk.digest(raw), [row[0] for row in rows])


def candidates(states, extra):
    offered = []
    for i, state in enumerate(states):
        if state == "missing":
            continue
        name = f"renamed-{i}" if state == "renamed" else NAMES[i]
        offered.append((name, WRONG[i] if state == "wrong" else ORIGINALS[i]))
    if extra:
        if offered:
            offered.append(("copy.dat", offered[0][1]))
        offered.append(("receipt.bin", OTHER))
    return offered


def choice_study():
    totals = {name: {"outside": 0, "missed": 0, "duplicate": 0, "files": 0}
              for name in ("everything", "expected_names", "by_request")}
    book = register(ROWS)
    granted = desk.Register.load(desk.encode({"references": ROWS}), book.sha256,
                                 ["snapshot", "review", "approval"])
    cases = available = 0
    states = ("missing", "same", "renamed", "wrong")
    for indices in NONEMPTY:
        report = desk.advance(book, [pin for i, pin in enumerate(PINS) if i not in indices])
        issued = next(x for x in desk.issued(report) if x["to"] == "config")
        req = desk.encode(report["requests"][issued["file"]])
        requested = desk.check_request(req, granted, "config", issued["reference"])
        wanted = {ORIGINALS[i] for i in indices}
        names = {NAMES[i] for i in indices}
        for a, b, extra in product(states, states, (False, True)):
            cases += 1
            offered = candidates((a, b), extra)
            held = [data for _, data in offered]
            expected = wanted.intersection(held)  # independent oracle, comparing the original byte strings
            available += len(expected)
            selected = sender.select(granted, requested, list(map(desk.digest, held)))
            replies = {"everything": held, "expected_names": [data for name, data in offered if name in names],
                       "by_request": [held[x["file"] - 1] for x in selected["selected"]]}
            for method, values in replies.items():
                sent = set(values)
                totals[method]["outside"] += int(bool(sent - wanted))
                totals[method]["missed"] += int(bool(expected - sent))
                totals[method]["duplicate"] += int(len(values) > len(sent))
                totals[method]["files"] += len(values)
    return {"cases": cases, "available_requested_files": available, **totals}


def arrival_study():
    # The operator's receipt can arrive while the configuration custodian is still working.
    book = register(ROWS)
    first = desk.advance(book, [])
    issued = next(x for x in desk.issued(first) if x["to"] == "config")
    order = first["requests"][issued["file"]]["sha256"]
    results = {"accepted": 0, "refused": 0, "wrongly_accepted": 0, "wrongly_refused": 0}
    for earlier in product((False, True), repeat=3):
        held = [data for data, present in zip((*ORIGINALS, OTHER), earlier) if present]
        current = desk.advance(book, list(map(desk.digest, held)), first) if held else first
        history = [first, current] if held else [first]
        for group in NONEMPTY:
            ready = not any(ORIGINALS[i] in held for i in group)
            positions = sorted(order.index(PINS[i]) + 1 for i in group)
            try:
                _, provided = desk.resolve_reply(desk.manifest(issued["reference"], positions), history)
            except ValueError as exc:
                if str(exc) != "NO_LONGER_REQUESTED":
                    raise
                results["refused"] += 1
                results["wrongly_refused"] += int(ready)
            else:
                if set(provided.values()) != {PINS[i] for i in group}:
                    raise ValueError("POSITION_MISMATCH")
                results["accepted"] += 1
                results["wrongly_accepted"] += int(not ready)
    return results


if __name__ == "__main__":
    print(json.dumps({"selection": choice_study(), "arrival": arrival_study(), "synthetic": True,
                      "sent": False, "provider_requests": 0, "writes_authorized": False}, indent=2))
