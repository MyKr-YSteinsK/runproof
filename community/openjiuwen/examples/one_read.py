"""A tiny in-memory custodian and recipient. Run with Python -I -S -B. No Agent or account needed."""
import json
from pathlib import Path
import sys

if __package__:
    from .. import evidence as desk, pick_evidence
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import evidence as desk
    import pick_evidence


def exercise(book, pending, notes, position, fetch):
    """One attempt from the same starting point. The host owns the callback and the allowed list."""
    issue, = desk.issued(pending)
    request = desk.encode(pending["requests"][issue["file"]])
    scope = book, request, issue["to"], issue["reference"]
    question = pick_evidence.offer(*scope, notes)
    # In an application, ask a person or a local chooser for the position. Keep this binding.
    choice = {"position": position, "question_sha256": desk.digest(desk.encode(question))}
    held = []

    def read_once(index):
        desk.need(not held, "READ_LIMIT")
        held.append(fetch(index))
        return held[0]

    decision = pick_evidence.pick(*scope, notes, choice, read_once)
    after = pending
    if decision["status"] == "MATCH":
        # The recipient independently checks the one requested item, not the candidate's position.
        manifest = desk.manifest(issue["reference"], [1])
        _, expected = desk.resolve_reply(manifest, [pending])
        actual = desk.digest(held[0])
        desk.need(expected == {desk.original_name(1): actual}, "WRONG_ORIGINAL")
        after = desk.advance(book, [actual], pending)
    return {"position": position, "status": decision["status"], "reads": len(held),
            "missing": len(after["missing"]), "writes_authorized": after["writes_authorized"]}


def example():
    original = b'{"name":"banner","version":5,"value":"green"}'
    pin = desk.digest(original)
    register = desk.encode({"references": [["snapshot", "config", [pin], [pin]]]})
    # Synthetic setup only. A real recipient must authenticate these inputs separately.
    book = desk.Register.load(register, desk.digest(register), ["snapshot"])
    pending = desk.advance(book, [])
    notes = ["Before the save", "At the moment this save committed", "After the rollback"]
    candidates = [b'{"version":4}', original, b'{"version":6}']
    result = [exercise(book, pending, notes, n, lambda i: candidates[i - 1]) for n in (0, 1, 2)]
    result.append(exercise(book, pending, notes, 2, lambda i: b'{"version":5,"value":"red"}'))
    desk.need([(r["status"], r["missing"], r["reads"]) for r in result] == [
        ("SKIPPED", 1, 0), ("WRONG_FILE", 1, 1), ("MATCH", 0, 1), ("WRONG_FILE", 1, 1)], "EXAMPLE")
    return result


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
