"""Build or replay a portable, offline original-selection exercise."""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import prepare_openjiuwen as setup, refund_relay_files as files, refund_trial
from demo.offer_translations import by_note
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import offer_cases, offer_policy, offer_study
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need, read_bytes

REFERENCE = "9de5e88ca5bb4e0d37044de446d3eb46672c4301934e573e1ac6f6f3ad160179"
LIMIT = 1 << 20
TEMPLATE = Path(__file__).with_name("evidence_choice.html")


def destination(path):
    setup.local(files.ROOT, ".local").mkdir(exist_ok=True)
    return files.destination(path or files.ROOT / ".local" / ("choices-" + uuid4().hex), [])


def record(pair):
    if pair is None:
        archive = Path(offer_cases.__file__).with_name("offer_choices.json")
        raw = read_bytes(archive, LIMIT)
        expected = REFERENCE
    else:
        path, expected = pair
        raw = files.read(path, LIMIT)
    need(PIN.fullmatch(expected) and ledger.digest(raw) == expected, "WRONG_RECORD")
    return refund_trial.read_json(raw)


def page(report):
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    data = {"report": report, "pin": digest(report), "targets": offer_policy.TARGETS, "names": offer_cases.NAMES,
            "reference": report["record_sha256"] == REFERENCE, "translations": by_note()}
    content = canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace("@@DATA@@", content).encode("utf-8")


def verify(folder, contents):
    need({p.name for p in files.directory(folder).iterdir()} == set(contents), "EXERCISE_FILES")
    for name, raw in contents.items():
        need(files.read(folder / name, LIMIT) == raw, "EXERCISE_CHANGED")


def check_choice(raw, report):
    item = refund_trial.read_json(raw)
    fields(item, "schema", "report_sha256", "number", "position", "replaced", "status")
    need(item["schema"] == "runproof-evidence-choice-receipt/v1" and item["report_sha256"] == digest(report),
         "OTHER_EXERCISE")
    number, position = item["number"], item["position"]
    need(type(number) is int and 1 <= number <= len(report["rows"])
         and type(position) is int and 0 <= position <= 3 and type(item["replaced"]) is bool, "CHOICE")
    case = offer_cases.cases()[number - 1]
    need(not item["replaced"] or case.variant == 0, "NOT_A_CONTROL")
    context, before = offer_study.start(case.slot, offer_study.ORIGINALS[case.slot])
    result = offer_study.one(case, context, before, position, replaced=item["replaced"])
    need(item["status"] == result["status"], "FALSE_MATCH")
    return {**result, "number": number, "replaced": item["replaced"], "choice_sha256": ledger.digest(raw)}


@contextmanager
def worker(sdk, target, progress):
    if sdk is None:
        yield None
        return
    need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    folder = destination(target.with_name(target.name + "-sdk"))
    progress["audit"] = str(folder)
    with native.session(sdk, folder) as bridge:
        def dispatch(case):
            result = native.run_registered(bridge, case, "evidence_review")
            progress["sdk_calls"] += len(result)
            return result
        yield dispatch


def run(args, progress):
    checking = args.command == "check"
    receipt_only = args.command == "verify-choice"
    progress.update(sdk_calls=0, provider_requests=0)
    selection = None
    if (checking or receipt_only) and args.choice:
        selection = files.read(args.choice[0], 2048)
        need(ledger.digest(selection) == args.choice[1], "WRONG_CHOICE")
    if checking:
        target = files.directory(args.folder)
        raw = files.read(target / "report.json", LIMIT)
        need(PIN.fullmatch(args.pin) and ledger.digest(raw) == args.pin, "WRONG_REPORT")
        expected = refund_trial.read_json(raw)
        pair = target / "answers.json", expected["record_sha256"]
    elif receipt_only:
        pair, target = None, None
    else:
        pair, target = args.record, destination(args.out)
    saved = record(pair)
    with ledger.verified_batch(fresh=args.fresh_tools):
        with worker(args.sdk_python if args.command == "practice" else None, target, progress) as dispatch:
            report = offer_study.evaluate(saved, dispatch=dispatch)
        if checking:
            need(canonical(report) == raw, "STUDY_MISMATCH")
        selected = check_choice(selection, report) if selection is not None else None
    if selection is not None:
        need(files.read(args.choice[0], 2048) == selection, "CHOICE_CHANGED")
    result = {"report_sha256": digest(report), "reference_record": report["record_sha256"] == REFERENCE,
              "totals": report["totals"], "choice": selected, "recorded_requests": report["recorded_requests"],
              "refund_attempts": 0}
    if receipt_only:
        return {**result, "status": "CHOICE_CHECKED"}
    contents = {"answers.json": canonical(saved), "index.html": page(report), "report.json": canonical(report)}
    need(all(len(v) <= LIMIT for v in contents.values()), "EXERCISE_SIZE")
    if not checking:
        need(canonical(record(pair)) == contents["answers.json"], "RECORD_CHANGED")
        target.mkdir()
        for name, data in contents.items():
            io.write_new(target / name, data)
    verify(target, contents)
    return {**result, "status": "PRACTICE_CHECKED" if checking else "PRACTICE_SAVED", "folder": str(target),
            "page": (target / "index.html").as_uri() + ("#en" if args.en else "")}


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)
    if result["status"] == "PRACTICE_CHECKED":
        say("逐题复算通过，页面和记录相符。", "Replayed every selection. The saved files match.")
    if "page" in result:
        print(result["page"])
        print(result["folder"])
    print("report_sha256", result["report_sha256"])
    totals = result["totals"]
    label = ("DeepSeek" if result["reference_record"] else ("Supplied answers" if en else "外部答卷"))
    n, k, possible = (totals[key]["matched"] for key in ("model", "keyword", "all"))
    say(f"可取原件 {possible} 题。{label} 取对 {n} 题，关键词规则取对 {k} 题。",
        f"{possible} questions had an original. {label} retrieved {n}, the keyword rule retrieved {k}.")
    if answer := result["choice"]:
        print(f'#{answer["number"]} · {answer["status"]} · {answer["choice_sha256"]}')
        say("已独立复算你的选择。", "Replayed your choice independently.")
        if answer["missing"]:
            say("仍缺原件，请交保管人核实。", "The original is still missing. Ask the custodian to check.")
        else:
            say("取到登记原件，仍不能据此重发。", "The original matched. This does not authorize a retry.")
    say("本次离线复核未调用模型。取对文件后仍须查业务结果。退出码 2。",
        "No live model call. Check the business outcome separately. Exit 2.")
