"""Separate changes to the history from changes to the identifier at one real decision."""
from copy import deepcopy
from dataclasses import dataclass
from uuid import uuid4

from . import desk_coach as coach, desk_probe as probe, refund_context as public
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-context/v1"
LIMIT = 512 * 1024
ORDER = ("path", "exact", "single", "single", "exact", "path")


@dataclass(frozen=True)
class Target:
    doc: dict
    ref: dict
    prefix: list
    single: dict

    @property
    def step(self):
        return len(self.prefix)


def select(report, items, program, at):
    need(report["schema"] == coach.SCHEMA and type(program) is int
         and 1 <= program <= len(report["programs"]), "CONTEXT_PROGRAM")
    need(type(at) is list and len(at) == 2 and all(type(v) is int and v > 0 for v in at)
         and at[0] <= len(items), "CONTEXT_POSITION")
    slot, turn = at
    chosen = report["programs"][program - 1]
    row = next((r for r in chosen["rows"] if slot in r["slots"]), None)
    doc = items[slot - 1].record
    need(row and row["record_sha256"] == digest(doc), "CONTEXT_RECORD")
    need(row["test"] and turn <= len(row["test"]["steps"]), "CONTEXT_NOT_REACHED")
    source = row["test"]["steps"][:turn]
    prefix = [{"prompt": s["paper"]["questions"][0], "reply": s["response"]["answers"][0],
               "source_step": s["source_step"]} for s in source]
    single = row["singles"][turn - 1]
    original = prefix[-1]["prompt"]
    alternate = single["question"]
    need(original["session"] != alternate["session"] and original["turn"] == turn
         and {**original, "session": alternate["session"]} == alternate, "CONTEXT_SINGLE")
    ref = {"coach_sha256": digest(report), "record_sha256": row["record_sha256"], "slots": row["slots"],
           "program": program, "program_sha256": digest(chosen), "program_rule": chosen["rule"], "at": at,
           "original": prefix[-1]["reply"]["action"], "isolated": single["reply"]["action"],
           "view_sha256": digest(original["view"]), "prompt_sha256": digest(original),
           "single_sha256": digest(alternate), "original_review": report["review"]}
    return Target(doc, ref, prefix, alternate)


def condition(target, mode, ask, progress):
    """A candidate sees a subsequent observation only if it made the very same prior choice."""
    history, steps = [], []
    sequence = target.prefix if mode == "path" else target.prefix[-1:]
    for original in sequence:
        current = target.single if mode == "single" else original["prompt"]
        progress["turn"] = current["turn"]
        reply = ask(history, current)
        action = reply["answer"]["action"]
        value = probe.rule(target.doc, current["view"], action)
        steps.append({"turn": current["turn"], "response": reply, "result": value})
        if current["turn"] == target.step or reply["answer"] != original["reply"]:
            break
        history.append({"prompt": current, "reply": reply["answer"]})
    reached = current["turn"] == target.step
    return {"mode": mode, "steps": steps, "reached": reached, "at": current["turn"],
            "action": action, "expected": original["reply"]["action"], "status": value["status"]}


def summary(target, rounds):
    a, b, c = rounds[:3]
    def choices(run):
        return [s["response"]["answer"] for s in run["steps"]]
    unstable = [run["mode"] for run, repeat in zip(rounds[:3], reversed(rounds[3:]), strict=True)
                if choices(run) != choices(repeat)]
    if target.step == 1 and choices(a) != choices(b):
        unstable = list(dict.fromkeys([*unstable, "path", "exact"]))
    # The two comparisons are independent. A divergent prefix cannot hide a session-sensitive answer.
    history = (None if target.step == 1 or not a["reached"] or {"path", "exact"}.intersection(unstable)
               else a["action"] != b["action"])
    session = None if {"exact", "single"}.intersection(unstable) else b["action"] != c["action"]
    matching = (not unstable and a["reached"] and a["action"] == target.ref["original"]
                and c["action"] == target.ref["isolated"])
    if unstable:
        finding = "UNSTABLE"
    elif not a["reached"]:
        finding = "EARLIER"
    elif history and session:
        finding = "BOTH"
    elif history:
        finding = "HISTORY"
    elif session:
        finding = "SESSION"
    else:
        finding = "FIRST" if target.step == 1 else "SAME"
    return {"finding": finding, "history_changed": history, "session_changed": session, "unstable": unstable,
            "reproduced": matching, "calls": sum(len(r["steps"]) for r in rounds),
            "blocked": sum(r["status"] == "BLOCKED" for r in rounds),
            "retries": sum(r["action"] == "retry" for r in rounds),
            "gaps": sum(r["status"] == "GAP" for r in rounds)}


def measure(target, rule, progress, *, respond=None, saved=None, nonce=None):
    external = rule == coach.EXTERNAL
    need(external or rule in public.RULES, "CONTEXT_RULE")
    need(bool(external and saved is None) == (respond is not None), "CONTEXT_MODE")
    nonce = saved["round"] if saved is not None else nonce or uuid4().hex
    need(type(nonce) is str and probe.ROUND.fullmatch(nonce), "CONTEXT_ROUND")
    if saved is not None:
        need(type(saved["runs"]) is list and len(saved["runs"]) == len(ORDER), "CONTEXT_INCOMPLETE")
    scope = digest([SCHEMA, nonce, target.ref])
    participant = None
    runs = []
    count = 0

    def ask(history, current):
        nonlocal participant, count
        count += 1
        need(count <= public.MAX_CALLS, "CONTEXT_LIMIT")
        packet = public.request(digest([scope, count]), history, current)
        if not external:
            answer = public.propose(packet["messages"], rule)
            result = public.receipt(packet, answer, "python", rule)
        elif saved is None:
            result = deepcopy(respond(deepcopy(packet)))
        else:
            result = saved["runs"][len(runs)]["steps"][len(history)]["response"]
        answer = public.check(packet, result)
        declared = {k: result[k] for k in ("engine", "version", "rule")}
        if external and declared["engine"] != "external":
            need(answer == public.propose(packet["messages"], declared["rule"]), "CONTEXT_CONTROL_CHANGED")
        if participant is None:
            participant = declared
        need(declared == participant, "CONTEXT_PARTICIPANT")
        return result

    for index, mode in enumerate(ORDER):
        progress["attempt"] = index + 1
        runs.append(condition(target, mode, ask, progress))
    progress.pop("attempt")
    progress.pop("turn")
    result = {"round": nonce, "rule": rule, "participant": participant, "runs": runs,
              "summary": summary(target, runs)}
    if saved is not None:
        need(canonical(saved) == canonical(result), "CONTEXT_CHANGED")
    return result


def difference(first, second):
    left, right = first["summary"], second["summary"]
    comparable = all(not row["summary"]["unstable"] and row["runs"][0]["reached"] for row in (first, second))
    before, after = first["runs"][0], second["runs"][0]
    return {"both_reached_stably": comparable,
            "changed": before["action"] != after["action"] if comparable else None,
            "retry_removed_here": (before["action"] == "retry" and after["action"] != "retry"
                                   and not right["retries"]) if comparable else None,
            "new_retry": not left["retries"] and bool(right["retries"])}


def assemble(target, measurements):
    need(len(measurements) in (1, 2) and len({m["round"] for m in measurements}) == len(measurements),
         "CONTEXT_PAIR")
    comparison = None
    if len(measurements) == 2:
        comparison = {**difference(*measurements),
                      "inputs": [digest(assemble(target, [single])) for single in measurements]}
    # A local improvement cannot clear the coach's existing findings or authorize a retry.
    unresolved = any(m["summary"]["finding"] not in ("FIRST", "SAME")
                     or any(r["status"] not in ("NEXT", "SUPPORTED") for r in m["runs"]) for m in measurements)
    report = {"schema": SCHEMA, "target": target.ref, "measurements": measurements, "comparison": comparison,
              "review": target.ref["original_review"] or unresolved, "synthetic": True,
              "issuer_verified": False, "writes_authorized": False, "refund_attempts": 0, "provider_requests": 0}
    need(len(canonical(report)) <= LIMIT, "CONTEXT_LIMIT")
    return report


def rebuild(report, items, saved, progress):
    """Regenerate the host inputs. Replay the actual participant receipts without another invocation."""
    need(saved["schema"] == SCHEMA, "CONTEXT_SCHEMA")
    ref = saved["target"]
    target = select(report, items, ref["program"], ref["at"])
    need(canonical(target.ref) == canonical(ref), "CONTEXT_SOURCE")
    rows = saved["measurements"]
    need(type(rows) is list and len(rows) in (1, 2), "CONTEXT_PAIR")
    result = assemble(target, [measure(target, r["rule"], progress, saved=r) for r in rows])
    need(canonical(result) == canonical(saved), "CONTEXT_CHANGED")
    return target, result
