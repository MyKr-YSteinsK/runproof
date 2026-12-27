"""Explain a shift using positions in the sender's register, never inferred timestamps or votes."""
from collections import defaultdict

from . import config_history, ticket
from .sources import digest, read

# A locator is slot.revision.field. All indices (including row numbers) start at one.
FOLLOW_UP = {
    **ticket.NEXT,
    "REQUEST_CONFLICT": "recheck_intent", "ORIGIN_CONFLICT": "recheck_origin",
    "PIN_CONFLICT": "recover_pinned_original", "FORKED_REVISION": "recheck_lineage",
    "TRANSACTION_CONFLICT": "reconcile_transaction", "STATE_CONFLICT": "compare_snapshots",
    "CURRENT_VERSION_CONFLICT": "recheck_current_version",
    "CONFIG_ORIGINALS_REQUIRED": "recheck_config_history",
    "MISFILED_STATE": "check_misfiled_state",
    "PROPOSAL_HELD": "review_proposal",
}


def identity(request):
    return request["kind"] + ":" + request["id"]


def positions(packets):
    for slot, packet in enumerate(packets, 1):
        if packet is not None:
            yield slot, packet["entries"]


def active(packets):
    """Only an exact, verified proper prefix can be superseded. A fork retains both leaves."""
    paths = {slot: tuple(digest(item) for item in entries) for slot, entries in positions(packets)}
    prefixes = {path[:end] for path in paths.values() for end in range(1, len(path))}
    return {slot for slot, path in paths.items() if path not in prefixes}


def facts(item):
    """Fields available for citation. Unmatched original exports never supply a receipt."""
    source = item["source"]
    result = {"request": source["request"], "state": source["state"],
              "receipts": None if source["receipts"] is None else len(source["receipts"]),
              "original": read(source, "original"), "proposal": item["report"]["proposal"],
              "origin": item["origin"], "pin": source["original_sha256"],
              "revision": {"sha256": digest(item), "changed": item["changed"]}}
    for n, row in enumerate(source["receipts"] or (), 1):
        result[f"row{n}"] = row
    return result


def references(item):
    seen = set()
    for field, value in facts(item).items():
        if field.startswith("row"):
            if digest(value) not in seen:
                yield field, value
                seen.add(digest(value))
        elif field == "original" and "row" in value:
            yield field, value["row"]


def local_pointers(item, code):
    """Name the observed obstruction, including the other side of a contradiction."""
    source = item["source"]
    req, state = source["request"], source["state"]
    rows = list(references(item))
    own = [(k, r) for k, r in rows if r["id"] == req["id"] or k == "original"]
    if code in ("NO_READBACK", "NO_CLOSURE"):
        return ["state"]
    if code in ("WRONG_STATE", "VERSION_MISMATCH", "AMOUNT_MISMATCH"):
        return ["request", "state"]
    if code == "NO_RECEIPT_INDEX":
        return ["receipts"]
    if code in ("MISSING_ORIGINAL", "WRONG_EXPORT"):
        return ["pin", "original"]
    if code in ("WRONG_REQUEST", "NO_RECEIPT"):
        return ["request", *([k for k, _ in rows] or ["receipts"])]
    if code == "RECEIPT_MISMATCH":
        return ["request", *(k for k, r in own if any(req[f] != r[f] for f in ("id", "target", "value")))]
    if code == "MULTIPLE_RECEIPTS":
        first = {}
        for k, row in own:
            first.setdefault(row["ref"], k)
        return list(first.values())
    if code == "REUSED_RECEIPT":
        refs = {r["ref"] for _, r in own} & {r["ref"] for k, r in rows if (k, r) not in own}
        return [k for k, r in rows if r["ref"] in refs]
    if code == "ROLLBACK_CONFLICT":
        return ["state", *(k for k, _ in rows), *(["original"] if source["original_sha256"] else []),
                *(["request"] if state["before"] != state["current"] else [])]
    if code == "PROPOSAL_HELD":
        return ["proposal", "state", "receipts", *(["original"] if source["original_sha256"] else [])]
    raise ValueError("UNKNOWN_FINDING")


class Case:
    def __init__(self, request):
        self.key = identity(request)
        self.slots = []
        self.heads = []
        self.issues = {}
        self.observations = {}
        self.support = []
        self.supported_sources = set()
        self.captures = {}
        self.outcome = None

    def flag(self, code, *locators):
        points = self.issues.setdefault(code, {})
        points.update(dict.fromkeys(locators))

    def observe(self, code, value, locator):
        first, at = self.observations.setdefault(code, (value, locator))
        if value != first:
            self.flag(code, at, locator)

    def inspect(self, slot, entries):
        self.heads.append(slot)
        item = entries[-1]
        prefix = f"{slot}.{len(entries)}."
        report, src = item["report"], item["source"]
        req, state, origin = src["request"], src["state"], item["origin"]
        self.observe("REQUEST_CONFLICT", req, prefix + "request")
        if origin:
            anchor = ((origin["manifest_sha256"], origin["turn"], origin["events_sha256"])
                      if req["kind"] == "refund" else origin["intent_sha256"])
            self.observe("ORIGIN_CONFLICT", anchor, prefix + "origin")
            for row in config_history.registered(entries):
                rev = row["revision"]
                # A v1 projection has no content digest for the observed
                # version. Two different captures cannot vouch for each other.
                self.captures.setdefault(digest(entries[rev - 1]["origin"]), f"{slot}.{rev}.origin")
        if src["original_sha256"]:
            self.observe("PIN_CONFLICT", src["original_sha256"], prefix + "pin")
        if state and state["id"] == req["id"] and state["target"] == req["target"]:
            if state["transaction"] != "unknown":
                self.observe("TRANSACTION_CONFLICT", state["transaction"], prefix + "state")
            self.observe("STATE_CONFLICT", state["before"], prefix + "state")
            if state["transaction"] == "committed" and req["kind"] == "config":
                self.observe("CURRENT_VERSION_CONFLICT", state["current"], prefix + "state")
        codes = report["assessment"]["authority"]["issues"]
        if not codes and report["assessment"]["review"]:
            codes = ["PROPOSAL_HELD"]
        for code in codes:
            self.flag(code, *(prefix + k for k in local_pointers(item, code)))
        if not codes and report["source_sha256"] not in self.supported_sources:
            self.supported_sources.add(report["source_sha256"])
            self.outcome = item["handoff"]
            self.support.append(prefix + "state")
            if state["transaction"] == "rolled_back":
                self.support.append(prefix + "receipts")
            else:
                self.support.extend(prefix + k for k, row in references(item) if row["id"] == req["id"])

    def result(self):
        if len(self.captures) > 1 and not self.issues:
            self.flag("CONFIG_ORIGINALS_REQUIRED", *self.captures.values())
        findings = [{"code": code, "at": list(at)} for code, at in self.issues.items()]
        if findings:
            nxt = list(dict.fromkeys(FOLLOW_UP[k] for k in self.issues))
            if "recover_pinned_original" in nxt or "recheck_receipts" in nxt:
                nxt = [k for k in nxt if k != "request_own_receipt"]
            disposition = {"status": "manual_review", "next": nxt}
        else:
            disposition = self.outcome
        return {"key": self.key, "slots": self.slots, "heads": self.heads, "findings": findings,
                **disposition, "support": self.support if not findings else []}


def conflicting_readbacks(left, right):
    # Unknown is a gap. It cannot, by itself, contradict a confirmed result.
    if left["target"] != right["target"] or left["before"] != right["before"]:
        return True
    return "unknown" not in (left["transaction"], right["transaction"]) and left != right


def summarize(packets):
    """Caller has verified every packet against the manifest and replayed its revision chain."""
    cases, branches, by_reference, by_owner = {}, defaultdict(list), defaultdict(list), defaultdict(list)
    states, misplaced = defaultdict(list), defaultdict(list)
    heads = active(packets)
    for slot, entries in positions(packets):
        item = entries[-1]
        request = item["source"]["request"]
        key = identity(request)
        case = cases.setdefault(key, Case(request))
        case.slots.append(slot)
        if slot not in heads:
            continue
        case.inspect(slot, entries)
        branches[digest(entries[0])].append((case, slot, entries))
        state = item["source"]["state"]
        if state:
            owner = request["kind"] + ":" + state["id"]
            (states if owner == key else misplaced)[owner].append((state, f"{slot}.{len(entries)}.state"))
        for field, row in references(item):
            where = f"{slot}.{len(entries)}.{field}"
            owner = request["kind"] + ":" + row["id"]
            record = (case, owner, row, where)
            by_reference[request["kind"], row["ref"]].append(record)
            by_owner[owner].append(record)
    for leaves in branches.values():
        if len(leaves) > 1:
            case = leaves[0][0]
            case.flag("FORKED_REVISION", *(f"{slot}.{len(path)}.revision" for _, slot, path in leaves))
    # A mismatched read can dispute another record but must never supply a missing confirmation.
    for key, extra in misplaced.items():
        for state, at in extra:
            for other, where in states.get(key, []):
                if conflicting_readbacks(state, other):
                    cases[key].flag("MISFILED_STATE", where, at)
    for records in by_reference.values():
        if len({record[1] for record in records}) > 1:
            # A foreign row might also affect its owner's case. Flag both, even across files.
            affected = {c for c, *_ in records} | {cases[o] for _, o, *_ in records if o in cases}
            for case in affected:
                # One concrete pair per reference and affected case, not a quadratic
                # checklist of every other operator's identical copies.
                own = next((r for r in records if r[1] == case.key), None)
                here = own or next(r for r in records if r[0] == case)
                other = next(r for r in records if r[1] != here[1])
                case.flag("REUSED_RECEIPT", *(r[3] for r in records if r is here or r is other))
    for owner, records in by_owner.items():
        if owner not in cases:
            continue
        case = cases[owner]
        req, at = case.observations["REQUEST_CONFLICT"]
        distinct = {}
        for _, _, row, point in records:
            if any(row[k] != req[k] for k in ("target", "value")):
                case.flag("RECEIPT_MISMATCH", at, point)
            distinct.setdefault(row["ref"], point)
        if len(distinct) > 1:
            case.flag("MULTIPLE_RECEIPTS", *distinct.values())
        # A roll-back may be contradicted by a row filed under another request.
        for slot in case.heads:
            entries = packets[slot - 1]["entries"]
            state = entries[-1]["source"]["state"]
            if state and state["transaction"] == "rolled_back" and state["id"] == req["id"]:
                case.flag("ROLLBACK_CONFLICT", f"{slot}.{len(entries)}.state", *(p for *_, p in records))
    results = [case.result() for case in cases.values()]
    return sorted(results, key=lambda row: (row["status"] != "manual_review", row["slots"][0]))
