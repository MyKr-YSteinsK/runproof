"""Issue and collect just the questions missing from a checked synthetic refund trial."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import refund_case, refund_relay_files as files, refund_trial as trial, refund_supplement_view as view
from demo.refund_consult import BOUNDARY
from integrations.openjiuwen import answer_trial as client
from integrations.openjiuwen.inquiry import refund_consult as consult, refund_supplement as engine
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, need

LIMIT = 8 << 20
PRACTICE = ("receipts-first", "operator-first", "example-empty-retry")


def commands(modes):
    p = modes.add_parser("supplement", help="continue a checked trial at the first unanswered view of each route",
                         allow_abbrev=False)
    refund_case.display_options(p)
    trial.replay_options(p)
    p.add_argument("--full", action="store_true", help="use all conditions in a new practice")
    p.add_argument("--every-step", action="store_true", help="issue every occurrence in a new practice")
    p.add_argument("--case", action="append", required=True, nargs=2, metavar=("CASE", "SHA256"))
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--practice", action=io.Once, choices=PRACTICE,
                       help="try a local rule from start to finish. example-empty-retry is intentionally wrong")
    group.add_argument("--trial", action=io.Once, nargs=2, metavar=("TRIAL", "SHA256"),
                       help="issue the first supplement for a trial with unseen questions")
    group.add_argument("--from", dest="previous", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                       help="check a previous supplement before adding one complete answer sheet")
    group.add_argument("--check", action=io.Once, nargs=2, metavar=("FOLDER", "SHA256"),
                       help="rebuild all steps from the original cases and received answers")
    p.add_argument("--answer", action=io.Once, nargs=2, metavar=("REPLIES", "SHA256"), help="required with --from")
    p.add_argument("--compare-with", action=io.Once, choices=client.RULES,
                   help="check every reply against this fixed rule, including the original sheet")
    p.add_argument("--out", action=io.Once, type=Path, help="a fresh directory under .local")


def round_path(n):
    return f"round-{n:02d}"


def contents(session, base):
    doc = session.record()
    data = {"base/" + name: raw for name, raw in base.items()}
    for i, (paper, answer) in enumerate(session.exchanges, 1):
        prefix = round_path(i) + "/"
        data[prefix + "questions.json"] = canonical(paper)
        if answer is not None:
            data[prefix + "replies.json"] = canonical(answer)
    data["index.html"] = view.render(doc, session.exchanges)
    data["supplement.json"] = canonical(doc)
    need(len(data["index.html"]) <= 2 * LIMIT and len(data["supplement.json"]) <= LIMIT, "SUPPLEMENT_LIMIT")
    return data


def verify(folder, expected):
    # Every name comes from the reconstruction. No paths are taken from an incoming report.
    names = {key.partition("/")[0] for key in expected}
    need({p.name for p in files.directory(folder).iterdir()} == names, "SUPPLEMENT_FILES")
    for key in names - {"index.html", "supplement.json"}:
        sub = files.directory(folder / key)
        want = {p.split("/")[1] for p in expected if p.startswith(key + "/")}
        need({p.name for p in sub.iterdir()} == want, "SUPPLEMENT_FILES")
    for name, raw in expected.items():
        need(files.read(folder / name, len(raw)) == raw, "SUPPLEMENT_CHANGED")


def compare(paper, response, rule):
    if rule is not None:
        expected, _ = client.answer(paper, rule)
        need(canonical(expected) == canonical(response), "RULE_MISMATCH")


def restore(args, *, host=None):
    pair = args.previous or args.check
    rule = args.practice or args.compare_with
    practice = bool(args.practice)
    if pair:
        folder = files.directory(pair[0])
        raw = files.read(folder / "supplement.json", LIMIT)
        need(sha256(raw).hexdigest() == pair[1], "WRONG_SUPPLEMENT")
        doc = trial.read_json(raw)
        pages = doc["rounds"]
        need(doc["schema"] == engine.SCHEMA and type(pages) is list and
             1 <= len(pages) <= consult.MAX_STEPS, "SUPPLEMENT_FORMAT")
        need(rule is None or rule == doc["compare_with"], "RULE_CHANGED")
        rule, nonce = doc["compare_with"], doc["nonce"]
        practice = doc.get("practice", False)
        need(type(practice) is bool and (not practice or rule in PRACTICE), "PRACTICE_RULE")
        source = folder / "base", doc["trial_sha256"]
    else:
        source, nonce, pages = args.trial, uuid4().hex, []
    waiting = {}

    def suggest(paper):
        return client.answer(paper, rule)[0]

    run, original, base = trial.reconstruct(args, source, waiting=waiting, host=host,
                                           practice=suggest if args.practice else None)
    compare(run.questions(), trial.read_json(base["replies.json"]), rule)
    session = engine.Supplement(original, waiting, nonce, compare_with=rule, practice=practice)
    if args.practice:
        while session.pending:
            session.accept(suggest(session.pending))
    for n, page in enumerate(pages, 1):
        need(session.pending and page["questions_sha256"] == digest(session.pending), "WRONG_ROUND")
        if page["replies_sha256"] is None:
            need(n == len(pages), "UNANSWERED_ROUND")
            break
        response = trial.answer((folder / round_path(n) / "replies.json", page["replies_sha256"]))
        compare(session.pending, response, rule)
        session.accept(response)
    if practice:
        need(session.record()["state"] == "FINISHED", "INCOMPLETE_PRACTICE")
    if pair:
        need(digest(session.record()) == pair[1], "SUPPLEMENT_MISMATCH")
    return session, base


def execute(args):
    need(1 <= len(args.case) <= 2 and len({pin for _, pin in args.case}) == len(args.case), "UNIQUE_SOURCES")
    need(bool(args.previous) == bool(args.answer), "NEED_SUPPLEMENT_AND_ANSWER")
    need(not (args.out and args.check), "NO_OUTPUT_ON_CHECK")
    need(args.practice or not (args.full or args.every_step), "USE_TRIAL_SCOPE")
    need(not (args.practice and args.compare_with), "PRACTICE_RULE")
    previous = args.previous or args.check or args.trial
    for _, pin in [*args.case, *[p for p in (previous, args.answer) if p]]:
        need(PIN.fullmatch(pin), "CHECK_DIGEST")
    prior = files.directory(previous[0]) if previous else None
    inputs = [p for p, _ in args.case] + ([prior] if prior else [])
    folder = prior if args.check else files.destination(args.out, inputs)
    incoming = trial.answer(args.answer) if args.answer else None
    before = [files.case_files(p) for p in args.case]
    with ledger.verified_batch(fresh=args.fresh_tools) as tools:
        session, base = restore(args)
        data = contents(session, base)
        parent = data
        if args.previous or args.check:
            verify(prior, parent)
        if incoming is not None:
            need(session.pending, "NOT_WAITING")
            compare(session.pending, incoming, session.meta["compare_with"])
            session.accept(incoming)
            data = contents(session, base)

    def unchanged():
        need(before == [files.case_files(p) for p in args.case], "SOURCE_CHANGED")
        if args.trial:
            trial.verify_folder(prior, base)
        elif args.previous:
            verify(prior, parent)
            need(canonical(trial.answer(args.answer)) == canonical(incoming), "ANSWER_CHANGED")

    unchanged()
    if not args.check:
        folder.mkdir()
        for name in ["base", *(round_path(n + 1) for n in range(len(session.rounds)))]:
            (folder / name).mkdir()
        # A partial write cannot publish a final receipt. The manifest is the last member.
        for name, raw in data.items():
            io.write_new(folder / name, raw)
    verify(folder, data)
    unchanged()
    doc = session.record()
    n = len(session.rounds)
    return {**BOUNDARY, "status": "SUPPLEMENT_VERIFIED" if args.check else "SUPPLEMENT_SAVED",
            "folder": str(folder), "html": str(folder / "index.html"), "recomputed": bool(args.check),
            "practice": doc.get("practice", False), "round": n, "tools": tools,
            "supplement_sha256": digest(doc),
            "questions": str(folder / round_path(n) / "questions.json") if session.pending else None,
            "questions_sha256": digest(session.pending) if session.pending else None,
            **{k: doc[k] for k in ("trial_sha256", "parent_sha256", "state", "summary", "review", "compare_with")}}


def show(result, say):
    print(result["status"])
    s = result["summary"]
    if result["state"] == "CONFLICT":
        say("相同信息收到不同建议，整批停止推演。", "The same facts drew conflicting suggestions. Entire trial stopped.")
    else:
        say(f'共 {s["conditions"]} 组，已有处置 {s["resolved"]} 组，拦下重发 {s["retry_blocked"]} 组。',
            f'{s["conditions"]} routes, {s["resolved"]} outcomes, {s["retry_blocked"]} retries blocked.')
    if result["questions"]:
        say(f'还差 {s["unseen"]} 组。只交出本轮 {s["pending"]} 题和题目指纹。',
            f'{s["unseen"]} routes still open. Share only these {s["pending"]} questions and their digest.')
        print(result["questions"], result["questions_sha256"], sep="\n")
    if result["practice"]:
        say("本机规则练习，未向外部发题。", "Offline practice. No questions were sent externally.")
    if result["compare_with"]:
        print(result["compare_with"])
    say("仅复核已收到的建议。未验证答题者身份。没有再次退款。", "Replies only. Identity unverified. No refund repeated.")
    print(Path(result["html"]).as_uri())
    say("自己保留此补问记录和指纹", "Keep this private record and its digest")
    print(result["folder"], result["supplement_sha256"], sep="\n")
