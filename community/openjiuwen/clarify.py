"""Choose one question about a set of opaque catalog rows. No plugins, files, or network needed."""
from hashlib import sha256
import json
import re
import sys

SCHEMA = "runproof-clarify/v1"
CODE = re.compile("[a-zA-Z0-9_-]{1,24}")
FIELD = re.compile("[a-z][a-z0-9_]{0,19}")
LIMIT = 16384


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def validate_shape(state):
    """Check the envelope and row formats without planning questions or replaying answers."""
    _need(type(state) is dict and set(state) == {"schema", "session", "limit", "fields", "rows", "answers"}
          and state["schema"] == SCHEMA, "CLARIFY_SCHEMA")
    session, limit = state["session"], state["limit"]
    _need(type(session) is str and re.fullmatch("[0-9a-f]{32}", session), "SESSION")
    _need(type(limit) is int and 0 <= limit <= 2, "QUESTION_LIMIT")
    names, rows = state["fields"], state["rows"]
    _need(type(names) is list and 1 <= len(names) <= 6
          and all(type(v) is str and FIELD.fullmatch(v) for v in names) and len(names) == len(set(names)), "FIELDS")
    _need(type(rows) is list and 2 <= len(rows) <= 16, "ROWS")
    for row in rows:
        _need(type(row) is list and len(row) == len(names)
              and all(x is None or (type(x) is str and CODE.fullmatch(x)) for x in row), "ROW")
    _need(type(state["answers"]) is list and len(state["answers"]) <= limit, "ANSWERS")


def _rank(plan):
    # Count *positions*, without assuming a distribution of requests or truthful answers.
    return (-plan["separable"], plan["largest"], plan["questions"])


def _plans(rows, positions, fields, left):
    options = []
    for field, column in fields.items():
        groups = {}
        for i in positions:
            groups.setdefault(rows[i-1][column], []).append(i)
        # A blank is not a distinct answer. A field can become usable after another split.
        if None in groups or len(groups) < 2:
            continue
        other = {k: v for k, v in fields.items() if k != field}
        separate, largest, count = 0, 1, len(positions)
        follow = []
        for group in groups.values():
            if len(group) == 1:
                separate += 1
                follow.append(None)
                continue
            branch = _plans(rows, group, other, left-1) if left > 1 else []
            best = min(branch, key=_rank) if branch else None
            if best and best["separable"]:
                follow.append(best["field"])
                separate += best["separable"]
                largest = max(largest, best["largest"])
                count += best["questions"]
            else:
                follow.append(None)
                largest = max(largest, len(group))
        options.append({"field": field, "groups": list(groups.values()), "follow": follow, "separable": separate,
                        "largest": largest, "questions": count})
    return options


def best_question(options):
    """Compare aggregate counts in catalogue order. No row values or target are needed."""
    if not options:
        return None, "INDISTINGUISHABLE"
    best = min(options, key=_rank)
    if not best["separable"]:
        return None, "NO_UNIQUE_BRANCH"
    return best["field"], "CLARIFY"


def _turn(state, positions, fields, history, refused):
    def output(action, reason, *, field=None, options=()):
        public = {**state, "answers": history}
        raw = json.dumps([public, action, field], separators=(",", ":"), sort_keys=True).encode()
        return {"action": action, "reason": reason, "field": field, "remaining": positions,
                "position": positions[0] if action == "pick" else 0, "options": list(options),
                "question_sha256": sha256(raw).hexdigest(), "writes_authorized": False}

    if refused:
        return output("stop", "REFUSED")
    if not positions:
        return output("stop", "CONFLICT")
    if len(positions) == 1:
        return output("pick", "ONE_CANDIDATE")
    left = state["limit"] - len(history)
    if not left:
        return output("stop", "LIMIT")
    options = _plans(state["rows"], positions, fields, left)
    field, reason = best_question(options)
    return output("ask" if field else "stop", reason, field=field, options=options)


def reply(turn, kind, value=None):
    """Bind exactly one answer. The caller authenticates the respondent and keeps the current session."""
    _need(turn["action"] == "ask", "NOT_ASKED")
    _need((kind == "value" and type(value) is str and CODE.fullmatch(value))
          or (kind in ("unavailable", "refused") and value is None), "ANSWER_VALUE")
    return {"question_sha256": turn["question_sha256"], "field": turn["field"], "kind": kind, "value": value}


def decide(state):
    """Replay only public exchanges. A unique position is a proposal for the custodian, never a match."""
    validate_shape(state)
    fields = {field: i for i, field in enumerate(state["fields"])}
    rows = state["rows"]
    remaining, refused = list(range(1, len(rows) + 1)), False
    for number, answer in enumerate(state["answers"]):
        current = _turn(state, remaining, fields, state["answers"][:number], refused)
        _need(type(answer) is dict and set(answer) == {"question_sha256", "field", "kind", "value"}, "ANSWER")
        kind, value = answer["kind"], answer["value"]
        _need(reply(current, kind, value) == answer, "STALE_ANSWER")
        column = fields.pop(current["field"])
        refused = kind == "refused"
        if kind == "value":
            remaining = [i for i in remaining if rows[i-1][column] == value]
    return _turn(state, remaining, fields, state["answers"], refused)


def _unique(pairs):
    value = dict(pairs)
    _need(len(value) == len(pairs), "DUPLICATE_FIELD")
    return value


def main():
    try:
        raw = sys.stdin.buffer.read(LIMIT+1)
        _need(len(raw) <= LIMIT and len(sys.argv) == 1, "FRAME")
        step = decide(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (ValueError, RecursionError):
        print('{"status":"INVALID_INPUT"}')
        return 3
    print(json.dumps(step, separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
