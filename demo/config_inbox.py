"""Read-only handoff for multiple interrupted synthetic saves. Only practice creates SQLite exercises."""
from pathlib import Path
import os
import sqlite3
import subprocess
from uuid import uuid4

from community.openjiuwen import review_evidence as portable
from community.openjiuwen.review_refunds import Once, Parser
from demo import config_inbox_view, config_save_case as case, config_save_fixture as fixture
from integrations.config_center.save_evidence import MAX_ARTIFACT_BYTES
from integrations.jiuwenswarm.saved_files import read_saved_file, require_received_directory
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import config_inbox as inbox, policy, ticket
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict


def parse(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    commands = p.add_subparsers(dest="action", required=True)
    pair = ("FILE", "SHA256")
    for mode in ("practice", "ask", "offer", "review", "verify"):
        cmd = commands.add_parser(mode, allow_abbrev=False)
        if mode in ("ask", "review"):
            cmd.add_argument("--case", required=True, action="append", nargs=2, metavar=("DIR", "SHA256"))
        if mode == "offer":
            cmd.add_argument("--request", action=Once, required=True, nargs=2, metavar=pair)
            cmd.add_argument("--allow-row", action="append", required=True, type=int)
            cmd.add_argument("--candidate", action="append", nargs=2, metavar=pair, default=[])
        if mode == "review":
            cmd.add_argument("--register", action=Once, required=True, nargs=2, metavar=pair)
            cmd.add_argument("--file", type=Path, action="append", default=[], help="earlier delivery")
            cmd.add_argument("--later", type=Path, action="append", default=[], help="later delivery")
            dest = cmd.add_mutually_exclusive_group(required=True)
            dest.add_argument("--check", action=Once, nargs=2, metavar=("RESULT", "SHA256"))
            dest.add_argument("--out", action=Once, type=Path)
        elif mode == "verify":
            cmd.add_argument("received", type=Path, help="portable directory produced by practice")
            cmd.add_argument("pin", help="independently saved report SHA-256")
        else:
            cmd.add_argument("--out", action=Once, type=Path, required=mode != "practice")
        if mode in ("review", "practice"):
            cmd.add_argument("--sdk-python", action=Once, type=Path, help="locked offline SDK for new inquiries")
        language = cmd.add_mutually_exclusive_group()
        language.add_argument("--json", action="store_true")
        language.add_argument("--en", action="store_true")
    return p.parse_args(argv)


def _file(path, expected=None, limit=MAX_ARTIFACT_BYTES):
    path = Path(os.path.abspath(path))
    require_received_directory(case.ROOT, path.parent, allow_local_root=True)
    raw = read_saved_file(path, limit)
    need(0 < len(raw) <= limit, "FILE_SIZE")
    if expected is not None:
        need(portable.digest(raw) == expected, "WRONG_FILE")
    return raw


def _folder(path):
    return require_received_directory(case.ROOT, path)


def _cases(pairs):
    need(1 <= len(pairs) <= inbox.MAX_CASES, "CASE_COUNT")
    return [inbox.Held.from_case(*case._read_case(_folder(p), h)) for p, h in pairs]


def _fresh(path, cases=(), sdk=None):
    if path:
        absolute = Path(os.path.abspath(path))
        need(absolute.is_relative_to(case.ROOT / ".local") and absolute != case.ROOT / ".local", "OUTPUT_SCOPE")
        if absolute.parent != case.ROOT / ".local":
            _folder(absolute.parent)
        need(all(not absolute.is_relative_to(_folder(p)) for p, _ in cases), "INSIDE_CASE")
        for parent in absolute.parents:
            if parent == case.ROOT / ".local":
                break
            need(not any(os.path.lexists(parent / n) for n in ("report.json", "case.json", "register.json"))
                 and not (os.path.lexists(parent / "review") and os.path.lexists(parent / "catalog")),
                 "INSIDE_EVIDENCE")
    return case.new_target(path, "inbox-" + uuid4().hex, sdk)


def _offer(request, grants, candidates, output):
    raw = _file(*request)
    doc = strict(raw)
    need(canonical(doc) == raw, "REQUEST_BYTES")
    inbox.scope(doc, grants)
    need(len(candidates) <= inbox.MAX_FILES, "FILE_COUNT")
    items = [inbox.Capture.parse(_file(*spec)) for spec in candidates]
    register, chosen, scanned = inbox.offer(doc, grants, items)
    dest = _fresh(output)
    files = {}
    for n, pin in enumerate(sorted(chosen), 1):
        name = f"capture-{n:02}.json"
        need(fixture.write(dest / name, chosen[pin]) == pin, "WRITE")
        files[pin] = name
    registered = fixture.write(dest / "register.json", register)
    return {"register_sha256": registered, "offered": len(files), "folder": str(dest),
            "copies": sum(s["result"] == "COPY" for s in scanned),
            "excluded": sum(s["result"] in ("ORIGINAL", "OUTSIDE") for s in scanned),
            "files": files, "private_selection": scanned, "sent": False}


def _exact(folder, expected):
    with os.scandir(_folder(folder)) as entries:
        names = set(expected)
        for entry in entries:
            need(entry.name in names, "EXTRA_FILE")
            names.remove(entry.name)
        need(not names, "MISSING_FILE")


def _check_files(folder, raw, files):
    _exact(folder, files)
    for name, expected in files.items():
        present = raw if name == "report.json" else _file(folder / name, limit=len(expected))
        need(present == expected, "REPORT_MISMATCH")


def _claim(folder, pin):
    saved = _file(folder / "report.json", pin, portable.MIB)
    claim = strict(saved)
    need(type(claim) is dict and claim.get("schema") == inbox.REPORT, "REPORT_TYPE")
    return saved, claim


def _run(cases, register, early, late, *, output=None, check=None, sdk=None, exercise=None):
    """Build once from the selected bytes. Replaying a saved trace never starts its SDK."""
    need(not check or (sdk is None and output is None), "CHECK_ONLY")
    need(len(early) + len(late) <= inbox.MAX_FILES, "FILE_COUNT")
    held = _cases(cases)
    raw = _file(*register)
    values = [inbox.Capture.parse(_file(p)) for p in [*early, *late]]
    batch = inbox.prepare(held, raw, register[1], values[:len(early)], values[len(early):])
    if check:
        folder, (saved, claim) = check

        def replay(i, source):
            packet = ticket.verify(strict(_file(folder / f"ticket-{i:02}.json", limit=ticket.MAX_BYTES)))
            return packet["entries"][-1]["report"]

        engine = claim.get("engine")
        report, docs = inbox.review(batch, engine=engine, inquire=replay if engine == policy.FIXTURE else None)
        need(canonical(report) == saved, "REPORT_MISMATCH")
    else:
        root = _fresh(output, cases, sdk if exercise is None else None)
        folder = root / "result"
        if sdk:
            with native.session(sdk, (exercise or root) / "framework") as agent:
                report, docs = inbox.review(batch, engine=policy.FIXTURE,
                                            dispatch=lambda view: native.run_registered(agent, view, "evidence_review"),
                                            inquire=lambda i, src: agent.run(src))
        else:
            report, docs = inbox.review(batch)
    manifest = {f"ticket-{i:02}.json": canonical(doc) for i, doc in docs.items()}
    manifest["report.json"] = canonical(report)
    manifest["index.html"] = config_inbox_view.render(manifest)
    if not check:
        folder.mkdir()
        for name in sorted(manifest, key=lambda n: n == "report.json"):
            fixture.write(folder / name, manifest[name])
        saved = _file(folder / "report.json", digest(report), portable.MIB)
    _check_files(folder, saved, manifest)
    final = report["rounds"][-1]
    return {"folder": str(folder), "html": (folder / "index.html").as_uri(), "report_sha256": digest(report),
            "checked_only": bool(check), "engine": report["engine"], "inquiries": len(docs),
            "tools": [[s["tool"] for s in r["evidence"]["trace"]] for r in report["rounds"]],
            "confirmed": final["confirmed"], "pending": final["pending"], "outside": final["outside"],
            "missing": len(final["missing"]), "copies": final["copies"],
            "review": bool(final["pending"] or final["outside"] or final["evidence"]["review"])}


# The exercise layout is fixed. No path is read from a received JSON file.
def _exercise_inputs(base, pins, register_pin):
    need(type(pins) is list and len(pins) == 4 and all(type(p) is str and PIN.fullmatch(p) for p in pins),
         "EXERCISE_CASES")
    need(type(register_pin) is str and PIN.fullmatch(register_pin), "EXERCISE_REGISTER")
    cases = [(base / f"case-{i:02}", h) for i, h in enumerate(pins, 1)]
    files = [base / f"file-{i:02}" / "snapshot.json" for i in range(1, 6)]
    return cases, (base / "catalog" / "register.json", register_pin), files[:3], files[3:]


def _verify(base, pin):
    """An extra same-name delivery must never disappear behind a previously valid result."""
    folder = base / "review" / "result"
    saved, doc = _claim(folder, pin)
    cases, book, early, late = _exercise_inputs(base, doc.get("case_pins"), doc.get("register_sha256"))
    files = early + late
    _exact(base, ["catalog", "review", *(p.name for p, _ in cases), *(p.parent.name for p in files)])
    _exact(base / "catalog", ["register.json"])
    _exact(base / "review", ["result"])
    for path in files:
        _exact(path.parent, [path.name])
    return _run(cases, book, early, late, check=(folder, (saved, doc))) | {"received": str(base)}


def _practice(args):
    root = _fresh(args.out, sdk=args.sdk_python)
    base = root / "received"
    base.mkdir()
    pins, candidates = [], []
    for number, mode in enumerate(("keep", "note", "restore", "value"), 1):
        custodian = {}
        old, pin = case.create(root / f"source-{number:02}", mode, "missing", None, custodian=custodian)
        target = base / f"case-{number:02}"
        target.mkdir()
        for name in (*case.FILES, "case.json"):
            fixture.write(target / name, _file(old / name, limit=case.LIMIT))
        candidates.append((Path(custodian["path"]), custodian["sha256"]))
        pins.append(pin)
    # Deliberately conflicting copy, kept apart from the four original captures.
    other = strict(_file(*candidates[1]))
    other["current"] = fixture.state(3, *fixture.GOAL)
    changed = root / "changed-description.json"
    candidates.append((changed, fixture.write(changed, canonical(other))))
    cases = [(base / f"case-{i:02}", h) for i, h in enumerate(pins, 1)]
    query = root / "request.json"
    pin = fixture.write(query, canonical(inbox.request(_cases(cases))))
    offered = _offer((query, pin), [1, 2, 3], candidates + candidates[:1], root / "offered")
    book = root / "offered" / "register.json"
    (base / "catalog").mkdir()
    register_pin = fixture.write(base / "catalog" / "register.json", _file(book, offered["register_sha256"]))
    inputs = _exercise_inputs(base, pins, register_pin)
    # 1 arrives twice. The alternative for 2 and the only new capture for 3 arrive later.
    for dest, k in zip(inputs[2] + inputs[3], (0, 1, 0, 4, 2)):
        dest.parent.mkdir()
        expected = candidates[k][1]
        source = book.parent / offered["files"][expected]
        fixture.write(dest, _file(source, expected))
    return _run(*inputs, output=base / "review", sdk=args.sdk_python, exercise=root) | {"received": str(base)}


def execute(args):
    if args.action == "ask":
        doc = inbox.request(_cases(args.case))
        folder = _fresh(args.out, args.case)
        pin = fixture.write(folder / "request.json", canonical(doc))
        return {"folder": str(folder), "request_sha256": pin, "cases": len(doc["rows"]), "sent": False}
    if args.action == "offer":
        return _offer(args.request, args.allow_row, args.candidate, args.out)
    if args.action == "review":
        check = None
        if args.check:
            need(args.sdk_python is None, "CHECK_ONLY")
            folder = _folder(args.check[0])
            check = folder, _claim(folder, args.check[1])
        return _run(args.case, args.register, args.file, args.later, output=args.out,
                    check=check, sdk=args.sdk_python)
    if args.action == "verify":
        return _verify(_folder(args.received), args.pin)
    return _practice(args)


def main(argv=None):
    args = parse(argv)
    try:
        result = execute(args)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError, RecursionError, OverflowError,
            sqlite3.Error, subprocess.SubprocessError) as exc:
        result = portable.invalid(exc)
    code = 3 if result.get("status") == "INVALID" else 2 if result.get("review") else 0
    result.update(command=args.action, provider_requests=0, issuer_verified=False, writes_authorized=False)
    if args.json:
        print(canonical(result).decode("ascii"))
    else:
        config_inbox_view.show(result, args.en)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
