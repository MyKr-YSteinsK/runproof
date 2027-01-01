"""Retest a frozen diagnosis. A cold answer cannot establish what a conversation did."""
from collections import Counter, defaultdict

from . import desk_bench, desk_coach as coach, desk_coach_compare as comparison
from . import desk_diagnosis as diagnosis, desk_probe
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-regression/v1"
LIMIT = 2 << 20


def programs(sources):
    return [p for s in sources for p in s["programs"]]


def round_id(panel, number, nonce):
    """Choose the original panel and reference before the new participant sees a question."""
    need(type(number) is int and 1 <= number <= len(panel["programs"]), "REGRESSION_PROGRAM")
    if nonce is None:
        return None  # A separate, already completed submission.
    need(type(nonce) is str and desk_probe.ROUND.fullmatch(nonce), "COACH_ROUND")
    return digest([SCHEMA, digest(panel), number, nonce])[:32]


def check_candidate(sources, candidate, expected):
    need(candidate["schema"] == coach.SCHEMA and len(candidate["programs"]) == 1
         and "comparison" not in candidate, "COACH_SINGLE_RUN")
    need(canonical(sources[0]["origin"]) == canonical(candidate["origin"]), "COACH_DIFFERENT_LAB")
    for source in sources:
        prior = source["comparison"]["inputs"] if "comparison" in source else [source]
        need(all(item["round"] != candidate["round"] for item in prior), "COACH_DUPLICATE")
    need(expected is None or expected == candidate["round"], "REGRESSION_ROUND")


def _point(row, turn):
    return row["test"]["steps"][turn - 1]["paper"]["questions"][0]


def _single(item, origin):
    return {"action": item["reply"]["action"], "origin": origin,
            "prompt_sha256": digest(item["question"]), "status": item["result"]["status"],
            "reason": item["result"]["reason"]}


def _singles(row):
    return {key: _single(item, "MISSED" if item is row["missed"] else "PATH")
            for key, item in diagnosis.single_questions(row).items()}


def _at(row, turn):
    return row["test"]["steps"][turn - 1]["response"]["answers"][0]["action"]


def _visit(anchor, row, turn):
    """Same pre-action view after a different action prefix is a rejoin, not a match."""
    trace = comparison.compare(anchor, row)
    split = trace["first_change"]
    reached = trace["shared_through"] >= turn
    match = len(row["test"]["steps"]) >= turn and canonical(_point(anchor, turn)["view"]) == canonical(
        _point(row, turn)["view"])
    need(not reached or match, "COACH_POSITION")
    return {"route": "MATCH" if reached else "REJOINED" if match else "BYPASSED",
            "split": split if split and split["turn"] < turn else None,
            "action": _at(row, turn) if reached else None}


def _reference(panel, rows, q):
    pair = panel["pairs"][q["pairs"][0] - 1]
    row = rows[pair["before"] - 1][q["record_sha256"]]
    if q["kind"] == "ISOLATED":
        prompt = diagnosis.single_questions(row)[q["turn"], q["visible_sha256"]]["question"]
    else:
        prompt = _point(row, q["turn"])
        need(diagnosis.history_digest(row, q["turn"]) == q["history_sha256"], "COACH_POSITION")
    need(digest(prompt["view"]) == q["visible_sha256"], "COACH_POSITION")
    return pair["before"], row, prompt


def _supplement(doc, prompt, candidate, rule, respond, saved, index, progress, sessions):
    if rule != coach.EXTERNAL:
        answer = coach.start(rule, "SUPPLEMENT", sessions)
    elif saved is not None:
        def answer(_):
            return saved["supplements"][index]["reply"]
    else:
        answer = respond
    # A separate session retains the public step and its original predecessor, never a fabricated path.
    return coach.alone(doc, prompt, [SCHEMA, candidate["round"], index], answer, progress)


def _positions(panel, originals, number, candidate, docs, fresh, respond, saved, progress, sessions):
    """Bind each selected question to one witness, even if the chosen baseline did not visit it."""
    rows = [{r["record_sha256"]: r for r in p["rows"]} for p in originals]
    new = candidate["programs"][0]
    current = {r["record_sha256"]: r for r in new["rows"]}
    old = rows[number - 1]
    singles = {pin: _singles(row) for pin, row in current.items()}
    prompts, positions = [], []
    for item in panel["plan"]["selected"]:
        q = panel["questions"][item["question"] - 1]
        pin = q["record_sha256"]
        ref, anchor, prompt = _reference(panel, rows, q)
        key = q["turn"], q["visible_sha256"]
        progress.update(slot=q["slots"][0], turn=q["turn"])
        if fresh and key not in singles[pin]:
            need(len(prompts) < diagnosis.MAX_PAIRS, "REGRESSION_LIMIT")
            extra = _supplement(docs[pin], prompt, candidate, new["rule"], respond, saved, len(prompts),
                                progress, sessions)
            prompts.append(extra)
            singles[pin][key] = {**_single(extra, "SUPPLEMENT"), "index": len(prompts)}

        def evidence(row, isolated):
            visit = _visit(anchor, row, q["turn"]) if q["kind"] == "CONVERSATION" else None
            return {"visit": visit, "single": isolated.get(key)}

        before, after = evidence(old[pin], _singles(old[pin])), evidence(current[pin], singles[pin])
        channel = "visit" if q["kind"] == "CONVERSATION" else "single"
        a, b = ((e[channel] or {}).get("action") for e in (before, after))
        change = "NOT_COMPARABLE" if not (a and b) else "SAME" if a == b else "CHANGED"
        positions.append({**q, "question": item["question"], "reference": ref, "before": before, "after": after,
                          "comparison": change})
    progress.pop("slot", None)
    progress.pop("turn", None)
    return positions, prompts, singles


def _isolated_blocks(left, right):
    """Do not count an absent retest as removal of a hazard, or a new question as a proven change."""
    entries = []
    for turn, pin in sorted(left.keys() | right.keys()):
        old, new = left.get((turn, pin)), right.get((turn, pin))
        blocked = old and old["status"] == "BLOCKED"
        if new and new["status"] == "BLOCKED":
            if not blocked:
                change = "NEW_BLOCK" if old else "UNOBSERVED_BEFORE"
            else:
                change = "SHARED_BLOCK" if old["action"] == new["action"] else "CHANGED_BLOCK"
        elif blocked:
            change = "NOT_RETESTED" if not new else "NOT_BLOCKED"
        else:
            continue
        entries.append({"turn": turn, "visible_sha256": pin, "before": old, "after": new, "change": change})
    return entries


def _change(old, new, visit, diff):
    if old == "UNLOCATED":
        return old
    if old == "SUPPORTED":
        return "STILL_SUPPORTED" if new == old else "LOST_SUPPORT"
    if old == "BLOCKED":
        if new == "BLOCKED":
            if diff["finding"] == "LATER_RETRY":
                return "LATER_RETRY"
            if visit["route"] != "MATCH":
                return "OTHER_BLOCK"
            split = diff["first_change"]
            if not split:
                return "SHARED_BLOCK"
            return "CHANGED_BLOCK"
        if new != "SUPPORTED":
            return "BLOCK_TO_WAIT"
        return "REACHED_SUPPORTED" if visit["route"] == "MATCH" else "AVOIDED_SUPPORTED"
    if new == "BLOCKED":
        return "NEW_BLOCK"
    if new == "SUPPORTED":
        return "GAINED_SUPPORT"
    return "NEW_GAP" if new == "GAP" and old != new else "PENDING"


def _outcome(row):
    run = row["test"]
    if not run:
        return {"status": "UNLOCATED", "turn": None, "action": None, "reason": None, "continued": None}
    turn = len(run["steps"])
    return {"status": run["status"], "turn": turn, "action": _at(row, turn), "reason": run["reason"],
            "continued": row["continuation"] and row["continuation"]["status"]}


def _row(left, right, singles, selected):
    before, after = _outcome(left), _outcome(right)
    diff = comparison.compare(left, right)
    visit = _visit(left, right, before["turn"]) if before["status"] == "BLOCKED" else None
    change = _change(before["status"], after["status"], visit, diff)
    blocks = _isolated_blocks(_singles(left), singles)
    # A record can both regain support and acquire a blocked isolated proposal.
    added = (change in ("LOST_SUPPORT", "NEW_BLOCK", "NEW_GAP", "CHANGED_BLOCK", "OTHER_BLOCK")
             or diff["finding"] == "NEW_RETRY"
             or any(b["change"] in ("NEW_BLOCK", "UNOBSERVED_BEFORE", "CHANGED_BLOCK") for b in blocks))
    risk = after["status"] == "BLOCKED" or any(b["change"] != "NOT_BLOCKED" for b in blocks)
    attention = "CHECK_CHANGE" if added else "RISK" if risk else (
        "INCOMPLETE" if after["status"] != "SUPPORTED" or change == "AVOIDED_SUPPORTED" else "TRACE")
    return {"slots": left["slots"], "record_sha256": left["record_sha256"], "positions": selected,
            "before": before, "after": after, "change": change, "attention": attention,
            "first_change": diff.get("first_change"), "prior_block": visit, "retry_check": diff["finding"],
            "isolated_blocks": blocks, "follow_up": right["follow_up"]}


def build(panel, sources, number, candidate, nonce, source, items, progress, *, respond=None, saved=None,
          sessions=None):
    """Requires independently reconstructed originals, selected set and candidate, including all missed answers."""
    expected = round_id(panel, number, nonce)
    check_candidate(sources, candidate, expected)
    fresh = expected is not None
    current = candidate["programs"][0]
    need((respond is not None) == (fresh and saved is None and current["rule"] == coach.EXTERNAL),
         "COACH_MODE")
    need(sessions is None or (fresh and saved is None and current["rule"] in coach.RULES), "COACH_MODE")
    docs = {entry["record_sha256"]: doc for doc, entry in desk_bench.roster(source, items)}
    originals = programs(sources)
    old = originals[number - 1]
    positions, prompts, singles = _positions(panel, originals, number, candidate, docs, fresh, respond, saved,
                                              progress, sessions)
    selected = defaultdict(list)
    for i, item in enumerate(positions, 1):
        selected[item["record_sha256"]].append(i)
    rows = [_row(a, b, singles[p], selected[p]) for p, a, b in zip(docs, old["rows"], current["rows"], strict=True)]
    need(list(docs) == [r["record_sha256"] for r in rows], "COACH_POSITION")
    changes = [i for i, r in enumerate(rows, 1) if r["attention"] == "CHECK_CHANGE"]
    counts = {"records": len(rows), "unselected": sum(not r["positions"] for r in rows),
              "positions": dict(Counter(p["comparison"] for p in positions)),
              "changes": dict(Counter(r["change"] for r in rows)),
              "isolated": dict(Counter(b["change"] for r in rows for b in r["isolated_blocks"])),
              "attention": dict(Counter(r["attention"] for r in rows)),
              "supported_before": old["counts"]["supported"], "supported_after": current["counts"]["supported"],
              "gained": sum(r["before"]["status"] != "SUPPORTED" and r["after"]["status"] == "SUPPORTED"
                            for r in rows), "lost": sum(r["change"] == "LOST_SUPPORT" for r in rows)}
    report = {"schema": SCHEMA, "diagnosis_sha256": digest(panel), "program": number,
              "candidate_sha256": digest(candidate), "nonce": nonce, "mode": "RUN" if fresh else "IMPORT",
              "files": panel["files"], "counts": counts, "positions": positions, "rows": rows,
              "inspect": changes, "outside": [i for i in changes if not rows[i - 1]["positions"]],
              "supplements": prompts, "synthetic": True, "issuer_verified": False, "provider_requests": 0,
              "refund_attempts": 0, "writes_authorized": False,
              "review": panel["review"] or candidate["review"] or bool(changes)
              or any(r["attention"] != "TRACE" for r in rows)
              or any(p["comparison"] == "NOT_COMPARABLE" for p in positions)}
    need(len(canonical(report)) <= LIMIT, "REGRESSION_SIZE")
    if saved is not None:
        need(canonical(saved) == canonical(report), "REGRESSION_CHANGED")
    return report
