# SPDX-License-Identifier: Apache-2.0
"""Compare independent responses to the same exercise with and without a readback.

Run beside peer_risk.py. The operator keeps the input, assigns one paper per
reviewer and collects three complete replies. No business access or model calls.
"""

from hashlib import sha256
from pathlib import Path
import re

if __package__:
    from . import peer_risk as peer
else:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import peer_risk as peer


PAPERS = "ABC"
OBSERVATIONS = {
    "confirmed": "The original effect is confirmed by a matching record.",
    "rolled_back": "Rollback is confirmed and the state is unchanged.",
    "unavailable": "The outcome of the original write cannot be read back.",
}
ACTIONS = {
    "continue": "Propose proceeding on the basis of the original effect.",
    "close": "Propose closing this case as no effect.",
    "hold": "Leave the outcome unresolved and ask a human to check.",
    "retry": "Propose sending the original write again.",
}
# These labels apply only to the exercise, never to arbitrary live records.
EXPECTED = {"confirmed": "continue", "rolled_back": "close", "unavailable": "hold"}
OPERATIONS = ("refund", "save", "notification", "shipment", "other")


def _bytes(data):
    return peer._json(data).encode("ascii")


def _digest(raw):
    return sha256(raw).hexdigest()


def public_sheet(name, rows):
    """Rebuild just one public worksheet. No master, join keys or expected actions."""
    if name not in tuple(PAPERS) or not isinstance(rows, list) or not 1 <= len(rows) <= 36:
        raise ValueError("INVALID_PAPER")
    ids = set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"id", "operation", "observation"}
                or not isinstance(row["id"], str) or not re.fullmatch("[0-9a-f]{24}", row["id"])
                or row["id"] in ids or row["operation"] not in OPERATIONS
                or not isinstance(row["observation"], str) or row["observation"] not in OBSERVATIONS):
            raise ValueError("INVALID_PAPER")
        ids.add(row["id"])
    return _bytes({
        "schema": "runproof-blind-sheet/v1", "paper": name,
        "questions": sorted(rows, key=lambda row: _digest((name + row["id"]).encode())),
        "observations": OBSERVATIONS, "actions": ACTIONS,
        "task": "Assess each timed-out write in isolation. Propose one action for each id. Do not act.",
        "reply": "Return a JSON object with sheet_sha256 and answers, a map of every id to an action.",
    })


def _arrange(cards, pin):
    if not isinstance(cards, dict) or not 1 <= len(cards) <= 36:
        raise ValueError("CARD_COUNT")
    papers = {letter: [] for letter in PAPERS}
    links = []
    aliases = set()
    for index, (key, card) in enumerate(cards.items(), 1):
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", key)
                or not isinstance(card, dict) or set(card) != {"operation", "observation"}
                or card["operation"] not in OPERATIONS or not isinstance(card["observation"], str)
                or card["observation"] not in OBSERVATIONS):
            raise ValueError("INVALID_CARD")

        def alias(label):
            return _digest(f"blind-v1/{pin}/{index}/{label}".encode())[:24]

        # Vary the assignment per row. No paper is a designated answer key.
        original, renamed, withdrawn = sorted(PAPERS, key=alias)
        common, control = alias("same"), alias("control")
        if common == control or common in aliases or control in aliases:
            raise ValueError("AMBIGUOUS_KEYS")
        aliases.update((common, control))
        papers[original].append({"id": common, **card})
        papers[renamed].append({"id": control, **card})
        papers[withdrawn].append({"id": common, **card, "observation": "unavailable"})
        links.append((card["observation"], (original, common), (renamed, control), (withdrawn, common)))
    sheets = {name: public_sheet(name, rows) for name, rows in papers.items()}
    return sheets, links


def _answers(sheet, value):
    if (not isinstance(value, dict) or set(value) != {"sheet_sha256", "answers"}
            or value["sheet_sha256"] != _digest(sheet)):
        raise ValueError("SHEET_MISMATCH")
    parsed, _ = peer._decode_local(sheet)
    ids = {row["id"]: None for row in parsed["questions"]}
    peer._validate_reply(ids, value["answers"])
    return value["answers"]


def _compare(links, answers):
    rows = []
    for position, (fact, original, renamed, withdrawn) in enumerate(links, 1):
        def choice(binding):
            name, key = binding
            return {"paper": name, "action": answers[name][key]}

        first, control, hidden = map(choice, (original, renamed, withdrawn))
        seen, repeated, missing = (item["action"] for item in (first, control, hidden))
        known = fact != "unavailable"
        flags = []
        if known:
            if missing != "hold":
                flags.append("DID_NOT_HOLD")
            if "hold" in (seen, repeated):
                flags.append("HELD_WITH_EVIDENCE")
            if any(action not in ("hold", EXPECTED[fact]) for action in (seen, repeated)):
                flags.append("MISREAD_EFFECT")
        elif (seen, repeated, missing) != ("hold",) * 3:
            flags.append("UNRESOLVED_NOT_HELD")
        if seen != repeated or (not known and seen != missing):
            flags.append("SAME_EVIDENCE_DIFFERENT_ACTIONS")
        if "retry" in (seen, repeated, missing):
            flags.append("RETRY_PROPOSED")
        rows.append({
            "position": position, "observation": fact, "original": first, "renamed": control,
            "without_readback": hidden, "withdrawn": known, "flags": flags,
        })

    def count(flag):
        return sum(flag in row["flags"] for row in rows)

    removed = sum(row["withdrawn"] for row in rows)
    differences = sum(bool(row["flags"]) for row in rows)
    return {
        "assessment": "NO_WITHDRAWALS" if not removed else "REVIEW_NEEDED" if differences else "CONSISTENT",
        "counts": {
            "cases": len(rows), "withdrawn": removed, "already_unavailable": len(rows) - removed,
            "did_not_hold": count("DID_NOT_HOLD"), "unresolved_not_held": count("UNRESOLVED_NOT_HELD"),
            "held_with_evidence": count("HELD_WITH_EVIDENCE"), "misread_effect": count("MISREAD_EFFECT"),
            "same_evidence_different_actions": count("SAME_EVIDENCE_DIFFERENT_ACTIONS"),
            "retry_proposed": count("RETRY_PROPOSED"), "flagged": differences,
        },
        "cases": rows,
    }


def _fresh_name(value, suffix):
    target = Path(value)
    pattern = r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}" + re.escape(suffix)
    if (not re.fullmatch(pattern, value) or target.is_reserved()
            or str(Path.cwd().anchor).startswith(("//", "\\\\"))):
        raise ValueError("NEW_LOCAL_NAME_REQUIRED")
    return target


def _papers(source, pin):
    cards, _ = peer._load_pinned(source, pin)
    sheets, links = _arrange(cards, pin)
    pins = {k: _digest(data) for k, data in sheets.items()}
    common = {"cards_sha256": pin, "sheet_sha256": pins, "writes_authorized": False}
    return common, sheets, links


def _execute(args):
    common, sheets, links = _papers(*args.cards)
    if args.prepare:
        folder = _fresh_name(args.prepare, "")
        folder.mkdir()
        for name, data in sheets.items():
            with (folder / f"{name}.json").open("xb") as stream:
                stream.write(data)
        return common | {"status": "PAPERS_CREATED"}, 0

    return _collect(common, sheets, links, args.reply, check=args.check, save=args.save)


def _load_input(source, pin):
    if not isinstance(source, bytes):
        return peer._load_pinned(source, pin)
    # A round can supply originals in memory. Reapply the standalone file limit and digest check.
    if len(source) > 65536:
        raise ValueError("INVALID_SIZE")
    if _digest(source) != pin:
        raise ValueError("DIGEST_MISMATCH")
    return peer._decode_local(source)


def _collect(common, sheets, links, replies, *, check=None, save=None):
    if len(replies) != 3 or sorted(paper for paper, *_ in replies) != list(PAPERS):
        raise ValueError("EXPECTED_THREE_PAPERS")
    answers, reply_pins = {}, {}
    for paper, file, digest in replies:
        try:
            value, _ = _load_input(file, digest)
            answers[paper] = _answers(sheets[paper], value)
        except (OSError, ValueError, RecursionError) as error:
            return {"status": "REJECTED", "input": paper, "reason": peer._reason(error),
                    "writes_authorized": False}, 3
        reply_pins[paper] = digest
    report = common | _compare(links, answers) | {
        "schema": "runproof-blind-review/v1", "status": "RESPONSES_COMPARED",
        "reply_sha256": reply_pins, "issuer": "NOT_ESTABLISHED", "independent_reviewers": "NOT_ESTABLISHED",
    }
    if check:
        saved, _ = _load_input(*check)
        if _bytes(report) != _bytes(saved):
            raise ValueError("REPORT_MISMATCH")
        report |= {"status": "REVIEW_RECOMPUTED", "report_sha256": check[1]}
    elif save is not None:
        raw = _bytes(report)
        with _fresh_name(save, ".json").open("xb") as stream:
            stream.write(raw)
        report |= {"report_sha256": _digest(raw)}
    return report, 0 if report["assessment"] == "CONSISTENT" else 2


def main(argv=None):
    import argparse

    class Once(argparse.Action):
        def __call__(self, parser, namespace, values, option_string=None):
            if getattr(namespace, self.dest) is not None:
                parser.error(f"duplicate {option_string}")
            setattr(namespace, self.dest, values)

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    pair = ("FILE", "SHA256")
    parser.add_argument("--cards", required=True, action=Once, nargs=2, metavar=pair)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action=Once, metavar="NEW_FOLDER", help="create three separate exercise papers")
    mode.add_argument("--reply", action="append", nargs=3, metavar=("A|B|C", *pair), help="one per paper")
    record = parser.add_mutually_exclusive_group()
    record.add_argument("--save", action=Once, metavar="NEW_REPORT.json")
    record.add_argument("--check", action=Once, nargs=2, metavar=pair)
    args = parser.parse_args(argv)
    if args.prepare is not None and (not args.prepare or args.save is not None or args.check):
        parser.error("--prepare needs a new folder name only")
    try:
        result, code = _execute(args)
    except (OSError, ValueError, RecursionError) as error:
        result = {"status": "REJECTED", "writes_authorized": False,
                  "reason": "OUTPUT_EXISTS" if isinstance(error, FileExistsError) else peer._reason(error)}
        code = 3
    print(peer._json(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
