"""Choose a single permitted question about an in-memory configuration snapshot. Offline."""
import json
from pathlib import Path
import sys
from uuid import uuid4

if __package__:
    from . import ask_first as demo
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ask_first as demo

desk = demo.desk


def exercise(book, pending, original, field, response, *, replace=False):
    notice, = desk.issued(pending)
    request = desk.encode(pending["requests"][notice["file"]])
    scope = book, request, notice["to"], notice["reference"]
    shelf = {"session": uuid4().hex, "fields": ["environment", "period"], "limit": 2,
             "rows": [["east", "am"], ["east", "pm"], ["west", "am"], ["west", "am"]]}
    # A human limits what may be asked. In a real service, authenticate the respondent
    # and persist the one-use allowance separately. The digest is not a credential.
    context = desk.digest(desk.encode({"choice": field, "review": uuid4().hex}))
    projected = demo.ask_evidence.one_question(shelf, field, context)
    seen = []

    def respond(step):
        desk.need(not seen and step["field"] == field, "WRONG_QUESTION")
        seen.append(step["field"])
        if response in ("refused", "unavailable"):
            return demo.clarify.reply(step, response)
        return demo.clarify.reply(step, "value", response)

    def fetch(position):
        desk.need(seen == [field] and position == 2, "WRONG_POSITION")
        return b'{"unrelated":true}' if replace else original

    result, raw = demo.ask_evidence.resolve(scope, ["snapshot.json"] * 4, projected, respond, fetch,
                                            chooser=demo.worker)
    decision = result["selection"]
    # A separately held register checks the actual bytes again.
    received = pending if raw is None else desk.advance(book, [desk.digest(raw)], pending)
    desk.need(received["complete"] == (decision["status"] == "MATCH"), "RECIPIENT")
    return {"allowed": field, "asked": seen, "answer": response if seen else None,
            "reads": decision["reads"], "status": decision["status"], "missing": len(received["missing"]),
            "writes_authorized": False}


def example():
    with desk.ledger.verified_batch():
        args = demo.one_read.setup()
        results = [exercise(*args, "period", "pm"), exercise(*args, "period", "am"),
                   exercise(*args, "environment", None), exercise(*args, None, None),
                   exercise(*args, "period", "refused"), exercise(*args, "period", "unavailable"),
                   exercise(*args, "period", "pm", replace=True)]
    desk.need([r["status"] for r in results] == ["MATCH"] + ["SKIPPED"] * 5 + ["WRONG_FILE"], "EXAMPLE")
    return results


if __name__ == "__main__":
    print(json.dumps(example(), indent=2))
