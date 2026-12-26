"""Transfer only the positions and evidence types needed to ask for a ticket revision."""
from . import review, shift
from .sources import canonical, digest, need, read

FORMAT = "runproof-shift-evidence-request/v1"
MAX_REQUEST = 16000
NEEDED = {
    "NO_READBACK": "state", "NO_CLOSURE": "state", "WRONG_STATE": "state",
    "NO_RECEIPT_INDEX": "receipts", "WRONG_REQUEST": "receipts", "NO_RECEIPT": "receipts",
    "MISSING_ORIGINAL": "original", "WRONG_EXPORT": "original",
}


def _request(batch, register_pin, names):
    need(type(names) is list and 1 <= len(names) <= shift.MAX_FILES
         and all(type(n) is str for n in names) and len(names) == len(set(names)), "REQUEST_CASES")
    rows = []
    for case in batch["report"]["cases"]:
        name = review.name(case)
        if name not in names:
            continue
        heads = set(case["heads"])
        slots = {}
        for finding in case["findings"]:
            kind = NEEDED.get(finding["code"])
            if not kind:
                continue
            for at in finding["at"]:
                slot = int(at.split(".", 1)[0])
                if slot not in heads:
                    continue
                entries = batch["packets"][slot - 1]["entries"]
                field = f"{slot}.{len(entries)}."
                if at not in _relevant_positions(kind, field, finding["at"]):
                    continue
                slots.setdefault(slot, {}).setdefault(kind, set()).add(at)
        need(slots, "NO_REQUESTABLE_GAP")
        rows.append({"case": name, "tickets": [
            {"slot": slot, "needs": [
                {"kind": kind, "at": sorted(positions)} for kind, positions in sorted(needs.items())]}
            for slot, needs in sorted(slots.items())]})
    need(len(rows) == len(names), "REQUEST_CASES")
    rows.sort(key=lambda row: int(row["case"][1:]))
    result = {"format": FORMAT, "batch_sha256": digest(batch), "register_sha256": register_pin,
              "cases": rows, "writes_authorized": False}
    need(len(canonical(result)) <= MAX_REQUEST, "REQUEST_TOO_LARGE")
    return result


def _relevant_positions(kind, prefix, pointers):
    names = {"state": {"state"}, "original": {"pin", "original"}, "receipts": {"row", "receipts", "request"}}[kind]
    return [p for p in pointers if p.startswith(prefix) and p[len(prefix):].rstrip("0123456789") in names]


def request(batch, register_pin, names):
    return _request(shift.verify(batch, register_pin), register_pin, names)


def _fills(kind, earlier, later):
    if earlier[kind] == later[kind]:
        return False
    if kind == "state":
        state = later["state"]
        return state and state["transaction"] != "unknown" and all(
            state[k] == later["request"][k] for k in ("id", "target"))
    if kind == "receipts":
        return any(all(r[k] == later["request"][k] for k in ("id", "target", "value"))
                   for r in (later["receipts"] or []))
    return read(later, "original")["file"] == "matched"


def apply(batch, register_pin, order, packets):
    base = shift.verify(batch, register_pin)
    verified, copies = shift.collect(packets)
    matched, _ = bind(base, register_pin, order, verified.values())
    ordered = [matched[slot] for slot in sorted(matched)]
    current, _ = shift.supply(base, register_pin, ordered, extend=True)
    changes = shift.compare(base, register_pin, current, digest(current["register"]))
    return current, changes, sum(copies.values()) - len(verified)


def bind(base, register_pin, order, verified, repeated=None):
    """Match verified packets to the exact head referenced by a reconstructed request."""
    need(type(order) is dict and type(order.get("cases")) is list
         and all(type(r) is dict for r in order["cases"]), "REQUEST_CASES")
    expected = _request(base, register_pin, [row.get("case") for row in order["cases"]])
    need(canonical(order) == canonical(expected), "REQUEST_CHANGED")
    rows = {r["slot"]: r for case in order["cases"] for r in case["tickets"]}
    verified = list(verified)
    need(verified and (repeated or len(verified) <= len(rows)), "NO_REQUESTED_REVISIONS")
    matched = {}
    for packet in verified:
        chain = packet["entries"]
        eligible = [s for s in rows if len(chain) > len(base["packets"][s - 1]["entries"])
                    and digest({"format": packet["format"], "entries": chain[:len(base["packets"][s - 1]["entries"])]})
                    == base["register"]["tickets"][s - 1]]
        need(len(eligible) == 1, "UNREQUESTED_REVISION")
        slot, = eligible
        if slot in matched:
            if repeated:
                raise repeated(slot, matched[slot], packet)
            raise ValueError("UNREQUESTED_REVISION")
        earlier = base["packets"][slot - 1]["entries"][-1]["source"]
        later = chain[-1]["source"]
        need(any(_fills(r["kind"], earlier, later) for r in rows[slot]["needs"]), "REQUESTED_EVIDENCE_MISSING")
        matched[slot] = packet
    return matched, rows
