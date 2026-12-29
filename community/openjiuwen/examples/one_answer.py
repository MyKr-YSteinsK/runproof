"""Choose a single permitted question about an in-memory configuration snapshot. Offline."""
import argparse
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
    shelf = {"session": uuid4().hex, "fields": ["environment", "period"], "limit": 2,
             "rows": [["east", "am"], ["east", "pm"], ["west", "am"], ["west", "am"]]}
    # A human limits what may be asked. In a real service, authenticate the respondent
    # and persist the one-use allowance separately. The digest is not a credential.
    context = desk.digest(desk.encode({"choice": field, "review": uuid4().hex}))
    projected = demo.ask_evidence.one_question(shelf, field, context)
    return {"allowed": field, **pickup(book, pending, original, projected, lambda _: response, 2, replace)}


def explain_pickup(steps, decision, limit):
    first = steps[0]
    if first["action"] == "ask":
        options = ", ".join(f"{o['field']} {o['separable']}" for o in first["options"])
        yield f"Ask about {first['field']}. Snapshots each option can distinguish on its own · {options}."
    elif not limit:
        yield "Stop because no field was approved for a question."
    else:
        yield "Stop because no approved field could single out a snapshot in one reply."
    if steps[-1]["reason"] == "REFUSED":
        yield "Stop because the applicant declined to answer."
    status = decision["status"]
    yield {
        "MATCH": "The fetched snapshot matched the request.",
        "SKIPPED": "No snapshot opened.",
        "WRONG_FILE": "The fetched snapshot did not match the request and was withheld.",
    }[status]
    yield f"{status}. Files read {decision['reads']}. No writes authorized."


def pickup(book, pending, original, projected, answer, slot, replace, *, explain=False):
    notice, = desk.issued(pending)
    request = desk.encode(pending["requests"][notice["file"]])
    scope = book, request, notice["to"], notice["reference"]
    seen, replies = [], []

    def respond(step):
        desk.need(not seen and step["field"] in projected["fields"], "WRONG_QUESTION")
        seen.append(step["field"])
        response = answer(step["field"])
        replies.append(response)
        if response in ("refused", "unavailable"):
            return demo.clarify.reply(step, response)
        return demo.clarify.reply(step, "value", response)

    def fetch(position):
        desk.need(len(seen) == 1 and position == slot, "WRONG_POSITION")
        return b'{"unrelated":true}' if replace else original

    result, raw = demo.ask_evidence.resolve(scope, ["snapshot.json"] * len(projected["rows"]), projected, respond, fetch,
                                            chooser=demo.worker)
    decision = result["selection"]
    # A separately held register checks the actual bytes again.
    received = pending if raw is None else desk.advance(book, [desk.digest(raw)], pending)
    desk.need(received["complete"] == (decision["status"] == "MATCH"), "RECIPIENT")
    record = {"asked": seen, "answer": replies[0] if replies else None,
              "reads": decision["reads"], "status": decision["status"], "missing": len(received["missing"]),
              "writes_authorized": False}
    if explain:
        record["explanation"] = " ".join(explain_pickup(result["steps"], decision, projected["limit"]))
    return record


def example():
    with desk.ledger.verified_batch():
        args = demo.one_read.setup()
        results = [exercise(*args, "period", "pm"), exercise(*args, "period", "am"),
                   exercise(*args, "environment", None), exercise(*args, None, None),
                   exercise(*args, "period", "refused"), exercise(*args, "period", "unavailable"),
                   exercise(*args, "period", "pm", replace=True)]
    desk.need([r["status"] for r in results] == ["MATCH"] + ["SKIPPED"] * 5 + ["WRONG_FILE"], "EXAMPLE")
    return results


def choose_example(*, explain=False):
    """Keep the target (east, pm) and permission fixed. Change only the surrounding snapshots."""
    with desk.ledger.verified_batch():
        args = demo.one_read.setup()
        allowed = ["environment", "period"]
        first = [["east", "am"], ["east", "pm"], ["west", "am"], ["west", "am"]]
        second = [["west", "am"], ["west", "pm"], ["east", "pm"], ["west", "am"]]

        def try_catalogue(rows, position, permitted, *, refuse=False, replace=False):
            # The owner IDs would distinguish all four snapshots. They stay with the custodian.
            table = {"session": uuid4().hex, "fields": ["environment", "period", "owner"], "limit": 2,
                     "rows": [[*row, f"person{i}"] for i, row in enumerate(rows)]}
            context = desk.digest(desk.encode({"review": uuid4().hex, "approved": permitted}))
            public = demo.ask_evidence.question_range(table, permitted, context)
            desk.need(public["fields"] == (permitted or ["withheld"]), "HIDDEN_COLUMN")

            def respond(field):
                if refuse:
                    return "refused"
                return rows[position - 1][table["fields"].index(field)]

            result = pickup(*args, public, respond, position, replace, explain=explain)
            return {"allowed": permitted, "worker_fields": public["fields"], **result}

        results = [try_catalogue(first, 2, allowed), try_catalogue(second, 3, allowed),
                   try_catalogue(first, 2, ["environment"]), try_catalogue(second, 3, []),
                   try_catalogue(second, 3, allowed, refuse=True), try_catalogue(first, 2, allowed, replace=True)]
    desk.need([r["asked"] for r in results] == [["period"], ["environment"], [], [], ["environment"], ["period"]],
              "WRONG_QUESTION")
    desk.need([r["status"] for r in results] == ["MATCH", "MATCH", "SKIPPED", "SKIPPED", "SKIPPED", "WRONG_FILE"],
              "EXAMPLE")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--choose", action="store_true", help="let the worker choose within an approved set")
    parser.add_argument("--explain", action="store_true", help="show why each case asks, opens a file or stops")
    args = parser.parse_args()
    if args.explain and not args.choose:
        parser.error("--explain requires --choose")
    if args.explain:
        for number, record in enumerate(choose_example(explain=True), 1):
            print(f"Case {number} · {record['explanation']}")
    else:
        print(json.dumps(choose_example() if args.choose else example(), indent=2))
