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


def exercise(book, pending, notes, position, fetch, *, require_unique=False, reviewer=None, cite=False):
    """One attempt from the same starting point. The host owns the callback and the allowed list."""
    issue, = desk.issued(pending)
    request = desk.encode(pending["requests"][issue["file"]])
    scope = book, request, issue["to"], issue["reference"]
    policy = {"require_unique": require_unique, "require_review": reviewer is not None, "cite": cite}
    question = pick_evidence.offer(*scope, notes, **policy)
    # In an application, ask a person or a local chooser for the position. Keep this binding.
    choice = {"position": position, "question_sha256": desk.digest(desk.encode(question))}
    held = []

    def read_once(index):
        desk.need(not held, "READ_LIMIT")
        held.append(fetch(index))
        return held[0]

    # The second reader sees the same question but no proposal, local paths or expected file digest.
    review = reviewer(question) if reviewer is not None else None
    decision = pick_evidence.pick(*scope, notes, choice, read_once, review=review, **policy)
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
    if reviewer is not None:
        result.update(proposed_position=position, reason=decision["review"]["reason"])
        if cite:
            result["citations"] = decision["citations"]
    elif require_unique:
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


def reviewed():
    """Try two similar claims, a clarification, a disagreement, a substitution and a shared error."""
    book, pending, original = setup()
    common = "Every setting as saved"
    notes = ["Complete snapshot at commit", common, "Only the changed lines"]
    clarified = [notes[0], "Every setting before the save", notes[2]]

    def evaluate(question, *, mistake=False):
        # Scripted stand-in. A reviewer must return a bound answer for the question they saw.
        a, b, c = question["candidates"]
        items = [{"finding": "fits", "quote": a},
                 {"finding": "fits" if b == common and not mistake else "other_time", "quote": b},
                 {"finding": "derivative", "quote": c}]
        return {"question_sha256": desk.digest(desk.encode(question)), "items": items}

    def first(i):
        desk.need(i == 1, "UNEXPECTED_READ")
        return original

    def wrong(i):
        desk.need(i == 1, "UNEXPECTED_READ")
        return b'{"version":4}'

    result = {
        "two_claims": exercise(book, pending, notes, 1, first, reviewer=evaluate),
        "clarified": exercise(book, pending, clarified, 1, first, reviewer=evaluate),
        "disagree": exercise(book, pending, clarified, 2, first, reviewer=evaluate),
        "substitution": exercise(book, pending, clarified, 1, wrong, reviewer=evaluate),
        "shared_error": exercise(book, pending, notes, 1, wrong, reviewer=lambda q: evaluate(q, mistake=True))
    }
    desk.need([(r["reason"], r["status"], r["reads"], r["missing"]) for r in result.values()] == [
        ("COMPETING_CLAIMS", "SKIPPED", 0, 1), ("ONE_SUPPORTED", "MATCH", 1, 0),
        ("DISAGREEMENT", "SKIPPED", 0, 1), ("ONE_SUPPORTED", "WRONG_FILE", 1, 1),
        ("ONE_SUPPORTED", "WRONG_FILE", 1, 1)], "EXAMPLE")
    return {**result, "provider_requests": 0}


def cited():
    """The source can be real even when the reason for choosing it is wrong."""
    book, pending, original = setup()
    notes = ["Snapshot as committed | Stored by the editor",
             "Stored by the reviewer | Full snapshot before the save"]
    calls = []

    def once(i):
        calls.append(i)
        return original

    def read(question, second):
        return {"question_sha256": desk.digest(desk.encode(question)),
                "items": [{"finding": "fits", "source": "A1"},
                          {"finding": "other_time", "source": second}]}

    def try_it(second):
        return exercise(book, pending, notes, 1, once, cite=True, reviewer=lambda q: read(q, second))

    try:
        try_it("A2")
    except ValueError as exc:
        desk.need(str(exc) == "REVIEW_SOURCE" and not calls, "EXPECTED_WRONG_SOURCE")
    else:
        raise ValueError("ACCEPTED_OTHER_FILE")
    # Separate runs. Both addresses exist, but only B2 says when the snapshot was taken.
    ok, weak = try_it("B2"), try_it("B1")
    desk.need(calls == [1, 1] and ok["status"] == weak["status"] == "MATCH", "EXAMPLE")
    return {"another_note": {"reads": 0, "reason": "REVIEW_SOURCE"}, "time_evidence": ok,
            "right_file_unsupported_reason": weak, "provider_requests": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--same-notes", action="store_const", dest="run", const=same_notes,
                      help="try identical labels and four file placements")
    mode.add_argument("--require-unique-description", action="store_const", dest="run", const=guarded,
                      help="block duplicate claims, clarify, then substitute a file")
    mode.add_argument("--require-review", action="store_const", dest="run", const=reviewed,
                      help="require an independent reading of every description before opening one file")
    mode.add_argument("--cite", action="store_const", dest="run", const=cited,
                      help="compare a wrong note, a real reason and an irrelevant passage")
    parser.set_defaults(run=example)
    print(json.dumps(parser.parse_args().run(), indent=2))
