"""Explain a shift using positions in the sender's register, never inferred timestamps or votes."""
from collections import defaultdict

from . import ticket
from .sources import digest, read

# A locator is slot.revision.field. All indices (including row numbers) start at one.
FOLLOW_UP = {
    **ticket.NEXT,
    "REQUEST_CONFLICT": "recheck_intent", "ORIGIN_CONFLICT": "recheck_origin",
    "PIN_CONFLICT": "recover_pinned_original", "FORKED_REVISION": "recheck_lineage",
    "TRANSACTION_CONFLICT": "reconcile_transaction", "STATE_CONFLICT": "compare_snapshots",
    "CURRENT_VERSION_CONFLICT": "recheck_current_version",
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
    for field, value in facts(item).items():
        if field.startswith("row"):
            yield field, value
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
        return list({r["ref"]: k for k, r in own}.values())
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
        if src["original_sha256"]:
            self.observe("PIN_CONFLICT", src["original_sha256"], prefix + "pin")
        if state and state["id"] == req["id"] and state["target"] == req["target"]:
            self.observe("TRANSACTION_CONFLICT", state["transaction"], prefix + "state")
            self.observe("STATE_CONFLICT", state["before"], prefix + "state")
            if state["transaction"] == "committed" and req["kind"] == "config":
                self.observe("CURRENT_VERSION_CONFLICT", state["current"], prefix + "state")
        codes = report["assessment"]["authority"]["issues"]
        if not codes and report["assessment"]["review"]:
            codes = ["PROPOSAL_HELD"]
        for code in codes:
            self.flag(code, *(prefix + k for k in local_pointers(item, code)))
        if not codes:
            self.outcome = item["handoff"]
            self.support.append(prefix + "state")
            if state["transaction"] == "rolled_back":
                self.support.append(prefix + "receipts")
            else:
                seen = set()
                for k, row in references(item):
                    if row["id"] == req["id"] and (k == "original" or digest(row) not in seen):
                        self.support.append(prefix + k)
                        seen.add(digest(row))

    def result(self):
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


def summarize(packets):
    """Caller has verified every packet against the manifest and replayed its revision chain."""
    cases, branches, by_reference, by_owner = {}, defaultdict(list), defaultdict(list), defaultdict(list)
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
    for records in by_reference.values():
        if len({record[1] for record in records}) > 1:
            # A foreign row might also affect its owner's case. Flag both, even across files.
            affected = {c for c, *_ in records} | {cases[o] for _, o, *_ in records if o in cases}
            for case in affected:
                case.flag("REUSED_RECEIPT", *(p for *_, p in records))
    for owner, records in by_owner.items():
        if owner not in cases:
            continue
        case = cases[owner]
        req, at = case.observations["REQUEST_CONFLICT"]
        for _, _, row, point in records:
            if any(row[k] != req[k] for k in ("target", "value")):
                case.flag("RECEIPT_MISMATCH", at, point)
            case.observe("MULTIPLE_RECEIPTS", row["ref"], point)
        # A roll-back may be contradicted by a row filed under another request.
        for slot in case.heads:
            entries = packets[slot - 1]["entries"]
            state = entries[-1]["source"]["state"]
            if state and state["transaction"] == "rolled_back" and state["id"] == req["id"]:
                case.flag("ROLLBACK_CONFLICT", f"{slot}.{len(entries)}.state", *(p for *_, p in records))
    results = [case.result() for case in cases.values()]
    return sorted(results, key=lambda row: (row["status"] != "manual_review", row["slots"][0]))
