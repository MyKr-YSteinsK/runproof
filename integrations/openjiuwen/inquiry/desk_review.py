"""Compare verified desk histories. Never combine replies or pick an authoritative copy."""
from collections import defaultdict
from dataclasses import dataclass

from . import desk_claims as claims, desk_clues as clues, refund_consult as consult, refund_desk as desk
from .sources import digest, need

LEGACY = "runproof-desk-review/v1"
SCHEMA = "runproof-desk-review/v2"
LIMIT = 12


@dataclass(frozen=True)
class Checked:
    """Original request id from the rebuilt case, record from refund_desk.verify."""
    handoff_sha256: str
    request: str | None
    record: dict


def question(doc, count, step, contact):
    # A holder reference can be identical in two independent sessions. Include the entire
    # verified conversation up to the request, without treating a change of engine as an answer.
    prefix = [doc["case_sha256"], doc["steps"][:step], doc["deliveries"][:count]]
    if earlier := [v for v in clues.summary(doc) if v["after"] < count]:
        prefix.append(earlier)
    return {"question": digest(prefix), "step": step, "to": contact["to"], "reference": contact["reference"],
            "prompt_sha256": doc["steps"][step - 1]["reply"]["prompt_sha256"],
            "expected": doc["expected"][consult.ROLES[contact["to"]]]}


def registration_question(pin, position):
    return {"question": pin, "step": position, "to": "registration", "reference": None,
            "expected": None, "prompt_sha256": pin}


def registration_answers(row):
    for index, reply in enumerate(row.get("intake", {}).get("history", []), 1):
        # Two references for the same request need not disagree. Keep both complete paths.
        key = row["turn"] if reply["status"] == "LOCATED" else (reply["status"], reply["reply_sha256"])
        yield {**registration_question(reply["question_sha256"], index), "item": key}


def history(item):
    doc = item.record
    route = doc["route"]
    entry = doc.get("intake")
    opening = ({k: route[k] for k in ("nonce", "turn", "start")} if route else
               {"nonce": entry["nonce"], "turn": None, "start": "registration"})
    session = entry["opening"] if entry else digest([doc["case_sha256"], opening])
    answers = []
    for i, event in enumerate(doc["deliveries"]):
        contact = event["contact"]
        ask = question(doc, i, event["step"], contact)
        answers.append({**ask, "item": route["answers"][i]["item"],
                        **{k: contact[k] for k in ("answer", "file", "match", "bytes")}})
    waiting = question(doc, len(answers), len(doc["steps"]), doc["waiting"]) if doc["waiting"] else None
    if entry:
        intake = desk.intake.summary(doc)
        intake["history"] = [{"question_sha256": r["question_sha256"], "reply_sha256": digest(r),
                              "status": r["status"]} for r in entry["history"]]
        if route is None:
            waiting = registration_question(entry["question_sha256"], entry["questions"])
        opening["intake"] = intake
    return {**opening, "case_sha256": doc["case_sha256"], "request": item.request,
            "opening": session, "answers": answers, "waiting": waiting,
            **({"clues": clues.summary(doc)} if doc.get("clues") else {}),
            "steps": [s["reply"]["action"] for s in doc["steps"]],
            "result": doc["result"], "missing": doc["missing"], "excluded": len(doc["excluded"]),
            "retry_blocked_in_control": any(c["result"]["reason"] == "RETRY_FORBIDDEN" for c in doc["controls"])}


def stopped(row):
    if row["turn"] is None:
        return not row["intake"]["question_sha256"]
    return any(c["status"] in ("WRONG_FILE", "SKIPPED") for c in row.get("clues", []))


def conversation(row):
    """Use the actual order. An earlier question cannot become a prefix of an unrelated direct delivery."""
    history = [("registration", r["reply_sha256"]) for r in row.get("intake", {}).get("history", [])]
    entries = {c["after"]: c for c in row.get("clues", [])}
    for index, answer in enumerate([*row["answers"], None]):
        if c := entries.get(index):
            history.append(("reuse" if c["reuse"] else "ask", c["to"]))
            if "one" in c:
                history.append(("one", digest(c["one"])))
            for reply in c["answers"]:
                history.append(("question", reply["question_sha256"]))
                history.append((reply["kind"], reply["value"]))
            if c["waiting_sha256"]:
                history.append(("question", c["waiting_sha256"]))
        if answer:
            history.append(("file", answer["to"], answer["item"]))
    return history


def applicant_answers(row):
    for c in row.get("clues", []):
        if c["reuse"]:
            continue
        at = c["after"]
        request = row["answers"][at] if at < len(row["answers"]) else row["waiting"]
        for reply in c["answers"]:
            yield {**request, "question": reply["question_sha256"], "prompt_sha256": reply["question_sha256"],
                   "field": reply["field"], "item": reply["value"] or reply["kind"]}


def link(paths):
    """Link strict prefixes to observed continuations. Compare answers ONLY at the same question."""
    asked = {}
    responses = defaultdict(lambda: defaultdict(list))
    openings = defaultdict(set)
    timelines = {k: conversation(row) for k, row in paths.items()}
    for key, row in paths.items():
        openings[row["nonce"]].add(row["opening"])
        for answer in [*registration_answers(row), *row["answers"], *applicant_answers(row)]:
            q = answer["question"]
            asked.setdefault(q, answer)
            responses[q][answer["item"]].append(key)
    for key, row in paths.items():
        row["reused_nonce"] = len(openings[row["nonce"]]) > 1
        before = timelines[key]
        row["continued_in"] = sorted(
            k for k, later in timelines.items() if row["waiting"] and not stopped(row)
            and paths[k]["opening"] == row["opening"] and len(later) > len(before)
            and later[:len(before)] == before)
    differences = []
    for q, choices in responses.items():
        if len(choices) > 1:
            first = asked[q]
            differences.append({**{k: first[k] for k in ("question", "step", "to", "reference",
                                                         "expected", "prompt_sha256")},
                                **({"field": first["field"]} if "field" in first else {}),
                                "alternatives": sorted(sorted(group) for group in choices.values())})
    return sorted(differences, key=lambda d: (d["to"] != "registration", d["step"], d["question"]))


def compare(items, *, schema=SCHEMA):
    need(schema in (SCHEMA, LEGACY), "REVIEW_VERSION")
    need(1 <= len(items) <= LIMIT, "REVIEW_COUNT")
    entries, paths, first, checks = [], {}, {}, {}
    for slot, item in enumerate(items, 1):
        row, doc = history(item), item.record
        parts = [row["opening"], doc["route"] and doc["route"]["answers"]]
        extra = {}
        if "intake" in row:
            need(schema == SCHEMA, "REVIEW_VERSION")
            parts.append(row["intake"]["intake_sha256"])
        if "clues" in row:
            need(schema == SCHEMA, "REVIEW_VERSION")
            parts.append(row["clues"])
            extra = {"clue_engines": [c["engines"] for c in doc["clues"]]}
        key = digest(parts)
        need(paths.setdefault(key, row) == row, "DESK_HISTORY")
        if schema == SCHEMA and key not in checks:
            events = list(claims.trace(doc))
            checks[key] = {}
            for claim in claims.CLAIMS if doc["route"] else ():
                verdict, step = claims.assess(claim, doc["result"], events)
                checks[key][claim] = {"verdict": verdict, "decided_at_step": step}
        prev = first.setdefault(item.handoff_sha256, slot)
        entries.append({"slot": slot, "handoff_sha256": item.handoff_sha256, "record_sha256": digest(doc),
                        "copy_of": None if prev == slot else prev, "path": key, "engines": doc["route"]["engines"] if doc["route"] else [],
                        **extra, "recorded_sdk_calls": desk.recorded_calls(doc)})
    differences = link(paths)
    ends = [r for r in paths.values() if not r["continued_in"]]
    attention = [r for r in ends if desk.intake.needs_review(r)]
    reused = {r["nonce"] for r in paths.values() if r["reused_nonce"]}
    semantic = {"paths": paths, "differences": differences}
    counts = {"files": len(entries), "copies": len(items) - len(first), "histories": len(paths),
              "cases": len({r["case_sha256"] for r in ends}),
              "requests": len({(r["case_sha256"], r["turn"]) for r in ends if r["turn"] is not None}),
              "openings": len({r["opening"] for r in ends}), "reused_nonces": len(reused),
              "differences": len(differences), "earlier": len(paths) - len(ends),
              "ends": len(ends), "needs_review": len(attention)}
    return {"schema": schema, "entries": entries, "counts": counts, **semantic,
            **({"claims": checks} if schema == SCHEMA else {}),
            "history_sha256": digest(semantic), "review": bool(attention or differences or reused),
            "issuer_verified": False, "scope_complete": False, "latest_verified": False,
            "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}
