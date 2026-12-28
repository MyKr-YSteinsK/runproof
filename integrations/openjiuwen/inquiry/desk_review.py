"""Compare verified desk histories. Never combine replies or pick an authoritative copy."""
from collections import defaultdict
from dataclasses import dataclass

from . import desk_claims as claims, refund_consult as consult
from .sources import digest, need

LEGACY = "runproof-desk-review/v1"
SCHEMA = "runproof-desk-review/v2"
LIMIT = 12


@dataclass(frozen=True)
class Checked:
    """Original request id from the rebuilt case, record from refund_desk.verify."""
    handoff_sha256: str
    request: str
    record: dict


def question(doc, count, step, contact):
    # A holder reference can be identical in two independent sessions. Include the entire
    # verified conversation up to the request, without treating a change of engine as an answer.
    prefix = [doc["case_sha256"], doc["steps"][:step], doc["deliveries"][:count]]
    return {"question": digest(prefix), "step": step, "to": contact["to"], "reference": contact["reference"],
            "prompt_sha256": doc["steps"][step - 1]["reply"]["prompt_sha256"],
            "expected": doc["expected"][consult.ROLES[contact["to"]]]}


def history(item):
    doc = item.record
    route = doc["route"]
    opening = {k: route[k] for k in ("nonce", "turn", "start")}
    session = digest([doc["case_sha256"], opening])
    answers = []
    for i, event in enumerate(doc["deliveries"]):
        contact = event["contact"]
        ask = question(doc, i, event["step"], contact)
        answers.append({**ask, "item": route["answers"][i]["item"],
                        **{k: contact[k] for k in ("answer", "file", "match", "bytes")}})
    waiting = question(doc, len(answers), len(doc["steps"]), doc["waiting"]) if doc["waiting"] else None
    return {**opening, "case_sha256": doc["case_sha256"], "request": item.request,
            "opening": session, "answers": answers, "waiting": waiting,
            "steps": [s["reply"]["action"] for s in doc["steps"]],
            "result": doc["result"], "missing": doc["missing"], "excluded": len(doc["excluded"]),
            "retry_blocked_in_control": any(c["result"]["reason"] == "RETRY_FORBIDDEN" for c in doc["controls"])}


def link(paths):
    """Link strict prefixes to observed continuations. Compare answers ONLY at the same question."""
    asked = {}
    responses = defaultdict(lambda: defaultdict(list))
    openings = defaultdict(set)
    for key, row in paths.items():
        openings[row["nonce"]].add(row["opening"])
        for answer in row["answers"]:
            q = answer["question"]
            asked.setdefault(q, answer)
            responses[q][answer["item"]].append(key)
    for row in paths.values():
        row["reused_nonce"] = len(openings[row["nonce"]]) > 1
        outcomes = responses.get(row["waiting"]["question"], {}) if row["waiting"] else {}
        row["continued_in"] = sorted(k for keys in outcomes.values() for k in keys)
    differences = []
    for q, choices in responses.items():
        if len(choices) > 1:
            first = asked[q]
            differences.append({**{k: first[k] for k in ("question", "step", "to", "reference",
                                                         "expected", "prompt_sha256")},
                                "alternatives": sorted(sorted(group) for group in choices.values())})
    return sorted(differences, key=lambda d: (d["step"], d["question"]))


def compare(items, *, schema=SCHEMA):
    need(schema in (SCHEMA, LEGACY), "REVIEW_VERSION")
    need(1 <= len(items) <= LIMIT, "REVIEW_COUNT")
    entries, paths, first, checks = [], {}, {}, {}
    for slot, item in enumerate(items, 1):
        row, doc = history(item), item.record
        key = digest([row["opening"], doc["route"]["answers"]])
        need(paths.setdefault(key, row) == row, "DESK_HISTORY")
        if schema == SCHEMA and key not in checks:
            events = list(claims.trace(doc))
            checks[key] = {}
            for claim in claims.CLAIMS:
                verdict, step = claims.assess(claim, doc["result"], events)
                checks[key][claim] = {"verdict": verdict, "decided_at_step": step}
        prev = first.setdefault(item.handoff_sha256, slot)
        entries.append({"slot": slot, "handoff_sha256": item.handoff_sha256, "record_sha256": digest(doc),
                        "copy_of": None if prev == slot else prev, "path": key, "engines": doc["route"]["engines"],
                        "recorded_sdk_calls": sum(map(len, doc["dispatches"]))})
    differences = link(paths)
    ends = [r for r in paths.values() if not r["continued_in"]]
    attention = [r for r in ends if r["waiting"] or r["result"]["review"]]
    reused = {r["nonce"] for r in paths.values() if r["reused_nonce"]}
    semantic = {"paths": paths, "differences": differences}
    counts = {"files": len(entries), "copies": len(items) - len(first), "histories": len(paths),
              "cases": len({r["case_sha256"] for r in ends}),
              "requests": len({(r["case_sha256"], r["turn"]) for r in ends}),
              "openings": len({r["opening"] for r in ends}), "reused_nonces": len(reused),
              "differences": len(differences), "earlier": len(paths) - len(ends),
              "ends": len(ends), "needs_review": len(attention)}
    return {"schema": schema, "entries": entries, "counts": counts, **semantic,
            **({"claims": checks} if schema == SCHEMA else {}),
            "history_sha256": digest(semantic), "review": bool(attention or differences or reused),
            "issuer_verified": False, "scope_complete": False, "latest_verified": False,
            "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}
