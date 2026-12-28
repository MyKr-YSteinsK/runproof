"""A tiny in-memory custodian and recipient. Run with Python -I -S -B. No Agent or account needed."""
import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .. import evidence as desk, pick_evidence
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import evidence as desk
    import pick_evidence


def exercise(book, pending, notes, position, fetch, *, require_unique=False):
    """One attempt from the same starting point. The host owns the callback and the allowed list."""
    issue, = desk.issued(pending)
    request = desk.encode(pending["requests"][issue["file"]])
    scope = book, request, issue["to"], issue["reference"]
    question = pick_evidence.offer(*scope, notes, require_unique=require_unique)
    # In an application, ask a person or a local chooser for the position. Keep this binding.
    choice = {"position": position, "question_sha256": desk.digest(desk.encode(question))}
    held = []

    def read_once(index):
        desk.need(not held, "READ_LIMIT")
        held.append(fetch(index))
        return held[0]

    decision = pick_evidence.pick(*scope, notes, choice, read_once, require_unique=require_unique)
    after = pending
    if decision["status"] == "MATCH":
        # The recipient independently checks the one requested item, not the candidate's position.
        manifest = desk.manifest(issue["reference"], [1])
        _, expected = desk.resolve_reply(manifest, [pending])
        actual = desk.digest(held[0])
        desk.need(expected == {desk.original_name(1): actual}, "WRONG_ORIGINAL")
        after = desk.advance(book, [actual], pending)
    result = {"position": decision["position"], "status": decision["status"], "reads": len(held),
              "missing": len(after["missing"]), "writes_authorized": after["writes_authorized"]}
    if require_unique:
        result.update(proposed_position=position, reason=decision.get("reason"))
    return result


def setup():
    original = b'{"name":"banner","version":5,"value":"green"}'
    pin = desk.digest(original)
    register = desk.encode({"references": [["snapshot", "config", [pin], [pin]]]})
    # Synthetic setup only. A real recipient must authenticate these inputs separately.
    book = desk.Register.load(register, desk.digest(register), ["snapshot"])
    pending = desk.advance(book, [])
    return book, pending, original


def example():
    book, pending, original = setup()
    notes = ["Before the save", "At the moment this save committed", "After the rollback"]
    candidates = [b'{"version":4}', original, b'{"version":6}']
    result = [exercise(book, pending, notes, n, lambda i: candidates[i - 1]) for n in (0, 1, 2)]
    result.append(exercise(book, pending, notes, 2, lambda i: b'{"version":5,"value":"red"}'))
    desk.need([(r["status"], r["missing"], r["reads"]) for r in result] == [
        ("SKIPPED", 1, 0), ("WRONG_FILE", 1, 1), ("MATCH", 0, 1), ("WRONG_FILE", 1, 1)], "EXAMPLE")
    return result


def same_notes():
    """Only the custodian knows where the original is, or that it is absent."""
    book, pending, original = setup()
    notes = ["Settings saved, version 5"] * 3
    issue, = desk.issued(pending)
    request = desk.encode(pending["requests"][issue["file"]])
    question = pick_evidence.offer(book, request, issue["to"], issue["reference"], notes)
    cases = []
    for hidden in range(4):
        # A different environment can also have a version 5. Do not hand the placement to a chooser.
        def fetch(index):
            return original if index == hidden else desk.encode({"version": 5, "other_environment": index})

        attempts = [exercise(book, pending, notes, n, fetch) for n in range(4)]
        desk.need([row["missing"] for row in attempts] ==
                  [int(n == 0 or n != hidden) for n in range(4)], "EXAMPLE")
        cases.append({"original_position": hidden, "attempts": attempts})
    return {"question_sha256": desk.digest(desk.encode(question)), "descriptions": notes,
            "cases": cases, "provider_requests": 0, "writes_authorized": False}


def guarded():
    """Keep the same proposed position. Change the description, then the bytes behind it."""
    book, pending, original = setup()
    notes = ["Snapshot at commit", "Snapshot at commit", "Snapshot after rollback"]
    updated = ["Snapshot before commit", *notes[1:]]
    calls = []

    def open_second(index):
        calls.append(index)
        desk.need(index == 2, "WRONG_CANDIDATE")
        return original

    blocked = exercise(book, pending, notes, 2, open_second, require_unique=True)
    desk.need(not calls and blocked["reason"] == "DUPLICATE_DESCRIPTION", "EXAMPLE")
    accepted = exercise(book, pending, updated, 2, open_second, require_unique=True)
    swapped = exercise(book, pending, updated, 2, lambda i: b'{"version":4}', require_unique=True)
    desk.need(calls == [2] and accepted["missing"] == 0 and swapped["missing"] == 1, "EXAMPLE")
    return {"same_claim": blocked, "distinct_claim": accepted, "substitution": swapped, "provider_requests": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--same-notes", action="store_const", dest="run", const=same_notes,
                      help="try identical labels and four file placements")
    mode.add_argument("--require-unique-description", action="store_const", dest="run", const=guarded,
                      help="block duplicate claims, clarify, then substitute a file")
    parser.set_defaults(run=example)
    print(json.dumps(parser.parse_args().run(), indent=2))
