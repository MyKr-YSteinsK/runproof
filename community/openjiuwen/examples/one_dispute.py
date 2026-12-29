"""A synthetic filing clerk and a recipient. Try python -I -S -B examples/one_dispute.py."""
import json
from pathlib import Path
import secrets
import sys

if __package__:
    from .. import check_dispute as guard
    from . import one_read
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import check_dispute as guard
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import one_read

desk = guard.desk


def example():
    book, pending, original = one_read.setup()
    letter, = desk.issued(pending)
    request = desk.encode(pending["requests"][letter["file"]])
    scope = book, request, letter["to"], letter["reference"]
    notes = ["Before the save | Snapshot of this configuration", "Stored at commit | The original settings"]
    # Independent scripted answers to the same two notes. Neither reader sees the other's answer.
    reviews = {}
    for method, items in [
        ("quote", [{"finding": "other_time", "quote": "Before the save"},
                   {"finding": "fits", "quote": "Stored at commit"}]),
        ("source", [{"finding": "fits", "source": "A2"}, {"finding": "fits", "source": "B1"}]),
    ]:
        offer = guard.pick.offer(*scope, notes, require_review=True, cite=method == "source")
        reviews[method] = {"question_sha256": guard.pin(offer), "items": items}

    results = []
    for source, stamp, file in (("register", "before", original), ("register", "commit", original),
                                ("copied", None, original), ("missing", None, original),
                                ("refused", None, original), ("register", "before", b"different file")):
        grant = {"session": secrets.token_hex(32), "allow": [
            {"position": 1, "field": "moment", "target": "commit", "exclude": ["before", "after"]}]}
        menu = guard.prepare(scope, notes, reviews, grant)
        proposal = {"binding": menu["binding"], "position": 2}
        seen = []

        def lookup(query):
            # In a real integration, read one authorized entry from a separate, authenticated record here.
            desk.need(not seen and query["candidate"] == 1 and query["field"] == "moment", "WRONG_FACT")
            seen.append("A.moment")
            return {"question_sha256": query["question_sha256"], "source": source, "value": stamp}

        def fetch(pos):
            desk.need(seen == ["A.moment"] and pos == 2, "WRONG_FILE_REQUEST")
            seen.append("B")
            return file

        report, raw = guard.resolve(scope, notes, reviews, grant, proposal, lookup, fetch)
        after = pending if raw is None else desk.advance(book, [desk.digest(raw)], pending)
        choice = report["selection"]
        desk.need(after["complete"] == (choice["status"] == "MATCH"), "RECIPIENT")
        results.append(dict(source=source, value=stamp, inspected=seen, status=choice["status"],
                            reads=choice["reads"], missing=len(after["missing"]), writes_authorized=False))
    desk.need([r["reads"] for r in results] == [1, 0, 0, 0, 0, 1] and
              [r["missing"] for r in results] == [0, 1, 1, 1, 1, 1], "EXAMPLE")
    return results


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
