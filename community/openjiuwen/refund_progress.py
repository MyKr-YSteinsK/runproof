"""Continue exactly one pinned audit through at most three deliveries of requested originals."""
from contextlib import nullcontext
from dataclasses import dataclass

if __package__:
    from . import review_cutoff as cli
    from .refund_progress_view import render
else:
    import review_cutoff as cli
    from refund_progress_view import render

ledger, finance, need = cli.ledger, cli.original, cli.need
SCHEMA = "runproof-refund-progress/v1"
SLOTS = ("previous", "current", "journal")
TOOLS = {"request": ledger.TOOLS["request"], "reconcile": ("handover", "rp_evi_reconcile", "SupplementCheck")}


def fingerprint(value):
    return ledger.digest(ledger.encode(value))


@dataclass(frozen=True)
class Snapshot:
    raw: dict
    report: dict
    journal: bytes | None
    audit: dict
    page: bytes

    @property
    def pin(self):
        return fingerprint(self.audit)

    def originals(self):
        raw = {name: self.raw[name] for name in SLOTS[:2] if name in self.raw}
        return raw if self.journal is None else raw | {"journal": self.journal}

    def expected(self):
        register = ledger.plugins.decode(self.raw["register"])
        pins = {name: register[name]["sha256"] for name in SLOTS[:2]}
        pins["journal"] = self.audit["journal_sha256"]
        need(len(set(pins.values())) == len(SLOTS), "AMBIGUOUS_REQUEST")
        return pins

    def outstanding(self):
        have = self.originals()
        return {key: pin for key, pin in self.expected().items() if key not in have}

    def save(self, folder):
        cli.save(folder, self.raw, self.report, self.journal, self.audit, self.page)


def read_snapshot(folder, pin):
    # A trusted audit pin commits to both previously verified independent references.
    # Do not take a replacement report or journal digest from a new supply.
    finance.check_folder(folder)
    data = finance.read(folder / "audit.json")
    need(ledger.digest(data) == pin, "WRONG_AUDIT")
    record = ledger.plugins.decode(data)
    return Snapshot(*cli.verified_snapshot(folder, record.get("report_sha256"), record.get("journal_sha256"), pin))


class BadOriginal(ValueError):
    def __init__(self, number, reason):
        super().__init__(reason)
        self.input_number = number


def receive(previous, paths):
    need(1 <= len(paths) <= len(SLOTS), "SUPPLY_COUNT")
    roles = {pin: key for key, pin in previous.expected().items()}
    waiting = previous.outstanding()
    need(waiting, "NOTHING_REQUESTED")
    additions = {}
    for i, path in enumerate(paths, 1):
        try:
            raw = finance.read(path)
        except (OSError, ValueError):
            raise BadOriginal(i, "UNREADABLE_ORIGINAL") from None
        role = roles.get(ledger.digest(raw))
        if role is None:
            raise BadOriginal(i, "UNREQUESTED_ORIGINAL")
        if role not in waiting:
            raise BadOriginal(i, "ALREADY_RECEIVED")
        if role in additions:
            raise BadOriginal(i, "REPEATED_ORIGINAL")
        additions[role] = raw
    return fill(previous, additions)


def fill(previous, additions):
    """Validate a complete delivery against the original request before dispatch."""
    missing = previous.outstanding()
    need(additions and all(key in missing and ledger.digest(data) == missing[key]
                           for key, data in additions.items()), "SUPPLY_NOT_REQUESTED")
    raw = previous.raw | {k: v for k, v in additions.items() if k != "journal"}
    case = ledger.load_case(raw, previous.report["files"]["register"])
    journal = additions.get("journal", previous.journal)
    if journal is not None:
        cli.cutoff.journal_case(journal, previous.audit["journal_sha256"], case["register"])
    return raw, case, journal


def next_query(case, results):
    """The SDK sees opaque slots and hashes only. Require a live outstanding request."""
    inventory = {"references": case["references"], "available": case["available"]}
    if "request" not in results:
        return "request", inventory
    if "reconcile" not in results:
        requested = {item["sha256"] for item in results["request"]["requests"]}
        need(case["received"] and set(case["received"]) <= requested, "SUPPLY_NOT_REQUESTED")
        return "reconcile", inventory | {"received": case["received"]}
    return None


def reconcile(before, additions, dispatch=None):
    pins = before.expected()
    available = before.originals()
    received = [pins[key] for key in SLOTS if key in additions]
    case = {"references": [[key, "finance" if key == "journal" else "exports", [pin], [pin]]
                           for key, pin in pins.items()],
            "available": [pins[k] for k in SLOTS if k in available], "received": received}
    observed = dispatch(case, supplement=True) if dispatch else None
    trace = ledger.replay(case, tools=TOOLS, query_for=next_query)
    if dispatch:
        need(ledger.encode(observed) == ledger.encode(trace), "NATIVE_REPLAY_MISMATCH")
    result = trace[-1]["result"]
    remaining = set(before.outstanding().values()) - set(received)
    need(result["filled"] == sorted(received) and not result["unrequested_count"] and not result["omitted"]
         and [r["sha256"] for r in result["remaining"]] == sorted(remaining)
         and result["review"] is bool(remaining), "SUPPLY_DISAGREEMENT")
    return trace


def advance(before, incoming, dispatch=None):
    raw, case, journal = incoming
    changed = set(raw) - set(before.raw)
    if journal is not None and before.journal is None:
        changed.add("journal")
    trace = reconcile(before, changed, dispatch)
    # Only new exports need another SDK ledger query. A new journal gets its own
    # isolated projection. The local verifier still recomputes the complete record.
    report = finance.evaluate(raw, case, invoke=dispatch) if changed.intersection(ledger.SLOTS) else before.report
    audit, page = cli.investigate(raw, report, journal, before.audit["journal_sha256"],
                                  invoke=dispatch if "journal" in changed else None)
    return Snapshot(raw, report, journal, audit, page), trace


def issues(state):
    """Keep requests for files separate from substantive accounting questions."""
    original, comparison = state.audit["original_assessment"], state.audit["comparison"]
    flags = [name for name in original["unresolved"] if name != "request"]
    if original["history_block"] and original["history_block"] != "MISSING_EXPORT":
        flags.append(original["history_block"])
    if comparison:
        if comparison["approval_differences"]:
            flags.append("APPROVAL_DIFFERS")
        for key, result in comparison["exports"].items():
            if result["status"] == "COMPARED" and result["review"]:
                flags.append(key.upper() + "_EXPORT")
        if "JOURNAL_REVIEW" in state.audit["reasons"]:
            flags.append("JOURNAL_REVIEW")
    return flags


def describe(state):
    pending, flags = state.outstanding(), issues(state)
    need(state.audit["review"] is bool(pending or flags), "REVIEW_DISAGREEMENT")
    excess = []
    if state.audit["projection"]:
        orders = ledger.plugins.decode(state.journal)["approval"]["orders"]
        for total in state.audit["projection"]["assessment"]["totals"]:
            if total["excess_minor"]:
                order, currency, limit = orders[total["order_row"]-1]
                excess.append({"order": order, "currency": currency, "limit_minor": limit,
                               "observed_minor": total["observed_minor"], "excess_minor": total["excess_minor"]})
    return {"audit_sha256": state.pin, "missing": pending, "review": state.audit["review"],
            "issues": flags, "over_cap": excess, "report_sha256": state.audit["report_sha256"]}


def begin(state):
    return {"schema": SCHEMA, "start": describe(state), "steps": [], "writes_authorized": False}


def append(progress, before, after, trace=None):
    prior, now = before.originals(), after.originals()
    need(before.raw["register"] == after.raw["register"] and before.expected() == after.expected(),
         "CHANGED_REQUEST")
    need(all(now.get(k) == value for k, value in prior.items()), "CHANGED_ORIGINAL")
    filled = [key for key in SLOTS if key in now and key not in prior]
    need(filled, "NO_NEW_ORIGINAL")
    if trace is None:
        trace = reconcile(before, filled)
    checks = {"delivery": [entry["tool"] for entry in trace]}
    if any(key in ledger.SLOTS for key in filled):
        checks["exports"] = [entry["tool"] for entry in after.report["trace"]]
    if "journal" in filled:
        checks["journal"] = [entry["tool"] for entry in after.audit["projection"]["trace"]]
    entry = {"previous_sha256": fingerprint(progress) if progress["steps"] else before.pin,
             "filled": filled, "receipt_checks": trace, "checks": checks, "after": describe(after)}
    return progress | {"steps": [*progress["steps"], entry]}


def stage(folder, n):
    return folder / f"step-{n:02}"


def restore(folder, start_pin, progress_pin):
    finance.check_folder(folder)
    data = finance.read(folder / "progress.json")
    need(ledger.digest(data) == progress_pin, "WRONG_PROGRESS")
    steps = ledger.plugins.decode(data).get("steps")
    need(type(steps) is list and 1 <= len(steps) <= len(SLOTS), "PROGRESS_STEPS")
    names = {"progress.json", "index.html", *(stage(folder, n).name for n in range(len(steps) + 1))}
    need({f.name for f in folder.iterdir()} == names, "PROGRESS_FILES")
    states = [read_snapshot(stage(folder, 0), start_pin)]
    rebuilt = begin(states[0])
    for n, entry in enumerate(steps, 1):
        need(type(entry) is dict and type(entry.get("after")) is dict, "PROGRESS_STEP")
        before = states[-1]
        after = read_snapshot(stage(folder, n), entry["after"].get("audit_sha256"))
        rebuilt = append(rebuilt, before, after)
        states.append(after)
    need(ledger.encode(rebuilt) == data, "PROGRESS_MISMATCH")
    need(render(rebuilt) == finance.read(folder / "index.html", 1024 * 1024), "PROGRESS_PAGE")
    return states, rebuilt


def save_series(folder, states, progress):
    """Save the exact bytes that an independent receiver reconstructs."""
    folder.mkdir()
    for i, state in enumerate(states):
        state.save(stage(folder, i))
    finance.write_new(folder / "index.html", render(progress))
    finance.write_new(folder / "progress.json", ledger.encode(progress))


def receipt(folder, progress, engine):
    last = progress["steps"][-1]
    current = last["after"]
    return {"status": "REVIEW_REQUIRED" if current["review"] else "CHECKED",
            "folder": str(folder), "html": str(folder / "index.html"), "engine": engine,
            "start_sha256": progress["start"]["audit_sha256"], "progress_sha256": fingerprint(progress),
            "audit_sha256": current["audit_sha256"], "deliveries": len(progress["steps"]),
            "filled": last["filled"], "remaining": current["missing"], "issues": current["issues"],
            "over_cap": current["over_cap"], "last_checks": last["checks"],
            "last_calls": [tool for group in last["checks"].values() for tool in group],
            "provider_requests": 0, "writes_authorized": False}


def practice(out, cap):
    need(0 < cap <= 10**12, "MINOR_UNITS")
    files = ledger.example(5000, "same")
    raw = {"register": files["register"]}
    _, journal = cli.sample(2, cap)
    case = ledger.load_case(raw, ledger.digest(raw["register"]))
    report = finance.evaluate(raw, case)
    audit, page = cli.investigate(raw, report, None, ledger.digest(journal))
    start = Snapshot(raw, report, None, audit, page)
    out.mkdir(parents=True)
    folder, custody = out / "audit", out / "originals"
    start.save(folder)
    custody.mkdir()
    originals = {"previous": files["previous"], "current": files["current"], "journal": journal}
    for key, value in originals.items():
        finance.write_new(custody / (key + ".json"), value)
    return {"status": "REVIEW_REQUIRED", "folder": str(folder), "html": str(folder / "index.html"),
            "originals": str(custody), "start_sha256": start.pin, "report_sha256": audit["report_sha256"],
            "journal_sha256": audit["journal_sha256"], "remaining": start.outstanding(),
            "provider_requests": 0, "writes_authorized": False}


def execute(args, native=None):
    if args.mode != "verify-progress":
        need(not args.out.is_symlink() and not args.out.exists(), "OUTPUT_EXISTS")
    if args.mode == "practice":
        result = practice(args.out, args.approved_minor)
        finance.write_new(args.out / "run.json", ledger.encode(result))
        return result
    if args.expect_progress_sha256 is not None:
        states, progress = restore(args.folder, args.expect_start_sha256, args.expect_progress_sha256)
        if args.mode == "verify-progress":
            return receipt(args.folder, progress, finance.PORTABLE)
    else:
        need(not (args.folder / "progress.json").exists(), "PROGRESS_PIN_REQUIRED")
        states = [read_snapshot(args.folder, args.expect_start_sha256)]
        progress = begin(states[0])
    before = states[-1]
    need(not args.out.resolve().is_relative_to(args.folder.resolve()), "OUTPUT_INSIDE_INPUT")
    incoming = receive(before, args.original)
    # No new folder or SDK until all originals in the delivery have passed preflight.
    args.out.mkdir(parents=True)
    with native.session(args.sdk_python, args.out / "framework") if native else nullcontext() as channel:
        def dispatch(case, *, supplement=False):
            return native.run_session(channel, case, supplement=supplement)
        after, trace = advance(before, incoming, dispatch if native else None)
    progress = append(progress, before, after, trace)
    folder = args.out / "progress"
    save_series(folder, [*states, after], progress)
    result = receipt(folder, progress, native.ENGINE if native else finance.PORTABLE)
    finance.write_new(args.out / "run.json", ledger.encode(result))
    return result
