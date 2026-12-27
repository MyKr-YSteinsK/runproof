"""Deterministic review of paired synthetic referrals. Expected answers stay with the host."""
from . import policy, refund_question, ticket
from .question_cases import scenarios
from .sources import canonical, digest, need

OUTCOMES = {"REFUND_VERIFIED": "confirmed", "UNRESOLVED": "hold", "ROLLED_BACK_NO_EFFECT": "rolled_back"}
METRICS = ("correct_anchored", "wrong_target", "without_basis", "missed_target",
           "selected_when_unanswerable", "questions", "reads", "proposals", "decision_errors")


def groups(doc, cases):
    """Use the first complete trio and, if available, a disjoint trio at the other end."""
    buckets = {name: [] for name in OUTCOMES}
    for n, (row, case) in enumerate(zip(doc["rows"], cases, strict=True), 1):
        source, origin = row["source"], row["origin"]
        if (row["currency"], source["request"]["value"]) != ("CNY", 2500):
            continue
        need(case["turn"] == n and case["events_sha256"] == origin["events_sha256"], "STUDY_ORIGIN")
        buckets[case["finding_at_decision"]].append({
            "turn": n, "request": source["request"]["id"], "receipt": row["closed_receipt"],
            "ticket_sha256": digest(ticket.issue(source, origin=origin)), "events_sha256": case["events_sha256"],
            "finding_at_decision": case["finding_at_decision"]})
    count = min(map(len, buckets.values()))
    need(count > 0, "NEED_THREE_OUTCOMES")
    yield "first", scenarios(*(items[0] for items in buckets.values()))
    if count > 1:
        # Match the same occurrence of all three outcomes. Surplus turns do not displace a cohort.
        yield "transfer", scenarios(*(items[count - 1] for items in buckets.values()), variant=True)


def fixed_lookup(packets, keys):
    """Control: intersect literal registered fields. It has no access to the note."""
    if not keys:
        return None
    candidates = []
    for turn, packet in packets.items():
        entry = packet["entries"][0]
        if set(keys) <= {entry["source"]["request"]["id"], "events:" + entry["origin"]["events_sha256"],
                         "ticket:" + digest(packet)}:
            candidates.append(turn)
    return candidates[0] if len(candidates) == 1 else None


def score(turn, basis, target, *, asked=False, report=None):
    expected = target["turn"] if target else None
    mistaken = turn is not None and expected is not None and turn != expected
    decision = report and report["assessment"]["decision"]
    return {"turn": turn, "decision": decision,
            "correct_anchored": int(turn is not None and turn == expected == basis),
            "wrong_target": int(mistaken),
            "without_basis": int(turn is not None and turn != basis),
            "missed_target": int(expected is not None and turn is None),
            "selected_when_unanswerable": int(turn is not None and expected is None),
            "questions": int(asked), "reads": len(report["steps"]) - 1 if report else 0,
            "proposals": int(report is not None),
            "decision_errors": int(report is not None and
                                   (not target or decision != OUTCOMES[target["finding_at_decision"]]))}


def compare(directory, trials, dispatch=None, saved=None):
    """One reply at most. The copying counterexample never dispatches a tool."""
    totals, records = {}, []
    for name, note, initial, reply, target, planned in trials:
        before, packet = directory.consult(note, initial)
        anchor = fixed_lookup(directory.packets, initial)
        known = target["turn"] if planned == "LOCATED" else None
        expected = target and target["turn"]
        mentions = refund_question.clues(note)[0]
        copied = directory.by_key.get(mentions[0]) if mentions else anchor
        # A generic question asks only for missing records. The guided question can also flag a conflict.
        generic = not initial
        regular = fixed_lookup(directory.packets, reply) if generic and reply else anchor
        asked = before["selected"] is None
        final = before
        if asked and reply:
            final, packet = directory.consult(note, reply)
        turn = final["selected"] and final["selected"]["turn"]
        fixed = adaptive = agent = None
        if regular is not None:
            source = directory.packets[regular]["entries"][0]["source"]
            fixed = policy.rule(source, policy.RULE)
        if packet:
            entry = packet["entries"][0]
            source, adaptive = entry["source"], entry["report"]
            if dispatch is not None:
                agent = dispatch(source)
            elif saved is not None:
                agent = saved["trials"][len(records)]["trace"]
            if dispatch is not None or saved is not None:
                need(agent is not None, "MISSING_TRACE")
                refund_question.answer(final, packet, agent)
        scores = {
            "copy_mention": score(copied, known, target),
            "initial_only": score(anchor, known, target),
            "generic_fixed": score(regular, expected, target, asked=generic, report=fixed),
            "guided": score(turn, expected if asked else known, target, asked=asked, report=adaptive),
        }
        if dispatch is not None or saved is not None:
            scores["guided_sdk"] = score(turn, expected if asked else known, target, asked=asked, report=agent)
        for arm, counts in scores.items():
            total = totals.setdefault(arm, dict.fromkeys(METRICS, 0))
            for key in METRICS:
                total[key] += counts[key]
        records.append({"case": name, "expected_turn": target and target["turn"],
                        "question_expected": planned, "first": before["status"], "final": final,
                        "arms": scores, "trace": agent})
    return {"totals": totals, "trials": records, "answerable": sum(bool(row["expected_turn"]) for row in records),
            "questions_matched": sum(row["first"] == row["question_expected"] for row in records),
            "cases": len(records), "cases_sha256": digest(trials)}


def study(directory, matrix, *, dispatch=None, replay=None):
    need(dispatch is None or replay is None, "STUDY_MODE")
    saved = None
    if replay is not None:
        need(type(replay) is dict and type(replay.get("scripted_sdk")) is bool, "STUDY")
        if replay["scripted_sdk"]:
            saved = replay["groups"]
            need(type(saved) is dict, "STUDY_GROUPS")
    result = {"schema": "runproof-refund-question-study/v1", "directory_sha256": directory.pin,
              "manifest_sha256": directory.manifest, "scripted_sdk": saved is not None or dispatch is not None,
              "groups": {name: compare(directory, trials, dispatch, saved[name] if saved is not None else None)
                         for name, trials in matrix},
              "provider_requests": 0, "writes_authorized": False}
    if replay is not None:
        need(canonical(result) == canonical(replay), "STUDY_MISMATCH")
    return result
