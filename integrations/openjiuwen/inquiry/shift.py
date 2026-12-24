"""Offline exchange of a bounded set of tickets. An independently retained register pin fixes scope."""
from hashlib import sha256

from . import conflicts, ticket
from .sources import PIN, canonical, digest, fields, need, read_bytes, strict

REGISTER = "runproof-shift-register/v1"
FORMAT = "runproof-shift/v1"
MAX_FILES = 24
MAX_INPUT = 160 * 1024
MAX_REGISTER = 2048
MAX_BATCH = 240 * 1024


def unpack(raw, limit, pin=None):
    need(type(raw) is bytes and 0 < len(raw) <= limit, "FILE_SIZE")
    if pin is not None:
        need(sha256(raw).hexdigest() == pin, "WRONG_FILE")
    data = strict(raw)
    need(raw == canonical(data), "NONCANONICAL_FILE")
    return data


def load(path, pin, limit=MAX_BATCH):
    return unpack(read_bytes(path, limit), limit, pin)


def read_files(paths):
    need(len(paths) <= MAX_FILES, "TOO_MANY_FILES")
    remaining = MAX_INPUT
    for path in paths:
        raw = read_bytes(path, remaining)
        remaining -= len(raw)
        yield unpack(raw, MAX_INPUT)


def validate_register(register, pin):
    fields(register, "format", "tickets")
    keys = register["tickets"]
    need(register["format"] == REGISTER and type(keys) is list and 1 <= len(keys) <= MAX_FILES
         and all(type(k) is str and PIN.fullmatch(k) for k in keys)
         and len(set(keys)) == len(keys), "INVALID_REGISTER")
    need(digest(register) == pin, "WRONG_REGISTER")
    return keys


def collect(packets):
    """Do not use filenames or the upload order to reconcile a received set."""
    originals, counts, size = {}, {}, 0
    for n, packet in enumerate(packets, 1):
        need(n <= MAX_FILES, "TOO_MANY_FILES")
        raw = canonical(packet)
        size += len(raw)
        need(size <= MAX_INPUT, "TICKET_SET_TOO_LARGE")
        pin = sha256(raw).hexdigest()
        if pin not in originals:
            originals[pin] = ticket.verify(packet)
        counts[pin] = counts.get(pin, 0) + 1
    return originals, counts


def check_model_receipts(packets):
    # An exact prefix may carry the same archived step twice, but the same response
    # cannot vouch for different inputs, usage, observations or decisions.
    seen = {}
    for _, entries in conflicts.positions(packets):
        for entry in entries:
            for step in entry["report"]["steps"]:
                if step["model"]:
                    key = step["model"]["response_id_sha256"]
                    value = digest(step)
                    need(seen.setdefault(key, value) == value, "REPEATED_MODEL_RECEIPT")


def _assemble(register, originals):
    order = register["tickets"]
    need(originals.keys() <= set(order), "UNREGISTERED_TICKET")
    packets = [originals.get(k) for k in order]
    need(sum(len(canonical(p)) for p in originals.values()) <= MAX_INPUT, "TICKET_SET_TOO_LARGE")
    check_model_receipts(packets)
    missing = [i for i, p in enumerate(packets, 1) if p is None]
    cases = conflicts.summarize(packets)
    pending = sum(row["status"] == "manual_review" for row in cases)
    status = "INCOMPLETE" if missing else "REVIEW" if pending else "CHECKED"
    report = {"status": status, "missing": missing, "cases": cases, "pending": pending,
              "scope": "REGISTERED_TICKETS_ONLY", "writes_authorized": False,
              "issuer_verified": False, "new_model_execution": False}
    batch = {"format": FORMAT, "register": register, "packets": packets, "report": report}
    need(len(canonical(batch)) <= MAX_BATCH, "BATCH_TOO_LARGE")
    return batch


def verify(batch, register_pin):
    fields(batch, "format", "register", "packets", "report")
    keys = validate_register(batch["register"], register_pin)
    packets = batch["packets"]
    need(batch["format"] == FORMAT and type(packets) is list and len(keys) == len(packets), "INVALID_BATCH")
    need(len(canonical(batch)) <= MAX_BATCH, "BATCH_TOO_LARGE")
    for key, packet in zip(keys, packets, strict=True):
        need(packet is None or digest(packet) == key, "WRONG_SLOT")
    originals, _ = collect(p for p in packets if p is not None)
    rebuilt = _assemble(batch["register"], originals)
    need(canonical(rebuilt) == canonical(batch), "BATCH_CHANGED")
    return rebuilt


def send(packets):
    """The sender declares scope. A self-created register is not an independent receipt."""
    originals, counts = collect(packets)
    need(originals, "NO_TICKETS")
    register = {"format": REGISTER, "tickets": list(originals)}
    return _assemble(register, originals), sum(counts.values()) - len(originals)


def receive(register, register_pin, packets):
    validate_register(register, register_pin)
    originals, counts = collect(packets)
    return _assemble(register, originals), sum(counts.values()) - len(originals)


def supply(prior, register_pin, packets, *, extend=False):
    old = verify(prior, register_pin)
    incoming, counts = collect(packets)
    previous = {digest(p): p for p in old["packets"] if p is not None}
    register = old["register"]
    additions = incoming.keys() - previous.keys()
    need(additions, "NO_ADDITIONS")
    if extend:
        need(not old["report"]["missing"], "FINISH_REGISTER_FIRST")
        register = {"format": REGISTER, "tickets": list(previous | incoming)}
        need(len(register["tickets"]) <= MAX_FILES, "TOO_MANY_FILES")
    batch = _assemble(register, previous | incoming)
    return batch, sum(counts.values()) - len(additions)


def compare(prior, old_pin, current, new_pin):
    old, new = verify(prior, old_pin), verify(current, new_pin)
    earlier, now = old["register"]["tickets"], new["register"]["tickets"]
    need(now[:len(earlier)] == earlier, "DIFFERENT_REGISTER")
    added = []
    for slot, value in enumerate(new["packets"], 1):
        present = slot <= len(earlier) and old["packets"][slot - 1] is not None
        if present:
            need(value is not None, "DROPPED_TICKET")
        elif value is not None:
            added.append(slot)
    need(added, "NO_ADDITIONS")
    before = {case["key"]: case for case in old["report"]["cases"]}
    rows = []
    for row in new["report"]["cases"]:
        last = before.get(row["key"])
        earlier_status = last["status"] if last else None
        if not last:
            change = "ADDED"
        elif earlier_status == "manual_review":
            change = "STILL_HELD" if row["status"] == earlier_status else "RESOLVED_LOCALLY"
        elif row["status"] == "manual_review":
            change = "NEW_HOLD"
        else:
            change = "UNCHANGED" if last == row else "UPDATED"
        previous_codes = [x["code"] for x in last["findings"]] if last else []
        codes = [x["code"] for x in row["findings"]]
        rows.append({"key": row["key"], "change": change, "from": earlier_status, "to": row["status"],
                     "new": [c for c in codes if c not in previous_codes],
                     "cleared": [c for c in previous_codes if c not in codes]})
    return {"before_sha256": digest(old), "after_sha256": digest(new), "extended": now != earlier,
            "added": added, "missing": new["report"]["missing"], "cases": rows, "writes_authorized": False}


def summary(batch):
    return {"batch_sha256": digest(batch), "register_sha256": digest(batch["register"]),
            "registered": len(batch["packets"]), **batch["report"]}


def review_example():
    """Ten requests including a one-cent discrepancy and two holds without a rollback flag."""
    from .samples import sample

    combinations = (("rollback", "wrong_value"), ("conflict", "missing"), ("rollback", "outage"),
                    ("wrong",), ("unknown",), ("config_rollback", "config_gap"), ("success",),
                    ("reused", "conflict"))
    packets = [ticket.issue(sample(name, 920 + i)) for i, names in enumerate(combinations) for name in names]
    single = sample("conflict", 111)
    single["receipts"][0]["value"] += 1
    packets.append(ticket.issue(single))
    packets.extend(ticket.issue(sample(name, 942)) for name in ("success", "rollback", "wrong"))
    return send(packets)[0]


def example():
    """Two recorded errors, one cross-file contradiction and a recoverable gap in one synthetic shift."""
    from . import comparison
    from .samples import sample

    archive, _ = comparison.archived(True)
    spec = comparison.protocol(True)
    recorded = []
    for n, name in ((38, "conflict"), (42, "config_conflict")):
        row = spec["trials"][n - 1]
        need(row["case"] == name and row["group"] == "indexed", "ARCHIVE_ORDER")
        src, report = comparison.reconstruct(row, archive["cases"][n - 1], set())
        recorded.append(ticket.issue(src, report))
    missing = ticket.issue(sample("missing", 456))
    restored = ticket.supplement(missing, sample("restored", 456)["original"])
    files = [*recorded, ticket.issue(sample("success", 321)), missing,
             ticket.issue(sample("later", 654)), ticket.issue(sample("rollback", 987)),
             ticket.issue(sample("rollback", 321)), restored]
    full, _ = send(files)
    first, _ = receive(full["register"], digest(full["register"]), files[:-2])
    return first, full
