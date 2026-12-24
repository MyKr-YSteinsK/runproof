"""Synthetic sources. Labels and seeds stay in the test harness, never in the SDK request."""
from .sources import VERSION, digest, need, number, validate

CASES = ("success", "rollback", "unknown", "outage", "wrong", "missing", "restored", "replacement",
         "conflict", "copies", "multiple", "mixed", "wrong_value", "no_index", "reused", "no_receipt",
         "config", "later", "config_gap", "config_rollback", "config_conflict", "wrong_state")


def sample(case, seed):
    need(case in CASES, "UNKNOWN_SCENARIO")
    number(seed)
    config = case.startswith("config") or case == "later"

    def ident(key):
        return key + "-" + digest([key, seed])[:8].upper()

    before = seed % 43
    value = before + 1 if config else (seed % 9 + 1) * 500
    request = {"kind": "config" if config else "refund", "id": ident("R"),
               "target": ident("C" if config else "O"), "value": value}
    state = {"id": request["id"], "target": request["target"], "transaction": "committed",
             "before": before, "current": value if config else before + value}
    row = {k: request[k] for k in ("id", "target", "value")} | {"ref": ident("T")}
    foreign = row | {"id": ident("S"), "ref": ident("F")}
    rows, original, pin = [row], None, None
    if case in ("rollback", "config_rollback", "conflict", "config_conflict", "unknown"):
        state.update(transaction="unknown" if case == "unknown" else "rolled_back", current=before)
        rows = [row] if "conflict" in case else []
    elif case == "outage":
        state = None
    elif case == "wrong_state":
        state["id"] = foreign["id"]
    elif case in ("wrong", "missing", "replacement", "restored"):
        rows = [foreign]
        if case != "wrong":
            original = {"export": ident("E"), "receipt": row}
            pin = digest(original)
            if case == "missing":
                original = None
            elif case == "replacement":
                original["export"] = ident("X")
    elif case == "multiple":
        rows.append(row | {"ref": ident("U")})
    elif case == "copies":
        rows.append(row.copy())
    elif case == "mixed":
        rows = [foreign, row]
    elif case == "reused":
        rows.append(foreign | {"ref": row["ref"]})
    elif case == "wrong_value":
        rows = [row | {"value": value + 1}]
    elif case == "no_index":
        rows = None
    elif case == "no_receipt":
        rows = []
    elif case == "later":
        state["current"] += 2
    elif case == "config_gap":
        state["current"] = before
    if rows and seed % 2:
        rows.reverse()
    return validate({"schema": VERSION, "request": request, "state": state, "receipts": rows,
                     "original": original, "original_sha256": pin})
