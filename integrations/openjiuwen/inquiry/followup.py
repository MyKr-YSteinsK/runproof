"""A second look at masked observations. No report, correct answer or action authority crosses this boundary."""
from .sources import canonical

TOOL = "shift_related_facts"
MODES = ("related", "all")
MAX_BYTES = 12000  # Leave space for the envelope in the existing 16 KiB worker pipe.
MAX_POINTS = 96


def selected(mode, active_count, first):
    if not first:
        return False
    return mode == "all" or (mode == "related" and active_count > 1)


def project(sheet, selection):
    """Reveal only this request's active observations. Never silently sample a long record."""
    points = {}
    for at, value in sheet["facts"].items():
        slot, revision, field = at.split(".")
        if int(slot) not in selection["heads"]:
            continue
        if field in ("request", "state", "receipts") or field.startswith("row"):
            points[at] = value
        elif field in ("pin", "original") and sheet["facts"][f"{slot}.{revision}.pin"] is not None:
            points[at] = value
    if len(points) > MAX_POINTS or len(canonical(points)) > MAX_BYTES:
        return {"limited": True, "facts": {}}
    return {"limited": False, "facts": points}


def refine(first, observation):
    """Propose additional reasons for the existing hold. Only cite a comparison with both sides visible."""
    facts = observation["facts"]
    if observation["limited"]:
        return first
    findings = set(first["findings"])
    # Rebuild state citations from their comparisons. An extra agreeing snapshot
    # does not establish a second contradiction. Keep the actual receipt positions.
    citations = {p for p in first["citations"] if not p.endswith(".state")}

    def flag(reason, *points):
        findings.add(reason)
        citations.update(points)

    anchors, owners, other = {}, {}, {}

    def compare(reason, observed, point):
        prior, position = anchors.setdefault(reason, (observed, point))
        if observed != prior:
            flag(reason, position, point)
    # Use the numeric register order regardless of JSON key ordering in the SDK pipe.
    stems = sorted((k[:-7] for k in facts if k.endswith(".request")),
                   key=lambda stem: int(stem.split(".")[0]))
    primary = stems[0] + "request"
    for stem in stems:
        request, state = stem + "request", stem + "state"
        req, snap = facts[request], facts[state]
        if req != facts[primary]:
            flag("REQUEST_CONFLICT", primary, request)
        if not snap:
            flag("NO_READBACK", state)
        elif any(req[k] != snap[k] for k in ("id", "target")):
            flag("WRONG_STATE", request, state)
        else:
            compare("STATE_CONFLICT", snap["before"], state)
            if snap["transaction"] == "unknown":
                flag("NO_CLOSURE", state)
            else:
                compare("TRANSACTION_CONFLICT", snap["transaction"], state)
                if req["kind"] == "config" and snap["transaction"] == "committed":
                    compare("CURRENT_VERSION_CONFLICT", snap["current"], state)
        count = facts[stem + "receipts"]
        if count is None:
            flag("NO_RECEIPT_INDEX", stem + "receipts")
        pin = stem + "pin"
        if pin in facts:
            compare("PIN_CONFLICT", facts[pin], pin)
        proof = facts.get(stem + "original")
        if proof and proof["file"] in ("missing", "different_export"):
            reason = "MISSING_ORIGINAL" if proof["file"] == "missing" else "WRONG_EXPORT"
            flag(reason, stem + "pin", stem + "original")
        rows = {}
        if proof and "row" in proof:
            rows[stem + "original"] = proof["row"]
        seen = set()
        for n in range(1, (count or 0) + 1):
            point = stem + f"row{n}"
            value = canonical(facts[point])
            if value not in seen:
                rows[point] = facts[point]
                seen.add(value)
        # Each ticket may independently show the same receipt shared with
        # another request. Cite the distinct local rows in each such ticket.
        matched, foreign = {}, {}
        for point, row in rows.items():
            own = row["id"] == req["id"]
            (owners if own else other).setdefault(row["ref"], point)
            if own and any(row[k] != facts[primary][k] for k in ("target", "value")):
                flag("RECEIPT_MISMATCH", primary, point)
            if own or point == stem + "original":
                matched.setdefault(row["ref"], []).append(point)
                if any(row[k] != req[k] for k in ("id", "target", "value")):
                    flag("RECEIPT_MISMATCH", request, point)
            else:
                foreign.setdefault(row["ref"], []).append(point)
        for ref in matched.keys() & foreign.keys():
            flag("REUSED_RECEIPT", *matched[ref], *foreign[ref])
        if not snap:
            continue
        if snap["transaction"] == "committed":
            if not matched:
                if rows:
                    flag("WRONG_REQUEST", request, *rows)
                else:
                    flag("NO_RECEIPT", request, stem + "receipts")
            if req["kind"] == "config" and snap["current"] < req["value"]:
                flag("VERSION_MISMATCH", request, state)
            if req["kind"] == "refund" and snap["current"] - snap["before"] != req["value"]:
                flag("AMOUNT_MISMATCH", request, state)
        if snap["transaction"] == "rolled_back":
            if snap["id"] == req["id"]:
                citations.add(state)
            if rows or proof:
                flag("ROLLBACK_CONFLICT", state, *rows)
                if proof:
                    citations.add(stem + "original")
            if snap["current"] != snap["before"]:
                flag("ROLLBACK_CONFLICT", state, request)
    if len(owners) > 1:
        flag("MULTIPLE_RECEIPTS", *owners.values())
    for ref in owners.keys() & other.keys():
        flag("REUSED_RECEIPT", owners[ref], other[ref])
    return {**first, "findings": sorted(findings), "citations": sorted(citations)}
