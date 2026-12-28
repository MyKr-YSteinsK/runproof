"""A synthetic disclosure protocol. Only the issuer knows the record number and the contents."""
from itertools import combinations

from community.openjiuwen import ask_evidence, clarify
from .sources import canonical, digest, fields, need

REPORT = "runproof-clarification-trial/v1"
CONDITIONS = ("available", "refused", "unavailable", "conflict", "identical", "substituted", "interactive")
COLUMNS = ("channel", "station", "batch")
# Synthetic filing codes, independent of transaction status. These are not fields extracted by an agent.
SIX = (("web", "a", "am"), ("web", "a", "pm"), ("web", "a", "eve"),
       ("shop", "a", "am"), ("shop", "b", "am"), ("shop", "c", "am"))
THREE = (SIX[0], SIX[1], SIX[3])


def layout(count, condition, rotation):
    need(count in (3, 6) and condition in CONDITIONS, "SCENARIO")
    need(type(rotation) is int and 0 <= rotation < count, "ROTATION")
    cards = THREE if count == 3 else SIX
    if condition == "identical":
        cards = (cards[0],) * count
    # Position -> source index. The private map is never sent to the planner.
    order = [(i + rotation) % count for i in range(count)]
    return [list(cards[i]) for i in order], order


def fixed(rows, limit):
    """Best fixed questions with the same budget. An ideal respondent answers from one listed row."""
    candidates = []
    for indexes in combinations(range(len(COLUMNS)), limit):
        keys = [tuple(row[i] for i in indexes) for row in rows]
        candidates.append({"fields": [COLUMNS[i] for i in indexes], "separable": sum(keys.count(k) == 1 for k in keys)})
    return max(candidates, key=lambda x: x["separable"])


def contrasts(public):
    """Metadata only. Never opens a file or uses the actual answer to score another policy."""
    result = []
    for limit in range(3):
        first = clarify.decide({**public, "answers": [], "limit": limit})
        result.append({"limit": limit, "fixed": fixed(public["rows"], limit), "first": first["field"],
                       "separable": max((item["separable"] for item in first["options"]), default=0)})
    return result


def run(task, desk_pin, options, *, prompt=None, card=None, replay=None, chooser=clarify.decide):
    fields(options, "nonce", "limit", "condition", "rotation")
    limit, condition = options["limit"], options["condition"]
    need(type(options["nonce"]) is str and len(options["nonce"]) == 32 and
         all(c in "0123456789abcdef" for c in options["nonce"]), "SESSION")
    rows, order = layout(task.count, condition, options["rotation"])
    index = order.index(task.number - 1)
    session = digest([REPORT, options, desk_pin, task.scope[3]])[:32]
    catalog = {"fields": list(COLUMNS), "rows": rows, "limit": limit, "session": session}
    notes = ["events.jsonl" if task.domain == "refund" else "snapshot.json"] * task.count
    answers = []

    def respond(step):
        if condition == "interactive":
            if replay is not None:
                need(len(answers) < len(replay), "MISSING_ANSWER")
                reply = replay[len(answers)]
            else:
                need(prompt is not None, "NEED_RESPONDENT")
                if not answers and card is not None:
                    card(tuple(rows[index]))
                column = COLUMNS.index(step["field"])
                values = list(dict.fromkeys(rows[i-1][column] for i in step["remaining"]))
                reply = prompt(step, values)
        elif condition == "refused":
            reply = clarify.reply(step, "refused")
        elif condition == "unavailable" and not answers:
            reply = clarify.reply(step, "unavailable")
        else:
            code = rows[index][COLUMNS.index(step["field"])]
            reply = clarify.reply(step, "value", "other" if condition == "conflict" else code)
        answers.append(reply)
        return reply

    def fetch(position):
        actual = position % task.count + 1 if condition == "substituted" else position
        return task.fetch(order[actual-1]+1)

    exchange, raw = ask_evidence.resolve(task.scope, notes, catalog, respond, fetch, chooser=chooser)
    if replay is not None:
        need(canonical(replay) == canonical(answers), "ANSWER_MISMATCH")
    selection = exchange["selection"]
    decision = task.accept(raw) if raw is not None else None
    need((selection["status"] == "MATCH") == (decision is not None), "MATCH_REQUIRED")
    return {"schema": REPORT, "desk_sha256": desk_pin, "domain": task.domain, "turn": task.number,
            "request": task.request, "options": options, "exchange": exchange, "business": decision,
            "review": decision is None or decision["review"], "comparison": contrasts(exchange["public"]),
            "issuer_verified": False, "synthetic": True, "provider_requests": 0, "writes_authorized": False,
            "refund_retries": 0}
