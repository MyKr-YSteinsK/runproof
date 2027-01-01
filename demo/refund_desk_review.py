"""Review explicitly supplied synthetic desk handoffs together. No directory discovery."""
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_desk as host, refund_desk_handoff as handoff, refund_desk_recovery as recovery
from demo import refund_desk_review_view as view, refund_relay_files as files, refund_transfer as transfer
from demo import refund_trial, verify_refunds
from integrations.openjiuwen.inquiry import desk_change as change, desk_review as review, refund_desk as desk
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need


def arguments(modes):
    cmd = modes.add_parser("desk-review", allow_abbrev=False, help="find different answers to the same desk question")
    refund_case.display_options(cmd)
    pick = cmd.add_mutually_exclusive_group(required=True)
    pick.add_argument("--entry", action="append", nargs=2, metavar=("FILE", "SHA256"),
                      help=f"one complete handoff and a trusted digest, repeat up to {review.LIMIT} times")
    pick.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                      help="rebuild a saved review from its copies and check both pages")
    pick.add_argument("--from-review", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                      help="verify a saved review, then retest its handoffs with the default pair or --retest")
    pick.add_argument("--new", action="store_true", help="make three synthetic refunds once and save seven handoffs")
    pick.add_argument("--example-case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"),
                      help="simulate seven deliveries for an existing three- or six-cell case")
    cmd.add_argument("--out", type=Path, action=io.Once, help="save the review AND all supplied handoffs under .local")
    cmd.add_argument("--select", type=int, action=io.Once, help="with --check, print commands for one position")
    cmd.add_argument("--retest", action=io.Once, nargs="*", metavar="RULE",
                     help="compare two rules across handoffs. Use the default pair or supply BEFORE AFTER")
    cmd.set_defaults(sdk_python=None)


def name(slot):
    return f"handoff-{slot:02}.json"


def inventory(packet):
    # Compare the complete canonical original bytes, not just a caller-supplied inventory pin.
    return canonical({k: packet[k] for k in ("schema", "case", "originals", "inventory_sha256")})


@contextmanager
def originals(progress):
    """One read-only command may check several records against the exact same original bytes."""
    opened = {}
    active = True
    with ExitStack() as scope:
        def restore(packet):
            need(active, "REVIEW_CLOSED")
            key = inventory(packet)
            if key not in opened:
                tmp = scope.enter_context(TemporaryDirectory(prefix=".desk-review-", dir=transfer.output_folder(None).parent))
                scratch = Path(tmp)
                case, guard = handoff.rebuild(packet, scratch, scratch / "checked", progress)
                scope.callback(guard)
                opened[key] = case
            return opened[key]

        try:
            yield restore
        finally:
            active = False
            opened.clear()


def verify(entries, progress, *, restore=None):
    need(1 <= len(entries) <= review.LIMIT, "REVIEW_COUNT")
    packets, groups = [], {}
    for i, entry in enumerate(entries):
        progress.update(stage="transfer", slot=i + 1)
        packet = handoff.read(entry)
        groups.setdefault(inventory(packet), []).append(i)
        packets.append(packet)
    checked = [None] * len(entries)
    for positions in groups.values():
        first = positions[0]
        progress["slot"] = first + 1
        with originals(progress) if restore is None else nullcontext(restore) as open_case:
            case = open_case(packets[first])
            for i in positions:
                progress.update(stage="replay", slot=i + 1)
                doc = desk.verify(case, packets[i]["record"])
                request = doc["route"] and case.row(doc["route"]["turn"])["request"]
                checked[i] = review.Checked(entries[i][1], request, doc)
    unchanged(entries, progress)
    return checked, len(groups)


def unchanged(entries, progress):
    for slot, entry in enumerate(entries, 1):
        progress.update(stage="files", slot=slot)
        handoff.unchanged(entry)
    progress.pop("slot", None)


def load(folder, expected):
    need(PIN.fullmatch(expected), "CHECK_DIGEST")
    raw = files.read(folder / "review.json", 1 << 20)
    need(transfer.sha(raw) == expected, "WRONG_REVIEW")
    saved = refund_trial.read_json(raw)
    rows = saved["entries"]
    need(saved["schema"] in (review.LEGACY, review.SCHEMA, change.SCHEMA)
         and type(rows) is list and 1 <= len(rows) <= review.LIMIT,
         "REVIEW_COUNT")
    policies = change.rules(saved["change"]["rules"]) if saved["schema"] == change.SCHEMA else None
    entries = [(folder / name(i), row["handoff_sha256"]) for i, row in enumerate(rows, 1)]
    base_schema = review.SCHEMA if policies else saved["schema"]
    return base_schema, entries, policies


def checking(folder, progress):
    """Distinguish repeated host filenames when a caller checks nested reports."""
    if folders := progress.get("report_folders"):
        progress["prefix"] = folders.get(folder, "")


def exact(folder, entries, pages, progress):
    checking(folder, progress)
    progress["stage"] = "review"
    expected = set(pages) | {name(i) for i in range(1, len(entries) + 1)}
    for path in files.directory(folder).iterdir():
        need(path.name in expected, "UNEXPECTED_FILE")
        expected.remove(path.name)
    if expected:
        progress["component"] = min(expected)
        raise ValueError("MISSING_FILE")
    for key, content in pages.items():
        # Use names chosen by the host. Never echo an unexpected directory entry.
        progress["component"] = key
        need(files.read(folder / key, len(content)) == content, "REVIEW_CHANGED")
    progress.pop("component", None)
    unchanged(entries, progress)


def example(pair, folder, progress, checkpoints):
    """Two separate starts. Preserve the first question, two answers, and a literal copy."""
    case, _, guard = handoff.open_case(pair, progress)
    checkpoints.case(pair, guard)
    turn = 2 if len(case.rows) == 3 else 5
    first = desk.begin(case, turn, "none")
    half = desk.deliver(case, first, turn)
    done = desk.deliver(case, half, turn)
    refusal = desk.deliver(case, first, "declined")
    other = desk.begin(case, turn, "none")
    wrong = desk.deliver(case, other, 1)
    rows = [first, done, refusal, half, other, wrong, done]
    entries = []
    for i, doc in enumerate(rows, 1):
        path = folder / name(i)
        packet = handoff.compose(pair, doc, guard)
        io.write_new(path, canonical(packet))
        entries.append((path, digest(packet)))
    guard()
    return entries


def destination(path):
    local = files.ROOT / ".local"
    local.mkdir(exist_ok=True)
    target = files.destination(path or local / ("desk-review-" + uuid4().hex), [])
    recovery.argument(target)
    return target


def checked_command(folder, pin):
    return recovery.WALK + "desk-review --check " + recovery.identity((folder, pin))


def render(report, css):
    return {"index.html": view.page(report, False, css), "english.html": view.page(report, True, css),
            "review.json": canonical(report)}


def verify_saved(pair, progress):
    """Reconstruct every input before using it. A changed page must also block a new comparison."""
    folder, expected = files.directory(pair[0]), pair[1]
    progress["component"] = "review.json"
    schema, entries, policies = load(folder, expected)
    progress.pop("component")
    css = view.style() + (view.style("refund_desk_change.css") if policies else "")
    items, rebuilt = verify(entries, progress)
    progress["component"] = "review.json"
    report = desk_report(items, schema, policies)
    need(digest(report) == expected, "REVIEW_MISMATCH")
    progress.pop("component")
    pages = render(report, css)

    def unchanged_source():
        exact(folder, entries, pages, progress)

    unchanged_source()
    return folder, entries, items, rebuilt, report, unchanged_source


def desk_report(items, schema, policies):
    report = review.compare(items, schema=schema)
    return change.evaluate(report, items, policies) if policies else report


def publish(folder, entries, pages, progress, checkpoints, command):
    progress["stage"] = "save"
    unchanged(entries, progress)
    destination(folder).mkdir()
    checkpoints.pending = command
    copies = []
    for i, (file, pin) in enumerate(entries, 1):
        progress.update(slot=i, stage="save")
        raw = files.read(file, transfer.LIMIT)
        need(transfer.sha(raw) == pin, "TRANSFER_CHANGED")
        path = files.directory(folder) / name(i)
        io.write_new(path, raw)
        copies.append((path, pin))
    progress.pop("slot", None)
    for key, content in pages.items():
        io.write_new(files.directory(folder) / key, content)
    exact(folder, copies, pages, progress)
    unchanged(entries, progress)
    checkpoints.pending = None


def run(args, progress, checkpoints):
    need(not (args.check and args.out), "CHECK_READ_ONLY")
    need(args.select is None or args.check, "SELECT_REVIEW")
    need(not args.check or args.retest is None, "SAVED_RULES")
    policies = (change.rules(args.retest or list(change.DEFAULT))
                if args.retest is not None or args.from_review else None)
    sample = args.new or args.example_case is not None
    folder = destination(args.out) if args.out or sample else None
    css = view.style() if folder else None
    if folder and policies:
        css += view.style("refund_desk_change.css")
    with TemporaryDirectory(prefix=".incoming-", dir=transfer.output_folder(None).parent) as tmp:
        if args.check or args.from_review:
            source, entries, items, rebuilt, report, recheck = verify_saved(args.check or args.from_review, progress)
            if args.check:
                folder = source
        else:
            entries = args.entry
            if sample:
                if args.new:
                    pair = host.prepare(args, progress, checkpoints, None)[0]
                else:
                    try:
                        pair = files.directory(args.example_case[0]), args.example_case[1]
                    except verify_refunds.ERRORS:
                        raise ValueError("EXAMPLE_CASE_DIRECTORY") from None
                entries = example(pair, Path(tmp), progress, checkpoints)
            items, rebuilt = verify(entries, progress)
        need(args.select is None or 1 <= args.select <= len(entries), "POSITION")
        if not args.check:
            report = desk_report(items, review.SCHEMA, policies)
            unchanged(entries, progress)
        pin = digest(report)
        result = {"status": "DESK_REVIEWED", "report": report, "review_sha256": pin,
                  "rebuilt": rebuilt, "new_refund_attempts": progress.get("attempts", 0),
                  "provider_requests": 0, "sdk_calls_this_command": 0, "writes_authorized": False,
                  "legacy_wording": report["schema"] == review.LEGACY, "customer_settlement_verified": False}
        if folder:
            progress["stage"] = "review"
            command = checked_command(folder, pin)
            if not args.check:
                pages = render(report, css)
                if args.from_review:
                    recheck()
                publish(folder, entries, pages, progress, checkpoints, command)
            result.update(folder=str(folder), check=command)
        if args.from_review:
            recheck()
            result["source_review_sha256"] = args.from_review[1]
        if sample:
            result.update(example=True, case=str(pair[0]), case_sha256=pair[1])
        if args.select is not None:
            result["selected"] = view.selected(report, args.select, entries[args.select - 1])
        return result


def main(args):
    progress = {"stage": "input"}
    checkpoints = recovery.Checkpoints(args)
    try:
        with ledger.verified_batch(fresh=args.fresh_tools):
            outcome = run(args, progress, checkpoints)
    except (*verify_refunds.ERRORS, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        reason = str(exc) if type(exc) is ValueError and re.fullmatch("[A-Z_0-9]{2,80}", str(exc)) else "CHECK_INPUT"
        if isinstance(exc, KeyboardInterrupt):
            reason = "INTERRUPTED"
        error = {"status": "REVIEW_STOPPED", "reason": reason, "writes_authorized": False,
                 "slot": progress.get("slot"), **checkpoints.stopped(progress)}
        if not args.json and error["slot"]:
            print(("Check input " if args.en else "请核对位置 ") + str(error["slot"]))
        host.emit(error, args)
        if not args.json:
            view.stopped(reason, args.en, slot=error["slot"])
        return 3
    if args.json:
        host.emit(outcome, args)
    else:
        view.show(outcome, args.en)
    return 2 if outcome["report"]["review"] else 0
