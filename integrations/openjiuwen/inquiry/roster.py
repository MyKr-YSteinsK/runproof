"""Compare received tickets with a separately pinned upstream inventory, never with a vote."""
from collections import defaultdict
import re

from . import conflicts, imports, shift, ticket
from .sources import PIN, canonical, digest, fields, need

FORMAT = "runproof-shift-roster/v1"
REPORT = "runproof-shift-coverage/v1"
MAX_ROSTER = 32768
MAX_BATCHES = 4
MAX_CONFIG = 24
MAX_TURNS = 36


def _pin(value):
    return isinstance(value, str) and PIN.fullmatch(value)


def verify(roster, expected):
    """Structural and digest check only. Rebuild from the originals to confirm provenance."""
    fields(roster, "format", "manifest", "turns", "items", "writes_authorized")
    turns, manifest, items = roster["turns"], roster["manifest"], roster["items"]
    need(roster["format"] == FORMAT and roster["writes_authorized"] is False and
         type(turns) is int and 0 <= turns <= MAX_TURNS and
         (_pin(manifest) if turns else manifest is None) and
         type(items) is list and 1 <= len(items) and 0 <= len(items) - turns <= MAX_CONFIG, "INVALID_ROSTER")
    for n, item in enumerate(items, 1):
        fields(item, "key", "kind", "turn", "evidence", "origin", "ticket")
        kind = "refund" if n <= turns else "config"
        need(type(item["key"]) is str and re.fullmatch(kind + r":R-[A-F0-9]{20}", item["key"]) and
             all(_pin(item[k]) for k in ("evidence", "origin", "ticket")), "INVALID_ROSTER")
        if n <= turns:
            need(item["kind"] == "events" and type(item["turn"]) is int and item["turn"] == n, "INVALID_ROSTER")
        else:
            need(item["kind"] in ("intent", "snapshot") and item["turn"] is None, "INVALID_ROSTER")
    need(len({r["key"] for r in items[:turns]}) == turns and
         all(len({r[k] for r in items}) == len(items) for k in ("origin", "ticket")), "REPEATED_SOURCE")
    need(len(canonical(roster)) <= MAX_ROSTER and digest(roster) == expected, "WRONG_ROSTER")
    return items


def _split(packets):
    group, size = [], 0
    for packet in packets:
        count = len(canonical(packet))
        if group and (len(group) == shift.MAX_FILES or size + count > shift.MAX_INPUT):
            yield shift.send(group)[0]
            group, size = [], 0
        group.append(packet)
        size += count
    if group:
        yield shift.send(group)[0]


def assemble(sources):
    """Caller has projected pinned originals. Keep no raw order, request body or machine path."""
    items, packets = [], []
    manifest, turns = None, 0
    for doc, origin in sources:
        packet = ticket.issue(doc, origin=origin)
        if origin["kind"] == "refund":
            turns += 1
            manifest = manifest or origin["manifest_sha256"]
            need(manifest == origin["manifest_sha256"], "DIFFERENT_SESSION")
            kind, pin = "events", origin["events_sha256"]
        else:
            kind = "snapshot" if origin["snapshot_sha256"] else "intent"
            pin = origin["snapshot_sha256"] or origin["intent_sha256"]
        items.append({"key": conflicts.identity(doc["request"]), "kind": kind, "turn": origin.get("turn"),
                      "evidence": pin, "origin": digest(origin), "ticket": digest(packet)})
        packets.append(packet)
    roster = {"format": FORMAT, "manifest": manifest, "turns": turns, "items": items, "writes_authorized": False}
    verify(roster, digest(roster))
    groups = list(_split(packets))
    need(len(groups) <= MAX_BATCHES, "TOO_MANY_BATCHES")
    return roster, groups


def prepare(session, saves):
    need(len(saves) <= MAX_CONFIG and all(len(s) in (2, 4) for s in saves), "CONFIG_SOURCES")
    need(session or saves, "NO_SOURCES")
    original = imports.refund_session(*session) if session else []
    if session:
        need(0 < len(original) <= MAX_TURNS, "TURN_RANGE")
    return assemble(original + [imports.config(*s) for s in saves])


def _collect(pairs):
    """Global slot numbers have a stable translation to batch.file, even across holes and copies."""
    need(1 <= len(pairs) <= MAX_BATCHES, "TOO_MANY_BATCHES")
    need(all(_pin(pin) for _, pin in pairs), "WRONG_REGISTER")
    need(len({pin for _, pin in pairs}) == len(pairs), "REPEATED_REGISTER")
    groups, slots, packets, copies = [], {}, [], []
    missing, seen, held = defaultdict(list), {}, set()
    for group, (raw, pin) in enumerate(pairs, 1):
        batch = shift.verify(raw, pin)
        report = batch["report"]
        held.update(c["key"] for c in report["cases"] if c["status"] == "manual_review")
        groups.append({"batch": digest(batch), "register": pin, "pending": report["pending"],
                       "registered": len(batch["packets"])})
        for slot, packet in enumerate(batch["packets"], 1):
            path = f"{group}.{slot}"
            slots[len(packets) + 1] = path
            sha = batch["register"]["tickets"][slot - 1]
            if packet is None:
                missing[sha].append(path)
            elif sha in seen:
                copies.append({"first": seen[sha], "copy": path})
                packet = None
            else:
                seen[sha] = path
            packets.append(packet)
    shift.check_model_receipts(packets)
    return groups, slots, packets, copies, missing, held


def _cases(packets, slots, held):
    def location(point):
        slot, field = point.split(".", 1)
        return slots[int(slot)] + "." + field

    for case in conflicts.summarize(packets):
        findings = [{"code": item["code"], "at": [location(p) for p in item["at"]]} for item in case["findings"]]
        yield {"key": case["key"], "status": case["status"], "files": [slots[s] for s in case["slots"]],
               "findings": findings, "next": case["next"],
               "new_hold": case["status"] == "manual_review" and case["key"] not in held}


def _coverage(roster, items, packets, slots, missing):
    by_source = {(x["key"], x["origin"]): x for x in items}
    expected_keys = {x["key"] for x in items}
    delivered, earlier, other = defaultdict(list), defaultdict(list), []
    active = conflicts.active(packets)
    for slot, entries in conflicts.positions(packets):
        for rev, entry in enumerate(entries, 1):
            key = conflicts.identity(entry["source"]["request"])
            here = f"{slots[slot]}.{rev}"
            current = slot in active and rev == len(entries)
            origin = entry["origin"]
            row = by_source.get((key, digest(origin))) if origin else None
            if row is not None:
                # Do not accept an edited label, a renamed turn or a substituted expected slot.
                if origin["kind"] == "refund":
                    need(origin["manifest_sha256"] == roster["manifest"], "ROSTER_SOURCE_CHANGED")
                    kind, evidence = "events", origin["events_sha256"]
                else:
                    kind = "snapshot" if origin["snapshot_sha256"] else "intent"
                    evidence = origin["snapshot_sha256"] or origin["intent_sha256"]
                need(row["kind"] == kind and row["turn"] == origin.get("turn") and row["evidence"] == evidence
                     and row["ticket"] == digest(ticket.issue(entry["source"], origin=origin)), "ROSTER_SOURCE_CHANGED")
                (delivered if current else earlier)[row["origin"]].append(here)
            elif current:
                reason = ("OUTSIDE_SCOPE" if key not in expected_keys else
                          "UNBOUND" if origin is None else "DIFFERENT_SOURCE")
                other.append({"key": key, "where": here, "reason": reason})
    # Only an exact digest can attribute an empty slot. Unknown tickets may contain prior revisions.
    unresolved = set(missing) - {x["ticket"] for x in items} - {digest(p) for p in packets if p}
    rows = []
    for i, item in enumerate(items, 1):
        pin = item["origin"]
        where = delivered[pin] + earlier[pin]
        if where:
            status = "PRESENT" if delivered[pin] else "IN_HISTORY"
        elif item["ticket"] in missing:
            status = "IN_REGISTER_MISSING"
            where = missing[item["ticket"]]
        elif unresolved:
            status = "UNLOCATED"
        else:
            status = "NOT_REGISTERED"
        rows.append({"item": i, "key": item["key"], "match": status, "at": where})
    return rows, other


def reconcile(roster, expected, pairs):
    """Inventory coverage and business holds have separate outcomes. Neither authorizes a retry."""
    items = verify(roster, expected)
    groups, slots, packets, copies, missing, held = _collect(pairs)
    coverage, other = _coverage(roster, items, packets, slots, missing)
    cases = list(_cases(packets, slots, held))
    present = sum(c["match"] in ("PRESENT", "IN_HISTORY") for c in coverage)
    pending = sum(c["status"] == "manual_review" for c in cases)
    complete = present == len(items) and not other and not missing
    return {"format": REPORT, "roster_sha256": expected, "batches": groups, "items": coverage, "other": other,
            "copies": copies, "missing": [p for places in missing.values() for p in places],
            "received": present, "covered": complete, "cases": cases, "pending": pending,
            "new_holds": sum(c["new_hold"] for c in cases),
            "status": "INCOMPLETE" if not complete else "REVIEW" if pending else "CHECKED",
            "writes_authorized": False, "issuer_verified": False, "provider_requests": 0}
