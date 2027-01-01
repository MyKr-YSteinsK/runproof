"""Find a small set of observed differences. Never run a candidate or replace the full review."""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import combinations

from . import desk_coach_compare as comparison
from .sources import canonical, digest, need

SCHEMA = "runproof-desk-diagnosis/v1"
MAX_PROGRAMS = 6
MAX_PAIRS = MAX_PROGRAMS * (MAX_PROGRAMS - 1) // 2
LIMIT = 4 << 20


@dataclass(frozen=True)
class _Choice:
    # The input order is canonical by record and question, independent of the program labels.
    indices: tuple = ()
    records: int = 0
    previous: int = 0
    shortest: int = 1
    ties: int = 1

    @property
    def cost(self):
        return len(self.indices), self.records, self.previous


def _keep(table, key, choice):
    """Count all shortest sets, and separately the ones tied on both secondary criteria."""
    old = table.get(key)
    if old is None or len(choice.indices) < len(old.indices):
        table[key] = choice
    elif len(choice.indices) == len(old.indices):
        best = min(old, choice, key=lambda x: (x.cost, x.indices))
        ties = old.ties + choice.ties if old.cost == choice.cost else best.ties
        table[key] = replace(best, shortest=old.shortest + choice.shortest, ties=ties)


def minimum(questions):
    """Exact set cover over at most 15 pairs. Questions of one record must be contiguous.

    A state retains the covered pairs and whether this record has already been charged.
    Every future suffix has the same incremental cost for paths in that state. On a new
    record the bit can be dropped. Iterating once per question counts sets, not permutations.
    """
    states = {(0, False): _Choice()}
    target = 0
    previous = None
    seen = set()
    masks = []
    for index, q in enumerate(questions):
        record = q["record_sha256"]
        if record != previous:
            need(record not in seen, "DIAGNOSIS_ORDER")
            seen.add(record)
            collapsed = {}
            for (covered, _), best in states.items():
                _keep(collapsed, (covered, False), best)
            states = collapsed
            previous = record
        mask = 0
        for pair in q["pairs"]:
            need(1 <= pair <= MAX_PAIRS, "DIAGNOSIS_PAIR")
            mask |= 1 << (pair - 1)
        need(mask, "DIAGNOSIS_PAIR")
        target |= mask
        masks.append(mask)
        for (covered, used), best in tuple(states.items()):
            if mask & ~covered:
                option = replace(best, indices=best.indices + (index,), records=best.records + int(not used),
                                 previous=best.previous + q["turn"] - 1)
                _keep(states, (covered | mask, True), option)
    final = {}
    for (covered, _), best in states.items():
        if covered == target:
            _keep(final, target, best)
    best = final[target]
    selected = []
    for index in best.indices:
        rest = 0
        for other in best.indices:
            if other != index:
                rest |= masks[other]
        lost = [p for p in questions[index]["pairs"] if not rest & (1 << (p - 1))]
        need(lost, "DIAGNOSIS_REDUNDANT")
        selected.append({"question": index + 1, "essential_for": lost})
    return {"selected": selected, "questions": len(selected), "records": best.records,
            "previous_steps": best.previous, "shortest_sets": best.shortest, "tied_sets": best.ties}


def single_questions(row):
    singles = {}
    for item in row["singles"] + ([row["missed"]] if row["missed"] else []):
        q = item["question"]
        key = q["turn"], item["visible_sha256"]
        need(key not in singles, "COACH_POSITION")
        singles[key] = item
    return singles


def history_digest(row, turn):
    # Compare() has already checked every prior business view and action in order.
    return digest([[s["paper"]["questions"][0]["view"], s["response"]["answers"][0]["action"]]
                   for s in row["test"]["steps"][:turn - 1]])


def _observations(a, b):
    diff = comparison.compare(a, b)
    point = diff.get("first_change")
    if point:
        point["history_sha256"] = history_digest(a, point["turn"])
    first, second = single_questions(a), single_questions(b)
    changes, shared_blocks = [], []
    shared = first.keys() & second.keys()
    for turn, pin in sorted(shared):
        x, y = first[turn, pin], second[turn, pin]
        need(canonical(x["question"]["view"]) == canonical(y["question"]["view"]), "COACH_POSITION")
        left, right = x["reply"]["action"], y["reply"]["action"]
        if left != right:
            changes.append({"turn": turn, "visible_sha256": pin, "before": left, "after": right,
                            "before_missed": x is a["missed"], "after_missed": y is b["missed"]})
        elif x["result"]["status"] == y["result"]["status"] == "BLOCKED":
            shared_blocks.append({"turn": turn, "visible_sha256": pin, "action": left,
                                  "before_missed": x is a["missed"], "after_missed": y is b["missed"]})
    # A shared rejection is important precisely because it cannot distinguish the programs.
    common = None
    if not point and a["test"] and a["test"]["status"] == b["test"]["status"] == "BLOCKED":
        steps = a["test"]["steps"]
        common = {"turn": len(steps), "action": steps[-1]["response"]["answers"][0]["action"],
                  "reason": a["test"]["reason"]}
    return {**diff, "single_changes": changes, "shared_singles": len(shared),
            "shared_block": common, "shared_single_blocks": shared_blocks}


def _pair(programs, a, b):
    rows = [_observations(x, y) for x, y in zip(programs[a]["rows"], programs[b]["rows"], strict=True)]
    counts = Counter(r["finding"] for r in rows)
    missing = any(not row["test"] or row["test"]["status"] == "GAP"
                  for index in (a, b) for row in programs[index]["rows"])
    if any(r.get("first_change") for r in rows):
        kind = "CONVERSATION"
    elif any(r["single_changes"] for r in rows):
        kind = "ISOLATED"
    elif counts["UNLOCATED"] == len(rows):
        kind = "UNLOCATED"
    elif missing:
        kind = "INCOMPLETE"
    else:
        kind = "NO_DIFFERENCE"
    return {"before": a + 1, "after": b + 1, "kind": kind, "rows": rows, "counts": dict(counts),
            "shared_blocks": sum(r["shared_block"] is not None for r in rows),
            "shared_single_blocks": sum(len(r["shared_single_blocks"]) for r in rows)}


def _questions(pairs):
    """A later isolated answer may not stand in for two different live actions."""
    slots = {}
    options = defaultdict(list)
    for number, pair in enumerate(pairs, 1):
        for row in pair["rows"]:
            record = row["record_sha256"]
            slots[record] = row["slots"]
            if pair["kind"] == "CONVERSATION" and row.get("first_change"):
                p = row["first_change"]
                options[record, p["turn"], "CONVERSATION", p["history_sha256"], p["visible_sha256"]].append(number)
            elif pair["kind"] == "ISOLATED":
                for p in row["single_changes"]:
                    options[record, p["turn"], "ISOLATED", None, p["visible_sha256"]].append(number)
    return [{"record_sha256": record, "slots": slots[record], "turn": turn, "kind": kind,
             "history_sha256": history, "visible_sha256": view, "pairs": covered}
            for (record, turn, kind, history, view), covered in sorted(options.items())]


def build(sources):
    """Accept fully replayed sources only. Do not use rule names as program identities."""
    need(1 <= len(sources) <= MAX_PROGRAMS, "DIAGNOSIS_COUNT")
    first = sources[0]
    programs = [p for source in sources for p in source["programs"]]
    need(2 <= len(programs) <= MAX_PROGRAMS and
         (len(sources) == 1 or len(sources) == len(programs)), "DIAGNOSIS_COUNT")
    need(all(canonical(s["origin"]) == canonical(first["origin"]) for s in sources), "COACH_DIFFERENT_LAB")
    need(len({s["round"] for s in sources}) == len(sources), "COACH_DUPLICATE")
    pairs = [_pair(programs, i, j) for i, j in combinations(range(len(programs)), 2)]
    questions = _questions(pairs)
    plan = minimum(questions)
    counts = Counter(pair["kind"] for pair in pairs)
    result = {"schema": SCHEMA, "origin_sha256": first["origin"]["sha256"],
              "sources": [digest(s) for s in sources], "files": first["files"],
              "programs": [{"rule": p["rule"], "counts": p["counts"],
                            "outcomes": dict(Counter(r["test"]["status"] if r["test"] else "UNLOCATED"
                                                     for r in p["rows"]))} for p in programs],
              "pairs": pairs, "counts": dict(counts), "questions": questions, "plan": plan,
              "review": any(s["review"] for s in sources), "synthetic": True, "issuer_verified": False,
              "provider_requests": 0, "refund_attempts": 0, "writes_authorized": False}
    need(len(canonical(result)) <= LIMIT, "DIAGNOSIS_SIZE")
    return result
