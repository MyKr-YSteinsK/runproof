"""Six exports called events.jsonl. Only one can be retrieved. Try three independent runs."""
from pathlib import Path
import json
import sys

if __package__:
    from .. import lookup_evidence as lookup
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import lookup_evidence as lookup

desk = lookup.desk


def at_export():
    # In a real application the archive deposits these records as each file arrives.
    entries = []
    for slot in range(1, 7):
        content = desk.encode({"event": "saved", "order": slot}) + b"\n"
        entries.append([f"box-{slot}", desk.digest(content)])
        if slot == 4:
            retained = content
    index = desk.encode({"schema": lookup.SCHEMA, "entries": entries})
    wanted = desk.digest(retained)
    register = desk.encode({"references": [["events", "operator", [wanted], [wanted]]]})
    # Only for this synthetic exercise. Authenticate both pins separately in your own app.
    book = desk.Register.load(register, desk.digest(register), ["events"])
    return book, index, desk.digest(index), retained


def example():
    book, index, pin, original = at_export()
    pending = desk.advance(book, [])
    notice, = desk.issued(pending)
    request = desk.encode(pending["requests"][notice["file"]])
    scope = book, request, notice["to"], notice["reference"]
    results = []
    for mode in ("restricted", "replaced", "original"):
        allowed = [f"box-{n}" for n in range(1, 7) if mode != "restricted" or n != 4]
        store = {"box-4": b"another order" if mode == "replaced" else original}
        calls = []

        def fetch(position):
            desk.need(not calls, "READ_LIMIT")
            calls.append(position)
            return store[allowed[position - 1]]

        # This host keeps its ordered mapping fixed for the whole attempt.
        query = scope, index, pin, allowed
        preview = lookup.locate(*query)
        checked, payload = lookup.collect(*query, preview["selection_sha256"], fetch)
        after = pending
        if payload is not None:
            # The recipient knows the pending request, not the custodian's private index.
            manifest = desk.manifest(notice["reference"], [1])
            _, required = desk.resolve_reply(manifest, [pending])
            actual = desk.digest(payload)
            desk.need(required == {desk.original_name(1): actual}, "WRONG_ORIGINAL")
            after = desk.advance(book, [actual], pending)
        results.append({"case": mode, "status": checked["status"], "reason": checked["reason"],
                        "opened": calls, "missing": len(after["missing"]),
                        "writes_authorized": after["writes_authorized"]})
    return results


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
