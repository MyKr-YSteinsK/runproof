"""Change one answer on a checked path, then give the resulting history back to the same policy."""
from collections import Counter
from copy import deepcopy

from . import desk_bench, desk_coach as coach, desk_diagnosis, desk_regression as regression
from . import desk_retest as trial, desk_review, refund_consult, refund_context as context
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-intervention/v1"
# At most N live, N-1 without history, N isolated, one missed and N-2 resumed per record.
MAX_CALLS = desk_review.LIMIT * (4 * refund_consult.MAX_STEPS - 2) + desk_diagnosis.MAX_PAIRS
ROLES = ("LIVE", "CURRENT", "SINGLE", "MISSED", "SUPPLEMENT", "RESUMED")


def _message(step):
    return {"prompt": step["paper"]["questions"][0], "reply": step["response"]["answers"][0]}


class _Run:
    """The SDK and local baseline receive the same public messages. Every request starts afresh."""

    def __init__(self, rule, scope, engine, dispatch, *, ticket_scope=None):
        self.ticket_scope = ticket_scope or scope
        self.rule, self.scope, self.engine, self.dispatch = rule, scope, engine, dispatch
        self.calls = []
        self.by_prompt = {}

    def ask(self, role, history, question):
        number = len(self.calls) + 1
        key = role, digest(question)
        need(number <= MAX_CALLS and role in ROLES and key not in self.by_prompt, "INTERVENTION_SEQUENCE")
        ticket = digest([SCHEMA, self.ticket_scope, number, role])
        packet = context.request(ticket, history.copy(), question)
        messages = packet["messages"]
        expected = context.receipt(packet, context.propose(messages, self.rule), self.engine, self.rule)
        if self.dispatch is None:
            # Local controls and byte-for-byte reconstruction use no SDK.
            actual = expected
        else:
            actual = self.dispatch(deepcopy(packet), self.rule, number, role)
            need(canonical(actual) == canonical(expected), "INTERVENTION_WORKFLOW")
        answer = context.check(packet, actual)
        call = {"number": number, "kind": role, "turn": question["turn"], "prior": len(history),
                "ticket": ticket, "prompt_sha256": key[1], "input_sha256": actual["input_sha256"],
                "request_sha256": actual["request_sha256"], "receipt_sha256": digest(actual),
                "reply_sha256": digest(answer), "action": answer["action"]}
        self.calls.append(call)
        self.by_prompt[key] = call
        return answer

    def session(self, rule, kind):
        need(rule == self.rule and kind in ("LIVE", "SINGLE", "MISSED", "SUPPLEMENT"), "INTERVENTION_ROLE")
        history = []

        def reply(question):
            if kind != "LIVE":
                return self.ask(kind, [], question)
            need(question["turn"] == len(history) + 1, "INTERVENTION_PREFIX")
            action = self.ask("LIVE", history, question)
            if history:
                # Same literal question, including the session and predecessor. Only history is removed.
                self.ask("CURRENT", [], question)
            history.append({"prompt": question, "reply": action})
            return action

        return reply

    def lookup(self, role, question, reply=None):
        call = self.by_prompt[role, digest(question)]
        need(reply is None or digest(reply) == call["reply_sha256"], "INTERVENTION_BINDING")
        return call

    def contrast(self, step, isolated):
        message = _message(step)
        q, cold = message["prompt"], isolated["question"]
        need(cold["session"] != q["session"] and {**q, "session": cold["session"]} == cold,
             "INTERVENTION_QUESTION")
        live = self.lookup("LIVE", q, message["reply"])
        current = self.lookup("CURRENT", q) if q["turn"] > 1 else None
        single = self.lookup("SINGLE", cold, isolated["reply"])
        return {"turn": q["turn"], "live": live["number"], "current": current and current["number"],
                "single": single["number"], "history_changed": current and current["action"] != live["action"],
                "session_changed": (current or live)["action"] != single["action"]}

    def resume(self, doc, steps, change, progress):
        """Reuse the exact prefix. Only the changed step comes from the history-free control."""
        at = change["turn"] - 1
        swapped = steps[at]["paper"]
        prompt = swapped["questions"][0]
        control = self.lookup("CURRENT", prompt)
        replacement = trial.propose(swapped, control["action"])
        need(at > 0 and control["number"] == change["current"]
             and digest(replacement["answers"][0]) == control["reply_sha256"], "INTERVENTION_CONTROL")
        replies = [s["response"] for s in steps[:at]] + [replacement]
        numbers = [control["number"]]
        while True:
            path = trial.run(doc, replies=replies, scope=self.scope)
            if not path["next"]:
                break
            question = path["next"]["questions"][0]
            progress.update(stage="resume", turn=question["turn"])
            history = [_message(s) for s in path["steps"]]
            answer = self.ask("RESUMED", history, question)
            replies.append(trial.propose(path["next"], answer["action"]))
            numbers.append(len(self.calls))
        need(path["steps"][:at] == steps[:at] and path["steps"][at]["paper"] == swapped,
             "INTERVENTION_FORK")
        suffix = [{"call": i, **_message(s), "source_step": s["source_step"], "reason": s["reason"]}
                  for i, s in zip(numbers, path["steps"][at:], strict=True)]
        return {"turn": at + 1, "steps": suffix, "status": path["status"], "reason": path["reason"]}

    def annotate(self, source, items, candidate, report, progress):
        rows = []
        program, = candidate["programs"]
        extras = {}
        for position in report["positions"]:
            item = position["after"]["single"]
            if item and item["origin"] == "SUPPLEMENT":
                entry = report["supplements"][item["index"] - 1]
                call = self.lookup("SUPPLEMENT", entry["question"], entry["reply"])
                extras.setdefault(position["record_sha256"], {})[item["index"]] = call["number"]
        for (doc, record), row in zip(desk_bench.roster(source, items), program["rows"], strict=True):
            pin = record["record_sha256"]
            need(pin == row["record_sha256"], "INTERVENTION_RECORD")
            progress.update(slot=row["slots"][0])
            steps = row["test"]["steps"] if row["test"] else []
            points = [self.contrast(s, cold) for s, cold in zip(steps, row["singles"], strict=True)]
            first = next((point for point in points if point["history_changed"]), None)
            branch = self.resume(doc, steps, first, progress) if first else None
            missed = row["missed"]
            rows.append({"slots": row["slots"], "record_sha256": pin, "points": points, "branch": branch,
                         "missed": self.lookup("MISSED", missed["question"], missed["reply"])["number"]
                         if missed else None, "supplements": list(extras.get(pin, {}).values())})
        progress.pop("slot", None)
        progress.pop("turn", None)
        counts = Counter(item["kind"] for item in self.calls)
        branches = [r["branch"] for r in rows if r["branch"]]
        summary = {"calls": len(self.calls), "roles": {k: counts[k] for k in ROLES},
                   "history_changes": sum(p["history_changed"] is True for r in rows for p in r["points"]),
                   "session_changes": sum(p["session_changed"] for r in rows for p in r["points"]),
                   "branches": len(branches), "outcomes": dict(Counter(b["status"] for b in branches)),
                   "retry_again": sum(b["reason"] == "RETRY_FORBIDDEN" for b in branches)}
        return {"schema": SCHEMA, "engine": self.engine, "version": context.VERSIONS.get(self.engine),
                "rule": self.rule, "counts": summary, "calls": self.calls, "rows": rows}


def paired(doc, handoff_sha256, swap=None):
    """Run the two local controls on one verified record. Compute the suffix only on explicit intervention."""
    pin = digest(doc)
    scope = digest(["runproof-desk-duel/v1", pin, handoff_sha256])
    need(swap is None or type(swap) is int and 1 < swap <= refund_consult.MAX_STEPS, "DUEL_TURN")
    lanes = []
    for rule in (context.MEMORY, context.DOUBLE):
        # Same literal questions on both sides, separate requests for the two policies.
        run = _Run(rule, scope, "python", None, ticket_scope=digest([scope, rule]))
        path = coach.live(doc, scope, run.session(rule, "LIVE"), {})
        steps = path["steps"]
        last = _message(steps[-1])
        prompt = last["prompt"]
        control = run.lookup("CURRENT", prompt) if len(steps) > 1 else None
        offer = (prompt["turn"] if control and control["action"] == "state"
                 and last["reply"]["action"] == "retry" and path["reason"] == "RETRY_FORBIDDEN" else None)
        branch = None
        if swap is not None:
            need(swap == offer, "DUEL_TURN")
            branch = run.resume(doc, steps, {"turn": swap, "current": control["number"]}, {})
        baseline = {"steps": [{**_message(s), "reason": s["reason"], "source_step": s["source_step"]}
                              for s in steps], "status": path["status"], "reason": path["reason"], "offer": offer}
        if not lanes:
            shared = baseline
        else:
            need(shared == baseline, "DUEL_DIFFERENT_PATHS")
        lanes.append({"rule": rule, "calls": run.calls, "branch": branch})
    return {"schema": "runproof-desk-duel/v1", "record_sha256": pin, "handoff_sha256": handoff_sha256,
            "turn": doc["route"]["turn"], "baseline": shared, "lanes": lanes, "synthetic": True,
            "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}


def build(panel, sources, number, nonce, source, items, lab, paper, rule, progress, *, dispatch=None, saved=None):
    """For a saved run, regenerate the complete trace from its fixed rule. Never consult an SDK on replay."""
    round_id = regression.round_id(panel, number, nonce)
    need(round_id is not None and rule in context.RULES, "INTERVENTION_RULE")
    if saved is not None:
        engine = saved["intervention"]["engine"]
        need(dispatch is None and engine in ("python", "openjiuwen"), "INTERVENTION_REPLAY")
    else:
        engine = "openjiuwen" if dispatch is not None else "python"
    run = _Run(rule, coach.program_scope(digest(lab), round_id, rule), engine, dispatch)
    candidate = coach.build(source, items, lab, paper, sources[0]["origin"]["answers"], round_id, [rule],
                            progress, sessions=run.session)
    result = regression.build(panel, sources, number, candidate, nonce, source, items, progress, sessions=run.session)
    result["intervention"] = run.annotate(source, items, candidate, result, progress)
    need(len(canonical(result)) <= regression.LIMIT, "REGRESSION_SIZE")
    if saved is not None:
        need(canonical(result) == canonical(saved), "INTERVENTION_CHANGED")
    return candidate, result
