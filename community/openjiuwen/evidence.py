"""Bind Evidence Desk's three pinned tools to a trusted register and actual file positions."""
from dataclasses import dataclass
import re

if __package__:
    from . import refund_ledger as ledger
else:
    import refund_ledger as ledger

need, encode, digest = ledger.need, ledger.encode, ledger.digest
TOOLS = {
    "request": ledger.TOOLS["request"],
    "changes": ("handover", "rp_evi_changes", "DroppedReferences"),
    "reconcile": ("handover", "rp_evi_reconcile", "SupplementCheck"),
}
MAX_FILES, MAX_ROUNDS = 32, 5
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SCHEMA = "runproof-original-handover/v1"


def check_projection(case):
    """Do not let an SDK caller accidentally pass a register or a complete inbox."""
    need(type(case) is dict and set(case) == {"references", "available", "received"}, "PROJECTION")
    rows = load_rows(encode({"references": case["references"]}))
    allowed = set()
    for i, (slot, owner, old, new) in enumerate(rows, 1):
        need(slot == f"r{i}" and re.fullmatch(r"d(?:[1-9]|1[0-6])|unknown", owner), "ALIAS")
        allowed.update(old + new)
    held = set()
    for pins in (case["available"], case["received"]):
        need(type(pins) is list and all(type(x) is str and x in allowed for x in pins), "UNREGISTERED")
        need(pins == sorted(set(pins)) and held.isdisjoint(pins), "DUPLICATE_DELIVERY")
        held.update(pins)


def next_query(case, results):
    """Query only the selected register. Even digests of unrelated deliveries stay local."""
    references = case["references"]
    available = case["available"]
    received = case["received"]
    if "request" not in results:
        return "request", {"references": references, "available": available}
    if "changes" not in results and any(set(old) != set(new) for _, _, old, new in references):
        return "changes", {"references": references, "available": available + received}
    if "reconcile" not in results and received:
        requested = {row["sha256"] for row in results["request"]["requests"]}
        need(set(received) <= requested, "NOT_REQUESTED")
        return "reconcile", case
    return None


def load_rows(raw):
    doc = ledger.plugins.decode(raw)
    need(set(doc) == {"references"}, "REGISTER_FIELDS")
    rows = doc["references"]
    need(type(rows) is list and 1 <= len(rows) <= 16, "ROW_COUNT")
    names, claims = set(), []
    for number, row in enumerate(rows, 1):
        reason = f"REGISTER_ROW_{number}"
        need(type(row) is list and len(row) == 4, reason)
        slot, owner, old, new = row
        need(all(isinstance(x, str) and LABEL.fullmatch(x) for x in (slot, owner)), reason)
        need(slot not in names and (old or new), reason)
        names.add(slot)
        for group in (old, new):
            need(type(group) is list and all(type(x) is str and ledger.PIN.fullmatch(x) for x in group), reason)
            need(len(set(group)) == len(group), reason)
            claims.extend(group)
    # Leave space for three real plugin replies in a single 16 KiB SDK frame.
    need(len(set(claims)) <= 16 and len(claims) <= 64, "REGISTER_LIMIT")
    return rows


@dataclass(frozen=True)
class Register:
    sha256: str
    selected: list
    references: list
    numbers: dict
    owners: dict
    locations: dict
    wanted: set

    @classmethod
    def load(cls, raw, expected, slots):
        need(digest(raw) == expected, "WRONG_REGISTER")
        rows = load_rows(raw)
        need(slots and len(set(slots)) == len(slots) and set(slots) <= {r[0] for r in rows}, "TARGET")
        selected, refs, numbers, owners, locations, wanted = [], [], {}, {}, {}, set()
        aliases = {}
        for i, (slot, owner, old, new) in enumerate(rows, 1):
            for pin in set(old + new):
                owners.setdefault(pin, set()).add("unknown" if owner.lower() == "unknown" else owner)
                locations.setdefault(pin, []).append(i)
            if slot not in slots:
                continue
            selected.append({"row": i, "slot": slot})
            wanted.update(old + new)
            alias = "unknown" if owner.lower() == "unknown" else aliases.setdefault(owner, f"d{len(aliases)+1}")
            n = len(selected)
            numbers[n] = i
            refs.append([f"r{n}", alias, old, new])
        return cls(expected, selected, refs, numbers, owners, locations, wanted)

    def classify(self, files):
        positions, first = [], {}
        for i, pin in enumerate(files, 1):
            match = pin in self.wanted
            rows = self.locations.get(pin, [])
            if match:
                rows = [r for r in rows if r in self.numbers.values()]
            role = "MATCH" if match else "OTHER_SLOT" if rows else "UNLISTED"
            positions.append({"position": i, "kind": role, "rows": rows, "copy_of": first.get(pin),
                              "sha256": pin if match else None})
            first.setdefault(pin, i)
        return positions

    def query(self, files, first):
        held = set(files[:first]) & self.wanted
        received = (set(files[first:]) & self.wanted) - held
        return {"references": self.references, "available": sorted(held), "received": sorted(received)}

    def missing(self, item):
        pin = item["sha256"]
        owners = self.owners[pin]
        # Selection must not hide conflicting custody elsewhere in this same trusted register.
        route = len(owners) == 1 and "unknown" not in owners and item["ask"] is not None
        return {"sha256": pin, "rows": [self.numbers[i] for i in item["rows"]],
                "ask": next(iter(owners)) if route else None,
                "hold": None if route else "CONFLICT" if len(owners - {"unknown"}) > 1 else "UNKNOWN"}


def requests(missing):
    groups = {}
    for item in missing:
        if item["ask"]:
            groups.setdefault(item["ask"], []).append(item["sha256"])
    return {f"request-{i:02}.json": {"schema": "runproof-original-request/v1", "to": owner,
                                   "sha256": groups[owner], "writes_authorized": False}
            for i, owner in enumerate(sorted(groups), 1)}


def evaluate(register, files, first_count, dispatch=None):
    case = register.query(files, first_count)
    recorded = dispatch(ledger.plugins.decode(encode(case))) if dispatch else None
    trace = ledger.replay(case, tools=TOOLS, query_for=next_query)
    if dispatch:
        need(encode(recorded) == encode(trace), "SDK_DISAGREEMENT")
    results = {entry["tool"]: entry["result"] for entry in trace}
    initial = results["rp_evi_request"]["requests"]
    rows = results.get("rp_evi_reconcile", {}).get("remaining", initial)
    missing = [register.missing(row) for row in rows]
    omissions = results.get("rp_evi_changes", {}).get("omitted", [])
    omitted = [{"sha256": item["sha256"], "rows": [register.numbers[i] for i in item["rows"]],
                "on_hand": item["on_hand"]} for item in omissions]
    items = register.classify(files)
    need({m["sha256"] for m in missing} == register.wanted - set(files), "PLUGIN_INVENTORY")
    review = bool(missing or omitted or any(i["kind"] != "MATCH" for i in items))
    return {"items": items, "missing": missing, "omitted": omitted, "requests": requests(missing), "trace": trace,
            "review": review, "complete": not missing, "files_sha256": digest(encode(files))}


def advance(register, files, previous=None, *, dispatch=None):
    """Previous is always rebuilt by replay before accepting any additional bytes."""
    history = previous["rounds"] if previous else []
    need(len(history) < MAX_ROUNDS and len(files) <= MAX_FILES, "LIMIT")
    start = history[-1]["through"] if history else 0
    if previous:
        need(start < len(files) and previous["missing"], "NO_PENDING_DELIVERY")
        need(previous["files_sha256"] == digest(encode(files[:start])), "INVENTORY_CHANGED")
        need(previous["register_sha256"] == register.sha256 and previous["target"] == register.selected,
             "TARGET_CHANGED")
    result = evaluate(register, files, history[0]["through"] if history else len(files), dispatch)
    step = {"through": len(files), "added": len({x for x in files[start:] if x in register.wanted} - set(files[:start])),
            "missing": len(result["missing"]), "review": result["review"]}
    return {"schema": SCHEMA, "register_sha256": register.sha256, "target": register.selected,
            "previous_sha256": digest(encode(previous)) if previous else None, "rounds": history + [step],
            "issuer_verified": False, "writes_authorized": False, "provider_requests": 0, **result}


def rebuild(register, files, saved):
    need(saved.get("schema") == SCHEMA, "REPORT_TYPE")
    need(saved.get("register_sha256") == register.sha256 and saved.get("target") == register.selected,
         "TARGET_CHANGED")
    need(digest(encode(files)) == saved.get("files_sha256"), "INVENTORY_CHANGED")
    rounds = saved.get("rounds")
    need(type(rounds) is list and 1 <= len(rounds) <= MAX_ROUNDS, "ROUNDS")
    prior = None
    for step in rounds:
        need(type(step) is dict and type(step.get("through")) is int and 0 <= step["through"] <= len(files), "ROUND")
        prior = advance(register, files[:step["through"]], prior)
    need(rounds[-1]["through"] == len(files) and encode(prior) == encode(saved), "REPORT_MISMATCH")
    return prior
