"""Bring two verified handoffs together without inferring a global order of receipt."""
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from . import refund_progress as flow
    from .refund_combined_view import render
else:
    import refund_progress as flow
    from refund_combined_view import render

cli, ledger, finance, need = flow.cli, flow.ledger, flow.finance, flow.need
SCHEMA = "runproof-refund-combined/v1"


def ordered(keys):
    return [role for role in flow.SLOTS if role in keys]


@dataclass(frozen=True)
class Series:
    states: list
    record: dict

    @property
    def current(self):
        return self.states[-1]

    @property
    def pin(self):
        return flow.fingerprint(self.record)

    def summary(self):
        return {"progress_sha256": self.pin, "deliveries": len(self.record["steps"]),
                "present": ordered(self.current.originals()), "issues": flow.issues(self.current)}

    def extend(self, prepared, dispatch=None):
        after, checks = flow.advance(self.current, prepared, dispatch)
        updated = flow.append(self.record, self.current, after, checks)
        return Series([*self.states, after], updated)

    def save(self, folder):
        flow.save_series(folder, self.states, self.record)


def load(side, folder, start_pin, pin):
    try:
        return Series(*flow.restore(folder, start_pin, pin))
    except ValueError as exc:
        raise ValueError(side + "_" + str(exc)) from None
    except OSError:
        raise ValueError(side + "_UNREADABLE") from None


def relation(home, partner):
    """Compare actual prefixes separately from sets of evidence. Neither implies recency."""
    a, b = home.record["steps"], partner.record["steps"]
    if home.pin == partner.pin:
        return "IDENTICAL"
    if a == b[:len(a)]:
        return "PARTNER_CONTINUES"
    if b == a[:len(b)]:
        return "HOME_CONTINUES"
    left, right = home.current.originals().keys(), partner.current.originals().keys()
    if left == right:
        return "SAME_FILES"
    if left > right:
        return "HOME_CONTAINS"
    if right > left:
        return "PARTNER_CONTAINS"
    return "COMPLEMENTARY"


def prepare(home, partner):
    a, b = home.current, partner.current
    need(home.states[0].pin == partner.states[0].pin and a.expected() == b.expected()
         and a.raw["register"] == b.raw["register"], "DIFFERENT_START")
    have, received = a.originals(), b.originals()
    need(all(have[k] == received[k] for k in have.keys() & received.keys()), "DIFFERENT_ORIGINAL")
    added = {k: data for k, data in received.items() if k not in have}
    return flow.fill(a, added) if added else None


def differences(state, new_issues):
    """Count physical export rows with changed fields, never financial transactions."""
    comparison = state.audit["comparison"]
    if not comparison:
        return []
    entries = ledger.plugins.decode(state.journal)["entries"]
    rows = []
    for slot in ("previous", "current"):
        if slot not in state.raw:
            continue
        saved = ledger.plugins.decode(state.raw[slot])["receipts"]
        for match in comparison["exports"][slot]["rows"]:
            for change in match["changes"]:
                positions = match["journal_rows"]
                rows.append({"slot": slot, "export_row": change["row"], "journal_rows": positions,
                             "receipt": match["receipt"], "fields": change["fields"],
                             "export": saved[change["row"] - 1], "journal": entries[positions[0] - 1][1:],
                             "new": slot.upper() + "_EXPORT" in new_issues})
    return sorted(rows, key=lambda row: (flow.SLOTS.index(row["slot"]), row["export_row"]))


def describe(home, partner, result):
    left, right = home.current.originals().keys(), partner.current.originals().keys()
    final = result.current
    need(final.originals() == home.current.originals() | partner.current.originals(), "INCOMPLETE_TRANSFER")
    prior = set(flow.issues(home.current)) | set(flow.issues(partner.current))
    after = flow.describe(final)
    need(prior <= set(after["issues"]), "LOST_FINDING")
    new = [key for key in after["issues"] if key not in prior]
    return {"schema": SCHEMA, "start_sha256": home.states[0].pin,
            "home": home.summary(), "partner": partner.summary(), "relation": relation(home, partner),
            "home_only": ordered(left - right), "shared": ordered(left & right), "added": ordered(right - left),
            "after": after, "new_issues": new, "row_changes": differences(final, new),
            "checks": result.record["steps"][-1]["checks"] if right - left else {},
            "progress_sha256": result.pin, "writes_authorized": False}


def example(scenario):
    """Only the request aliases on the two exports change. Finance keeps a separate input."""
    need(scenario in ("same", "swapped"), "SCENARIO")
    files = ledger.example(5000, "same")
    if scenario == "swapped":
        register = ledger.plugins.decode(files["register"])
        for slot in ledger.SLOTS:
            doc = ledger.plugins.decode(files[slot])
            for row in doc["receipts"]:
                row[1] = {"Q1": "Q2", "Q2": "Q1"}[row[1]]
            files[slot] = ledger.encode(doc)
            register[slot]["sha256"] = ledger.digest(files[slot])
        files["register"] = ledger.encode(register)
    _, journal = cli.sample(2, 5000)
    return split(files, journal)


def split(files, journal):
    """Prepare the two partial histories of an exercise from separately supplied originals."""
    raw = {"register": files["register"]}
    report = finance.evaluate(raw, ledger.load_case(raw, ledger.digest(raw["register"])))
    audit, page = cli.investigate(raw, report, None, ledger.digest(journal))
    start = flow.Snapshot(raw, report, None, audit, page)
    initial = Series([start], flow.begin(start))
    exports = {slot: files[slot] for slot in ledger.SLOTS}
    return initial.extend(flow.fill(start, exports)), initial.extend(flow.fill(start, {"journal": journal}))


def sources(args):
    if args.mode == "split-example":
        return example(args.scenario)
    for folder, _ in (args.home, args.partner):
        need(not args.out.resolve().is_relative_to(Path(folder).resolve()), "OUTPUT_INSIDE_INPUT")
    return (load("HOME", Path(args.home[0]), args.expect_start_sha256, args.home[1]),
            load("PARTNER", Path(args.partner[0]), args.expect_start_sha256, args.partner[1]))


def receipt(folder, report, engine):
    state = report["after"]
    return {"status": "REVIEW_REQUIRED" if state["review"] else "CHECKED",
            "folder": str(folder), "html": str(folder / "index.html"), "progress": str(folder / "progress"),
            "start_sha256": report["start_sha256"], "home_sha256": report["home"]["progress_sha256"],
            "partner_sha256": report["partner"]["progress_sha256"], "combined_sha256": flow.fingerprint(report),
            "progress_sha256": report["progress_sha256"], "audit_sha256": state["audit_sha256"],
            "relation": report["relation"], "added": report["added"], "shared": report["shared"],
            "remaining": state["missing"], "issues": state["issues"], "new_issues": report["new_issues"],
            "over_cap": state["over_cap"], "differing_rows": len(report["row_changes"]),
            "checks": report["checks"], "engine": engine,
            "calls": [tool for group in report["checks"].values() for tool in group],
            "writes_authorized": False, "provider_requests": 0}


@dataclass(frozen=True)
class Joint:
    home: Series
    partner: Series
    result: Series

    @property
    def report(self):
        return describe(self.home, self.partner, self.result)

    def save(self, folder):
        report = self.report
        folder.mkdir()
        for role, series in (("home", self.home), ("partner", self.partner), ("progress", self.result)):
            series.save(folder / role)
        finance.write_new(folder / "index.html", render(report))
        finance.write_new(folder / "combined.json", ledger.encode(report))


def verified(folder, start, home_pin, partner_pin, combined_pin):
    """Return the exact verified histories, including all originals used for the comparison."""
    finance.check_folder(folder)
    need({f.name for f in folder.iterdir()} == {"home", "partner", "progress", "combined.json", "index.html"},
         "COMBINED_FILES")
    raw = finance.read(folder / "combined.json")
    need(ledger.digest(raw) == combined_pin, "WRONG_COMBINED")
    home = load("HOME", folder / "home", start, home_pin)
    partner = load("PARTNER", folder / "partner", start, partner_pin)
    prepared = prepare(home, partner)
    expected = home.extend(prepared) if prepared else home
    joint = Joint(home, partner, expected)
    report = joint.report
    need(ledger.encode(report) == raw, "COMBINED_MISMATCH")
    load("RESULT", folder / "progress", start, expected.pin)
    need(finance.read(folder / "index.html", 1024 * 1024) == render(report), "COMBINED_PAGE")
    return joint


def verify(args):
    joint = verified(args.folder, args.expect_start_sha256, args.expect_home_sha256,
                     args.expect_partner_sha256, args.expect_combined_sha256)
    return receipt(args.folder, joint.report, finance.PORTABLE)


def execute(args, native=None):
    if args.mode == "verify-combined":
        return verify(args)
    out = args.out
    need(not out.is_symlink() and not out.exists(), "OUTPUT_EXISTS")
    home, partner = sources(args)
    prepared = prepare(home, partner)
    engine = finance.PORTABLE
    if native and prepared:
        out.mkdir(parents=True)
        with native.session(args.sdk_python, out / "framework") as channel:
            def dispatch(case, *, supplement=False):
                return native.run_session(channel, case, supplement=supplement)
            result = home.extend(prepared, dispatch)
        engine = native.ENGINE
    else:
        result = home.extend(prepared) if prepared else home
        out.mkdir(parents=True)
    joint = Joint(home, partner, result)
    folder = out / "combined"
    joint.save(folder)
    info = receipt(folder, joint.report, engine)
    finance.write_new(out / "run.json", ledger.encode(info))
    return info
