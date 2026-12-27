"""Replay two fixed-policy submissions under the same original and delivery conditions."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, refund_positions as positions, review_refunds as io
from demo import refund_case, refund_relay_files as files, refund_supplement as extra, refund_trial as trial
from demo import refund_versions_view as view
from demo.refund_consult import BOUNDARY
from integrations.openjiuwen.inquiry import refund_versions as engine
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need

LIMIT = 8 << 20


def commands(modes):
    p = modes.add_parser("compare-versions", allow_abbrev=False,
                         help="trace different choices and retry advice in two trials or follow-ups")
    refund_case.display_options(p)
    p.add_argument("--case", action="append", required=True, nargs=2, metavar=("CASE", "SHA256"))
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument("--left", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                       help="first trial or supplement, with --right")
    modes.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                       help="rebuild the entire saved comparison, both inputs and every queue")
    modes.add_argument("--practice", action="store_true", help="test two rules on the very same paper")
    p.add_argument("--right", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"))
    p.add_argument("--full", action="store_true", help="practice with all 16 delivery conditions per cell")
    p.add_argument("--every-step", action="store_true", help="issue every occurrence for practice")
    p.add_argument("--out", action=io.Once, type=Path, help="new folder under .local")


def _side(args, pair, host=None, rule=None):
    folder = files.directory(pair[0]) if pair else None
    options = SimpleNamespace(case=args.case, json=args.json, en=args.en, previous=None, check=pair,
                              practice=rule, compare_with=None, trial=None, full=args.full, every_step=args.every_step)
    if folder is not None and "trial.json" in {p.name for p in folder.iterdir()}:
        run, initial, data = trial.reconstruct(options, pair)
        return engine.Side.checked(initial, run.questions()), data
    session, base = extra.restore(options, host=host)
    data = extra.contents(session, base)
    if folder:
        extra.verify(folder, data)
    initial = trial.read_json(base["trial.json"])
    paper = trial.read_json(base["questions.json"])
    return engine.Side.checked(initial, paper, session), data


def _checked_inputs(pair, precheck):
    folder = files.directory(pair[0])
    raw = files.read(folder / "versions.json", LIMIT)
    need(sha256(raw).hexdigest() == pair[1], "WRONG_COMPARISON")
    report = trial.read_json(raw)
    need(report["schema"] == engine.SCHEMA, "COMPARISON_FORMAT")
    if precheck:
        precheck(report)  # Only reject early. Acceptance always requires a full replay below.
    # Only fixed names, never an incoming filename or absolute path.
    return [(folder / k, report["sides"][k]["sha256"]) for k in engine.SIDES]


def verify_tree(root, data):
    """Check the entire bounded tree, including both independently usable records."""
    directories = {"": set()}
    for name in data:
        parent = ""
        for part in name.split("/"):
            directories.setdefault(parent, set()).add(part)
            parent = parent + "/" + part if parent else part
    for sub, names in directories.items():
        folder = files.directory(root / sub)
        need({p.name for p in folder.iterdir()} == names, "COMPARISON_FILES")
    for name, raw in data.items():
        need(files.read(root / name, len(raw)) == raw, "COMPARISON_CHANGED")


def _assemble(args, pairs):
    host, rules = None, (None, None)
    if args.practice:
        def progress(engine, cell):
            if not args.json:
                print("Checking" if args.en else "正在核对", engine, cell, flush=True)

        host = trial.build(args.case, uuid4().hex, args.full, args.every_step, progress)
        rules = "receipts-first", "example-empty-retry"
    sides, original = [], []
    for pair, rule in zip(pairs, rules, strict=True):
        side, data = _side(args, pair, host, rule)
        sides.append(side)
        original.append(data)
    report = engine.compare(*sides)
    report["queues"], output = positions.build(report)
    for name, data in zip(engine.SIDES, original, strict=True):
        output.update({name + "/" + k: raw for k, raw in data.items()})
    output["index.html"] = view.render(report, sides)
    output["versions.json"] = canonical(report)
    need(len(output["index.html"]) <= 2 * LIMIT and len(output["versions.json"]) <= LIMIT, "COMPARISON_LIMIT")
    return report, output, original, sides


def reconstruct(args, *, precheck=None):
    """Create or verify a comparison, with a final check the recipient can repeat before saving."""
    need(1 <= len(args.case) <= 2 and len({p for _, p in args.case}) == len(args.case), "UNIQUE_SOURCES")
    need(bool(args.left) == bool(args.right), "NEED_BOTH_VERSIONS")
    need(args.practice or not (args.full or args.every_step), "USE_TRIAL_SCOPE")
    need(not (args.check and args.out), "NO_OUTPUT_ON_CHECK")
    for pair in [*args.case, args.left, args.right, args.check]:
        need(not pair or PIN.fullmatch(pair[1]), "CHECK_DIGEST")
    pairs = _checked_inputs(args.check, precheck) if args.check else [args.left, args.right]
    sources = [p[0] for p in [*args.case, *pairs] if p]
    dest = files.directory(args.check[0]) if args.check else files.destination(args.out, sources)
    before = [files.case_files(p) for p in args.case]
    with ledger.verified_batch(fresh=args.fresh_tools) as tools:
        report, output, originals, sides = _assemble(args, pairs)

    def unchanged():
        need([files.case_files(p) for p in args.case] == before, "SOURCE_CHANGED")
        if args.check:
            verify_tree(dest, output)
        else:
            for pair, data in zip(pairs, originals, strict=True):
                if pair:
                    verify_tree(files.directory(pair[0]), data)

    if args.check:
        need(digest(report) == args.check[1], "COMPARISON_MISMATCH")
    else:
        unchanged()
        dest.mkdir()
        # Recheck all inputs before creating the final receipt. Incomplete output is not a handoff.
        for name, raw in output.items():
            if name != "versions.json":
                (dest / name).parent.mkdir(parents=True, exist_ok=True)
                io.write_new(dest / name, raw)
        unchanged()
        io.write_new(dest / "versions.json", output["versions.json"])
        verify_tree(dest, output)
    unchanged()
    return dest, report, output, sides, tools, unchanged


def execute(args):
    dest, report, _, _, tools, _ = reconstruct(args)
    return {**BOUNDARY, "status": "VERSIONS_VERIFIED" if args.check else "VERSIONS_SAVED",
            "recomputed": bool(args.check), "folder": str(dest), "html": str(dest / "index.html"),
            "versions_sha256": digest(report), "tools": tools, "review": True,
            "positions": [{"folder": str(dest / q["folder"]), "source": q["source"], "count": len(q["items"]),
                           "positions_sha256": q["positions_sha256"]} for q in report["queues"]],
            **{k: report[k] for k in ("state", "summary", "sides", "same_record", "same_initial_choices")}}


def show(result, say):
    print(result["status"])
    total = result["summary"]
    if result["state"] != "COMPLETE":
        say("有冲突、待答或未形成处置建议的记录。未出具整批查询清单。",
            "Conflicting, pending or non-decision replies. No complete advice queue.")
    say(f'共 {total["conditions"]} 组，{total["paired"]} 组两边都有处置，{total["retry"]} 组有重发建议。',
        f'{total["conditions"]} routes, {total["paired"]} paired outcomes, {total["retry"]} with retry advice.')
    if total["later_retry"]:
        say(f'其中 {total["later_retry"]} 组先有别的分歧，之后才提议重发。',
            f'{total["later_retry"]} proposed a retry after an earlier split.')
    if result["same_record"]:
        say("两份是同一份记录。", "Both sides are the same record.")
    say("保留原案和两边证据。需人工复核，没有再次退款。", "Keep both records. Review manually. No refund repeated.")
    print(Path(result["html"]).as_uri())
    say("复核目录和独立保留的指纹", "Comparison folder and digest to keep separately")
    print(result["folder"], result["versions_sha256"], sep="\n")
