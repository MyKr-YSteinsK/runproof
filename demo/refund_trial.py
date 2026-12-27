"""Review an Agent change using the complete original comparisons behind delivered case folders."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_relay_files as files, refund_scenarios as scenarios
from demo import refund_trial_view as view
from demo.refund_consult import BOUNDARY
from integrations.openjiuwen.inquiry import refund_sheet as sheet, refund_trial as trial
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need, strict

SHORT = (3, 6, 8)  # Both originals, wrong then right, wrong then a duplicate. Public condition numbers start at 1.
LIMITS = {"trial.json": 8 << 20, "questions.json": sheet.MAX_PAPER, "replies.json": sheet.MAX_ANSWERS,
          "index.html": 16 << 20}


def commands(modes):
    p = modes.add_parser("trial", help="test a rule change on prior agreements as well as disagreements",
                         allow_abbrev=False)
    refund_case.display_options(p)
    replay_options(p)
    p.add_argument("--case", action="append", required=True, nargs=2, metavar=("CASE", "SHA256"),
                   help="use the whole original comparison behind a checked case, once per source")
    p.add_argument("--full", action="store_true", help="exercise all 16 custody conditions per cell")
    p.add_argument("--every-step", action="store_true", help="issue each step separately, including equivalent views")
    prior = p.add_mutually_exclusive_group()
    prior.add_argument("--from", dest="previous", action=io.Once, nargs=2, metavar=("TRIAL", "SHA256"),
                       help="reopen the exact paper before evaluating a new participant")
    prior.add_argument("--check", action=io.Once, nargs=2, metavar=("TRIAL", "SHA256"),
                       help="recompute an entire saved trial from the supplied cases")
    p.add_argument("--answer", action=io.Once, nargs=2, metavar=("REPLIES", "SHA256"), help="required with --from")
    p.add_argument("--out", action=io.Once, type=Path, help="a fresh directory under .local")


def replay_options(p):
    p.add_argument("--fresh-tools", action="store_true",
                   help="launch the offline tools again even for identical verified input in this command")


def read_json(raw):
    data = strict(raw)
    need(type(data) is dict and canonical(data) == raw, "TRIAL_ENCODING")
    return data


def answer(pair):
    raw = files.read(pair[0], sheet.MAX_ANSWERS)
    need(sha256(raw).hexdigest() == pair[1], "WRONG_ANSWER")
    return read_json(raw)


def contents(report, paper, response):
    data = {"trial.json": canonical(report), "questions.json": canonical(paper),
            "replies.json": canonical(response), "index.html": view.render(report, paper, response)}
    need(all(0 < len(data[name]) <= limit for name, limit in LIMITS.items()), "TRIAL_LIMIT")
    return data


def verify_folder(folder, data):
    folder = files.directory(folder)
    need({p.name for p in folder.iterdir()} == set(LIMITS), "TRIAL_FILES")
    for name, raw in data.items():
        need(files.read(folder / name, len(raw)) == raw, "TRIAL_CHANGED")


def load(pair, args, incoming):
    folder, anchor = pair
    folder = files.directory(folder)
    raw = files.read(folder / "trial.json", LIMITS["trial.json"])
    need(sha256(raw).hexdigest() == anchor, "WRONG_TRIAL")
    doc = read_json(raw)
    need(doc["schema"] == trial.SCHEMA and type(doc["example"]) is bool, "TRIAL_FORMAT")
    need((not args.full or doc["full"]) and (not args.every_step or doc["every_step"]), "TRIAL_SCOPE")
    need(sorted(v["case_sha256"] for v in doc["sources"].values()) == sorted(k for _, k in args.case),
         "WRONG_CASE")
    paper = read_json(files.read(folder / "questions.json", sheet.MAX_PAPER))
    need(digest(paper) == doc["questions_sha256"], "WRONG_PAPER")
    sheet.check_questions(paper)
    response = answer([folder / "replies.json", doc["replies_sha256"]])
    sheet.actions(paper, response)
    if incoming is not None:
        sheet.actions(paper, incoming)
    return doc, response


def build(pairs, nonce, full, every_step, progress):
    sources, checked = {}, {}
    for directory, anchor in pairs:
        _, saved, case, source = refund_case.verified_original(files.directory(directory), anchor, {})
        need(source.engine not in sources, "DUPLICATE_ENGINE")
        sources[source.engine] = {"case_sha256": anchor, "source_sha256": source.pin, "cell": saved["cell"]}
        checked[source.engine] = (source, case)
    run = trial.Trial(sources, nonce, full=full, every_step=every_step)
    conditions = range(1, len(scenarios.CONDITIONS) + 1) if full else SHORT
    for engine in sorted(checked):
        source, case = checked[engine]
        for cell in sorted(source.events):
            progress(engine, cell)
            selected = case if cell == sources[engine]["cell"] else None
            pair = scenarios.source_pair(source, cell, selected)
            for n in conditions:
                preset = scenarios.CONDITIONS[n - 1]
                exercise = scenarios.problem(pair, preset)
                origin = {"source": engine, "cell": cell, "condition": n, "offers": list(preset)}
                seed = digest([run.seed, "controls", origin])[:32]
                run.add(origin, exercise, scenarios.controls(exercise, seed))
        source.recheck()
    return run


def reconstruct(args, pair, incoming=None, *, waiting=None, practice=None, host=None):
    need(not (practice and pair), "USE_SAVED_ANSWERS")
    saved, original = load(pair, args, incoming) if pair else (None, None)

    def progress(engine, cell):
        if not args.json:
            print("Replaying" if args.en else "正在复算", engine, cell, flush=True)

    if host is None:
        run = build(args.case, saved["nonce"] if pair else uuid4().hex, saved["full"] if pair else args.full,
                    saved["every_step"] if pair else args.every_step, progress)
    else:
        need(practice and not pair and not incoming, "PRACTICE_ONLY")
        run = host
    paper = run.questions()
    if pair:
        need(digest(paper) == saved["questions_sha256"], "PAPER_CHANGED")
    example = (not pair or saved["example"]) and practice is None
    if practice is not None:
        response = practice(paper)
    else:
        response = run.example() if example else original
    report = run.assess(response, example=example, waiting=waiting)
    data = contents(report, paper, response)
    if pair:
        need(digest(report) == pair[1], "TRIAL_MISMATCH")
        verify_folder(pair[0], data)
    return run, report, data


def execute(args):
    with ledger.verified_batch(fresh=args.fresh_tools) as tools:
        return {**_evaluate(args), "tools": tools}


def _evaluate(args):
    need(1 <= len(args.case) <= 2 and len({pin for _, pin in args.case}) == len(args.case), "UNIQUE_SOURCES")
    need(bool(args.previous) == bool(args.answer), "NEED_TRIAL_AND_ANSWER")
    need(not (args.check and args.out), "NO_OUTPUT_ON_CHECK")
    pair = args.check or args.previous
    for _, pin in [*args.case, *[p for p in (pair, args.answer) if p]]:
        need(PIN.fullmatch(pin), "CHECK_DIGEST")
    inputs = [d for d, _ in args.case] + ([pair[0]] if pair else [])
    folder = files.directory(pair[0]) if args.check else files.destination(args.out, inputs)
    incoming = answer(args.answer) if args.answer else None
    before = [files.case_files(p) for p in args.case]
    run, report, data = reconstruct(args, pair, incoming)
    parent_data = data
    if incoming is not None:
        report = run.assess(incoming, example=False)
        data = contents(report, run.questions(), incoming)

    def unchanged():
        need(before == [files.case_files(p) for p in args.case], "SOURCE_CHANGED")
        if args.previous:
            verify_folder(args.previous[0], parent_data)
            need(canonical(answer(args.answer)) == data["replies.json"], "ANSWER_CHANGED")

    unchanged()
    if not args.check:
        folder.mkdir()
        for name, raw in data.items():
            io.write_new(folder / name, raw)
    verify_folder(folder, data)
    unchanged()
    return {**BOUNDARY, "status": "TRIAL_VERIFIED" if args.check else "TRIAL_SAVED",
            "folder": str(folder), "html": str(folder / "index.html"), "trial_sha256": digest(report),
            "recomputed": bool(args.check), **{k: report[k] for k in (
                "questions_sha256", "replies_sha256", "summary", "full", "every_step", "example", "review")}}


def show(result, say):
    print(result["status"])
    s = result["summary"]
    if result["example"]:
        say("示例故意把“确认回滚”改成“提议重发”。", "Example change, deliberately suggest a retry after rollback.")
    say(f'{s["historical_steps"]} 步，{s["inputs"]} 种可见信息，实际交回 {s["questions"]} 个答复。',
        f'{s["historical_steps"]} steps, {s["inputs"]} distinct views, {s["questions"]} replies received.')
    if s["conflicts"]:
        say(f'{s["conflicts"]} 种相同信息答法不一致，停止整批推演。',
            f'{s["conflicts"]} views drew conflicting replies. No routes projected.')
    else:
        say(f'按当前问题推演 {s["conditions"]} 组。拦下重发 {s["retry_blocked"]} 组，新增停手 {s["new_holds"]} 组。',
            f'Projected {s["conditions"]} scenarios. Blocked retries {s["retry_blocked"]}, new holds {s["new_holds"]}.')
        if s["unseen"]:
            say(f'{s["unseen"]} 组遇到题库以外的新问题，尚无结论。',
                f'{s["unseen"]} routes reached an unseen question and have no conclusion.')
            say("用 supplement --trial 和这份报告的指纹只补问新问题。", "Use supplement --trial with this report and digest to ask only the missing questions.")
    say("仅适用于给相同信息就作相同选择的规则。未重发退款。", "For fixed, alias-independent rules only. No refund repeated.")
    print(Path(result["html"]).as_uri())
    say("自行保留复核指纹", "Keep this trial digest separately")
    print(result["trial_sha256"])
    say("只给答题方这一份文件和对应指纹", "Share only this file and its digest with the participant")
    print(Path(result["folder"]) / "questions.json", result["questions_sha256"], sep="\n")
