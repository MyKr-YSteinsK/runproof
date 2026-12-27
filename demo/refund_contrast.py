"""Reopen two separately anchored inquiries; share just one detached question with a third participant."""
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from community.openjiuwen import evidence, review_refunds as io
from demo import refund_case, refund_consult as host, refund_contrast_view as view, refund_relay_files as files
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_contrast as comparison
from integrations.openjiuwen.inquiry.sources import canonical, digest, need, strict


def commands(modes):
    p = modes.add_parser("contrast", help="locate the first difference in two independently verified inquiries",
                         allow_abbrev=False)
    refund_case.display_options(p)
    p.add_argument("--case", required=True, action=io.Once, nargs=2, metavar=("CASE", "SHA256"))
    p.add_argument("--example", action="store_true", help="try the same delayed original with two offline rules")
    for key in comparison.SIDES:
        p.add_argument("--" + key, action=io.Once, nargs=2, metavar=("CONSULTATION", "SHA256"))
        host.input_options(p, key + "-")
    dest = p.add_mutually_exclusive_group()
    dest.add_argument("--out", action=io.Once, type=Path, help="new local directory")
    dest.add_argument("--check", action=io.Once, nargs=2, metavar=("COMPARISON", "SHA256"),
                      help="recheck an existing comparison including its question and page")
    p.add_argument("--answer", action=io.Once, nargs=2, metavar=("REPLY", "SHA256"),
                   help="with --check only, compare one separate answer without executing it")


def sides(args, folder, prior):
    result = {}
    for key, rule in zip(comparison.SIDES, ("one_pass", "local_rule"), strict=True):
        pair = getattr(args, key)
        side = SimpleNamespace(case=args.case, **{k: getattr(args, f"{key}_{k}") for k in ("scenario", "item", "offer")})
        if args.example:
            need(not (pair or side.scenario or side.item or side.offer), "EXAMPLE_INPUTS")
            if prior:
                pair = [folder / key, prior[key]["consult_sha256"]]
        else:
            need(pair, "NEED_BOTH_CONSULTATIONS")
        record = host.saved(pair, "consult.json") if pair else None
        if record is not None:
            source = record["input"]["source"]
            need(source["kind"] == "case" and source["case_sha256"] == args.case[1], "DIFFERENT_CASE")
            if args.example:
                need(record["participant"] == rule, "EXAMPLE_RULE")
        result[key] = SimpleNamespace(args=side, pair=pair, record=record, rule=rule)
    return result


def example(problem, rule):
    run = consult.Consultation(problem, uuid4().hex, participant=rule)
    while not run.outcome:
        run.choose(consult.select(run.prompt(), passes=1 if rule == "one_pass" else 0))
    return run


def build(inputs, origin):
    runs = []
    for side in inputs.values():
        problem = host.inputs(side.args, origin)
        if side.pair:
            run = consult.rebuild(problem, side.record)
        else:
            trial = example(problem, side.rule)
            run = consult.rebuild(problem, trial.record())
        need(run.outcome is not None, "INCOMPLETE_CONSULT")
        runs.append(run)
    return runs


def verify_sources(inputs, runs, case, snapshot):
    for side, run in zip(inputs.values(), runs, strict=True):
        if side.pair:
            host.complete(run, files.directory(side.pair[0]), False, [])
        host.check_selected(side.args, run)
    need(snapshot == files.case_files(case), "SOURCE_CHANGED")


def contents(report, prompt):
    out = {"index.html": view.render(report, prompt)}
    if prompt:
        out["prompt.json"] = canonical(prompt)
    out["contrast.json"] = canonical(report)
    return out


def verify_output(folder, expected, example):
    names = set(expected) | (set(comparison.SIDES) if example else set())
    need({p.name for p in files.directory(folder).iterdir()} == names, "CONTRAST_FILES")
    for name, data in expected.items():
        need(files.read(folder / name, len(data)) == data, "CONTRAST_CHANGED")


def answer(pair):
    raw = files.read(pair[0], 4096)
    need(evidence.digest(raw) == pair[1], "WRONG_REPLY")
    return strict(raw)


def execute(args):
    need(not args.answer or args.check, "CHECK_BEFORE_REPLY")
    checking = bool(args.check)
    prior = host.saved(args.check, "contrast.json") if checking else None
    if checking:
        need(prior["example"] is args.example, "CHECK_EXAMPLE")
        folder = files.directory(args.check[0])
    else:
        dirs = [p[0] for p in (args.left, args.right) if p]
        folder = files.destination(args.out, [args.case[0], *dirs])
    inputs = sides(args, folder, prior)
    if not checking:
        for side in inputs.values():
            paths = [path for _, path, _ in side.args.offer or [] if path not in consult.NO_FILE]
            for path in [*paths, *(side.args.item or [])]:
                need(not Path(os.path.abspath(path)).is_relative_to(folder), "OUTPUT_INSIDE_INPUT")
    reply = answer(args.answer) if args.answer else None
    snapshot = files.case_files(args.case)
    origin = files.from_case(args.case, "other")
    need(snapshot == files.case_files(args.case), "SOURCE_CHANGED")
    runs = build(inputs, origin)
    verify_sources(inputs, runs, args.case, snapshot)
    nonce = prior["nonce"] if checking else uuid4().hex
    report, prompt = comparison.compare(*runs, nonce, example=args.example)
    expected = contents(report, prompt)
    if checking:
        need(canonical(prior) == expected["contrast.json"], "CONTRAST_MISMATCH")
    else:
        folder.mkdir()
        if args.example:
            for key, run in zip(comparison.SIDES, runs, strict=True):
                host.complete(run, folder / key, True, [])
                inputs[key].pair = [folder / key, report[key]["consult_sha256"]]
        for name, data in expected.items():
            io.write_new(folder / name, data)
    verify_output(folder, expected, args.example)
    verify_sources(inputs, runs, args.case, snapshot)
    response = None
    if args.answer:
        need(canonical(reply) == canonical(answer(args.answer)), "ANSWER_CHANGED")
        response = comparison.assess(report, prompt, reply)
    return {**host.BOUNDARY, "status": "CONTRAST_VERIFIED" if checking else "CONTRAST_SAVED",
            "folder": str(folder), "html": str(folder / "index.html"), "contrast_sha256": digest(report),
            "prompt_sha256": report["prompt_sha256"], "review": report["review"], "recomputed": checking,
            "comparison": report, "answer": response}


def show(result, say):
    print(result["status"])
    report = result["comparison"]
    say(*view.finding(report))
    for side in comparison.SIDES:
        say(*view.summary(report, side))
    say(*view.ORIGINAL[report["original"]])
    for note in view.notes(report):
        say(*note)
    if result["review"]:
        say("仍需人工复核。", "Manual review is still required.")
    say("两份记录不能当作两票。不要重发退款。", "Do not count records as votes or retry the refund.")
    print(Path(result["html"]).as_uri())
    say("单独保留对照指纹。", "Keep this comparison digest separately.")
    print(result["contrast_sha256"])
    if result["answer"]:
        say(*view.answer(result["answer"]))
    elif result["prompt_sha256"]:
        say("只交出这一问与指纹。", "Share only this question and its digest.")
        print(Path(result["folder"]) / "prompt.json", result["prompt_sha256"], sep="\n")
