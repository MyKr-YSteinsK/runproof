"""Compare registered refund exports with an independently kept, ordered notification journal."""
if __package__:
    from . import refund_ledger as ledger
else:
    import refund_ledger as ledger

need = ledger.need
JOURNAL = "refund-notification-journal/v1"
AUDIT = "runproof-refund-cutoff/v1"
SLOTS = ("previous", "current")
FIELDS = ("request", "order", "currency", "minor")


def journal_case(raw, expected, reg):
    """Project prefixes only. The later prefix must end at the last supplied notification."""
    need(ledger.digest(raw) == expected, "WRONG_JOURNAL")
    source = ledger.plugins.decode(raw)
    ledger.checked(source, ("schema", "ledger", "window", "approval", "checkpoints", "entries"))
    need(source["schema"] == JOURNAL, "JOURNAL_VERSION")
    scope = {k: reg[k] for k in ("ledger", "window")}
    need(all(source[k] == value for k, value in scope.items()), "JOURNAL_SCOPE")
    approval = source["approval"]
    ledger.checked(approval, ("reference", "orders", "requests"))
    ledger.labels(approval["reference"])
    ledger.rows(approval["orders"], 3, reference=True)
    ledger.rows(approval["requests"], 4, reference=True)
    points, entries = source["checkpoints"], source["entries"]
    ledger.checked(points, SLOTS)
    need(type(entries) is list and len(entries) <= ledger.MAX_ROWS, "ROWS")
    rows = []
    for number, entry in enumerate(entries, 1):
        need(type(entry) is list and len(entry) == 6 and type(entry[0]) is int and
             entry[0] == number, "JOURNAL_SEQUENCE")
        rows.append(entry[1:])
    ledger.rows(rows, 5)

    # Give the existing plugins ordinary inputs. These calculated views never replace either original.
    register = {"schema": ledger.SCHEMA, **scope, "orders": approval["orders"], "requests": approval["requests"]}
    projected = {}
    last = 0
    for name in SLOTS:
        point = points[name]
        ledger.checked(point, ("revision", "through"))
        rev, end = point["revision"], point["through"]
        need(type(rev) is int and rev == reg[name]["revision"], "JOURNAL_REVISION")
        need(type(end) is int and last <= end <= len(rows), "JOURNAL_CUTOFF")
        last = end
        projected[name] = ledger.encode({**scope, "revision": rev, "receipts": rows[:end]})
        register[name] = {"revision": rev, "sha256": ledger.digest(projected[name])}
    need(last == len(rows), "JOURNAL_TAIL")
    projected["register"] = ledger.encode(register)
    return source, projected, ledger.load_case(projected, ledger.digest(projected["register"]))


def positions(rows):
    by_id = {}
    for number, row in enumerate(rows, 1):
        by_id.setdefault(row[0], []).append(number)
    return by_id


def differing_fields(before, after, fields):
    return [key for key, a, b in zip(fields, before[1:], after[1:], strict=True) if a != b]


def compare_terms(registered, approval):
    differences = []
    for table, names in (("orders", ("currency", "limit")), ("requests", FIELDS[1:])):
        original, reference = registered[table], approval[table]
        declared, intended = positions(original), positions(reference)
        for key in sorted(declared.keys() | intended.keys()):
            i, j = declared.get(key, [None])[0], intended.get(key, [None])[0]
            if i is None:
                fields = ["absent_in_register"]
            elif j is None:
                fields = ["absent_in_approval"]
            else:
                fields = differing_fields(original[i-1], reference[j-1], names)
            if fields:
                differences.append({"table": table, "id": key, "registered_row": i,
                                    "approval_row": j, "fields": fields})
    return differences


def compare_export(export, visible, first):
    """Group identical copies; a count difference never identifies which copy was lost."""
    if export is None:
        return {"status": "MISSING_EXPORT", "review": True, "rows": []}
    actual, expected = positions(export), positions(visible)
    findings = []
    for key in sorted(first.keys() | actual.keys()):
        seen, saved = expected.get(key, []), actual.get(key, [])
        changes = []
        flags = []
        if not seen:
            if key not in first:
                flags.append("NO_SOURCE_RECORD")
            elif saved:
                flags.append("BEFORE_FIRST_RECORD")
            else:
                flags.append("FIRST_RECORDED_LATER")
        elif not saved:
            flags.append("MISSING_VISIBLE")
        if seen and any(visible[i-1] != visible[seen[0]-1] for i in seen):
            flags.append("JOURNAL_CONFLICT")
        if saved and any(export[i-1] != export[saved[0]-1] for i in saved):
            flags.append("EXPORT_CONFLICT")
        if seen and saved and "JOURNAL_CONFLICT" not in flags:
            for row in saved:
                fields = differing_fields(visible[seen[0]-1], export[row-1], FIELDS)
                if fields:
                    changes.append({"row": row, "fields": fields})
            if changes:
                flags.append("FIELDS_DIFFER")
            if not changes and len(seen) != len(saved):
                flags.append("FEWER_COPIES" if len(saved) < len(seen) else "EXTRA_COPIES")
        findings.append({"receipt": key, "first_record": first.get(key), "journal_rows": seen,
                         "export_rows": saved, "flags": flags, "changes": changes})
    review = any(set(item["flags"]) - {"FIRST_RECORDED_LATER"} for item in findings)
    return {"status": "COMPARED", "review": review, "rows": findings}


def compare(case, source, derived):
    differences = compare_terms(case["register"], source["approval"])
    first = {key: rows[0] for key, rows in positions(derived["exports"]["current"]).items()}
    exports = {slot: compare_export(case["exports"].get(slot), derived["exports"][slot], first)
               for slot in SLOTS}
    return {"approval_differences": differences, "exports": exports}


def assemble(original, journal_pin, comparison=None, projection=None):
    """A later explanation cannot clear the original review or grant authority."""
    reasons = []
    if original["assessment"]["review"]:
        reasons.append("PRIOR_REVIEW")
    if comparison is None:
        reasons.append("JOURNAL_REQUIRED")
    else:
        if comparison["approval_differences"]:
            reasons.append("APPROVAL_DIFFERS")
        for slot in SLOTS:
            if comparison["exports"][slot]["review"]:
                reasons.append(slot.upper() + "_EXPORT")
        # A new ID between prefixes is expected for an append-only journal. The original
        # report keeps its revisions flag. Never treat missing/conflicting input as clean.
        controls = projection["assessment"]
        if controls["history_block"] or set(controls["unresolved"]) - {"revisions"}:
            reasons.append("JOURNAL_REVIEW")
    return {"schema": AUDIT, "report_sha256": ledger.digest(ledger.encode(original)),
            "journal_sha256": journal_pin, "original_assessment": original["assessment"],
            "comparison": comparison, "projection": projection, "reasons": reasons,
            "review": bool(reasons), "writes_authorized": False}
