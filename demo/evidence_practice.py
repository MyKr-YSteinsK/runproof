"""Build or replay a portable, offline original-selection exercise."""
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger, review_refunds as io
from demo import citation_practice, claim_practice, reading_practice, prepare_openjiuwen as setup
from demo import refund_relay_files as files, refund_trial
from demo.offer_translations import by_note
from integrations.openjiuwen import refund_ledger as native
from integrations.openjiuwen.inquiry import offer_cases, offer_citation_replay, offer_policy, offer_replay
from integrations.openjiuwen.inquiry import offer_dispute, offer_review_replay, offer_study
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need, read_bytes

REFERENCE = "9de5e88ca5bb4e0d37044de446d3eb46672c4301934e573e1ac6f6f3ad160179"
MENU_REFERENCE = "d508d6983d1a7a8ce62ba4ed7bf2ebd0ba51f4470f6207bb769ecb4bdacb8323"
LEGACY_TEMPLATE = "8692e3bf2f421264fa0774cdb44bfbddb267169fe75ba1bb79818a368932c217"
LIMIT = 1 << 20
TEMPLATE = Path(__file__).with_name("evidence_choice.html")


def destination(path):
    setup.local(files.ROOT, ".local").mkdir(exist_ok=True)
    return files.destination(path or files.ROOT / ".local" / ("choices-" + uuid4().hex), [])


# A report and its download must always select the same reader, page and pinned reference.
PROTOCOLS = {
    "contrast": (offer_replay, claim_practice, "offer_contrast_choices.json", offer_replay.REFERENCE),
    "review": (offer_review_replay, reading_practice, "offer_review_choices.json", reading_practice.REFERENCE),
    "cite": (offer_citation_replay, citation_practice, "offer_citation_choices.json", citation_practice.REFERENCE),
}


def reference(contrast=False, review=False, cite=False):
    active = [key for key, enabled in (("contrast", contrast), ("review", review), ("cite", cite)) if enabled]
    need(len(active) <= 1, "UNKNOWN_PROTOCOL")
    return PROTOCOLS[active[0]][2:] if active else ("offer_choices.json", REFERENCE)


def record(pair, **options):
    name, expected = reference(**options)
    if pair is None:
        raw = read_bytes(Path(offer_cases.__file__).with_name(name), LIMIT)
    else:
        path, expected = pair
        raw = files.read(path, LIMIT)
    need(PIN.fullmatch(expected) and ledger.digest(raw) == expected, "WRONG_RECORD")
    return refund_trial.read_json(raw)


def menu_record(primary, folder):
    if folder is None:
        raw = read_bytes(Path(offer_cases.__file__).with_name("offer_menu_choices.json"), LIMIT)
    else:
        raw = files.read(folder / "menu-answers.json", LIMIT)
    need(digest(primary) == REFERENCE and ledger.digest(raw) == MENU_REFERENCE, "WRONG_RECORD")
    saved = refund_trial.read_json(raw)
    ids = {a["meter"]["response_id_sha256"] for a in primary["answers"]}
    need(all(a["meter"]["response_id_sha256"] not in ids for a in saved["answers"]), "DUPLICATE_RESPONSE")
    return saved


def page_data(report):
    fixed = "same_menu" in report
    data = {"report": report, "pin": digest(report), "targets": offer_policy.TARGETS, "names": offer_cases.NAMES,
            "reference": report["record_sha256"] == REFERENCE, "translations": by_note(same_menu=fixed)}
    if fixed:
        data["questions"] = [digest(case.payload()) for case in offer_cases.menu_cases()]
        data["longest"] = [offer_study.longest(row["notes"]) for row in report["rows"]]
        # Standalone teaching copies only. Never put these bytes in a prompt, reply or download.
        data["examples"] = {}
        for slot, raw in offer_study.ORIGINALS.items():
            match = report["receipts"][slot]["matched"]["items"][0]
            need(ledger.digest(raw) == match["sha256"], "ORIGINALS")
            data["examples"][slot] = raw.decode("utf-8")
    return canonical(data).decode().replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page(report):
    template = TEMPLATE.read_text(encoding="utf-8")
    need(template.count("@@DATA@@") == 1, "TEMPLATE")
    return template.replace("@@DATA@@", page_data(report)).encode("utf-8")


def received(folder, pin, progress):
    names = {path.name for path in folder.iterdir()}
    required = {"answers.json", "report.json", "index.html"}

    def require_files():
        if required - names:
            progress["missing_files"] = sorted(required - names)
            raise ValueError("MISSING_EXERCISE_FILES")

    if "report.json" not in names:
        require_files()
    raw = files.read(folder / "report.json", LIMIT)
    need(PIN.fullmatch(pin) and ledger.digest(raw) == pin, "WRONG_REPORT")
    expected = refund_trial.read_json(raw)
    if expected.get("schema") == "runproof-evidence-choice-study/v2":
        required.add("menu-answers.json")
    require_files()
    need(names == required, "EXERCISE_FILES")
    return raw, expected


def verify(folder, contents, *, legacy_report=None):
    need({p.name for p in files.directory(folder).iterdir()} == set(contents), "EXERCISE_FILES")
    for name, raw in contents.items():
        saved = files.read(folder / name, LIMIT)
        if saved != raw and name == "index.html" and legacy_report is not None:
            # Recompute every byte of the embedded data and pin all the surrounding v1 HTML/JS.
            cite = legacy_report.get("schema") == offer_citation_replay.SCHEMA
            render = citation_practice.page_data if cite else page_data
            template_pin = citation_practice.LEGACY_TEMPLATE if cite else LEGACY_TEMPLATE
            data = render(legacy_report).encode("utf-8")
            need(saved.count(data) == 1 and ledger.digest(saved.replace(data, b"@@DATA@@")) == template_pin,
                 "EXERCISE_CHANGED")
        else:
            need(saved == raw, "EXERCISE_CHANGED")


def check_choice(raw, report):
    item = refund_trial.read_json(raw)
    for engine, display, *_ in PROTOCOLS.values():
        if report["schema"] == engine.SCHEMA:
            check = display.check if engine is offer_citation_replay else engine.check
            return {**check(item, report), "choice_sha256": ledger.digest(raw)}
    fixed = item.get("schema") == "runproof-evidence-menu-receipt/v1"
    extra = ("question_sha256",) if fixed else ()
    fields(item, "schema", "report_sha256", "number", "position", "replaced", "status", *extra)
    need(item["report_sha256"] == digest(report), "OTHER_EXERCISE")
    if fixed:
        need("same_menu" in report, "OTHER_EXERCISE")
    else:
        need(item["schema"] == "runproof-evidence-choice-receipt/v1", "OTHER_EXERCISE")
    number, position = item["number"], item["position"]
    deck = offer_cases.menu_cases() if fixed else offer_cases.cases()
    need(type(number) is int and 1 <= number <= len(deck)
         and type(position) is int and 0 <= position <= 3 and type(item["replaced"]) is bool, "CHOICE")
    case = deck[number - 1]
    if fixed:
        need(item["question_sha256"] == digest(case.payload()), "OTHER_QUESTION")
    need(not item["replaced"] or (case.available() if fixed else case.variant == 0), "NOT_A_CONTROL")
    context, before = offer_study.start(case.slot, offer_study.ORIGINALS[case.slot])
    result = offer_study.one(case, context, before, position, replaced=item["replaced"])
    need(item["status"] == result["status"], "FALSE_MATCH")
    return {**result, "number": number, "replaced": item["replaced"], "choice_sha256": ledger.digest(raw),
            "same_menu": fixed, "slot": case.slot}


@contextmanager
def worker(sdk, target, progress):
    if sdk is None:
        yield None, None
        return
    need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    folder = destination(target.with_name(target.name + "-sdk"))
    progress["audit"] = str(folder)
    with native.session(sdk, folder) as bridge:
        def dispatch(case):
            result = native.run_registered(bridge, case, "evidence_review")
            progress["sdk_calls"] += len(result)
            return result
        yield dispatch, bridge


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
        raw, expected = received(target, args.pin, progress)
        pair = target / "answers.json", expected["record_sha256"]
        options = {k: expected["schema"] == engine.SCHEMA for k, (engine, *_) in PROTOCOLS.items()}
    elif receipt_only:
        pair, target = None, None
        schema = refund_trial.read_json(selection)["schema"]
        options = {k: schema == engine.RECEIPT for k, (engine, *_) in PROTOCOLS.items()}
        if schema == offer_dispute.RECEIPT:
            options["cite"] = True
    else:
        pair, target = args.record, destination(args.out)
        options = {k: getattr(args, k) for k in PROTOCOLS}
    saved = record(pair, **options)
    mode = next((k for k in PROTOCOLS if options[k]), None)
    menu = facts = None
    with ledger.verified_batch(fresh=args.fresh_tools):
        sdk = args.sdk_python if args.command == "practice" else None
        with worker(sdk, target, progress) as (dispatch, bridge):
            if mode:
                engine, display, _, _ = PROTOCOLS[mode]
                report = engine.evaluate(saved, dispatch=dispatch)
                if mode == "cite" and not receipt_only:
                    facts, calls = offer_dispute.table(report, channel=bridge, dispatch=dispatch)
                    progress["sdk_calls"] += len(calls)
                    progress["dispute_tools"] = calls
                    progress["dispute_totals"] = facts["totals"]
            else:
                report = offer_study.evaluate(saved, dispatch=dispatch)
                if checking:
                    fixed = expected["schema"] == "runproof-evidence-choice-study/v2"
                elif receipt_only:
                    fixed = refund_trial.read_json(selection)["report_sha256"] != digest(report)
                else:
                    fixed = pair is None
                if fixed:
                    menu = menu_record(saved, target if checking else None)
                    report = offer_study.extend(report, menu, dispatch=dispatch)
        if checking:
            need(canonical(report) == raw, "STUDY_MISMATCH")
        selected = check_choice(selection, report) if selection is not None else None
    if selection is not None:
        need(files.read(args.choice[0], 2048) == selection, "CHOICE_CHANGED")
    _, reference_pin = reference(**options)
    result = {"report_sha256": digest(report), "reference_record": report["record_sha256"] == reference_pin,
              "totals": report["totals"], "choice": selected, "recorded_requests": report["recorded_requests"],
              "refund_attempts": 0}
    if mode:
        result[mode] = True
        result["protocol_sha256"] = report["protocol_sha256"]
        if "grounding" in report:
            result["grounding"] = report["grounding"]
    if menu is not None:
        control = report["same_menu"]
        result["same_menu"] = {k: control[k] for k in ("recorded_requests", "record_sha256", "protocol_sha256",
                                                        "totals", "old_longest")}
    if receipt_only:
        return {**result, "status": "CHOICE_CHECKED"}
    render = display.page if mode else page
    html = render(report, facts) if facts is not None else render(report)
    contents = {"answers.json": canonical(saved), "index.html": html, "report.json": canonical(report)}
    if menu is not None:
        contents["menu-answers.json"] = canonical(menu)
    need(all(len(v) <= LIMIT for v in contents.values()), "EXERCISE_SIZE")
    if not checking:
        need(canonical(record(pair, **options)) == contents["answers.json"], "RECORD_CHANGED")
        if menu is not None:
            need(canonical(menu_record(saved, None)) == contents["menu-answers.json"], "RECORD_CHANGED")
        target.mkdir()
        for name, data in contents.items():
            io.write_new(target / name, data)
    legacy = checking and menu is None and (not mode or mode == "cite")
    if selected and selected.get("method") == "fact":
        legacy = False
    verify(target, contents, legacy_report=report if legacy else None)
    return {**result, "status": "PRACTICE_CHECKED" if checking else "PRACTICE_SAVED", "folder": str(target),
            "page": (target / "index.html").as_uri() + ("#en" if args.en else "")}


def describe_choice(answer, en):
    zh, english = offer_policy.TARGETS[answer["slot"]]
    pos, n = answer["position"], answer["number"]
    picked = "ABC"[pos - 1] if pos else None
    if en:
        group = "Change request" if answer["same_menu"] else "Change order"
        print(f"{group} · #{n} · {english}")
        print(("Picked " + picked if pos else "Passed") + " · " +
              ("Original substituted" if answer["replaced"] else "Original setup"))
        print(f"{answer['status']} · Reads {answer['reads']}/1 · Missing {answer['missing']}")
        print("The original is still missing. Ask the custodian to check." if answer["missing"] else
              "The original matched. Check the business outcome separately. Do not retry.")
        print("Offline replay agrees with this choice. No live model call. Exit 2.")
    else:
        group = "换请求" if answer["same_menu"] else "换顺序"
        print(f"{group} · 第 {n} 题 · {zh}")
        print(("选择 " + picked if pos else "先不取") + " · " +
              ("原件已调换" if answer["replaced"] else "原始题目"))
        print(f"{answer['status']} · 读取 {answer['reads']}/1 · 缺件 {answer['missing']}")
        print("仍缺原件，请交保管人核实。" if answer["missing"] else "取到登记原件。还须另查业务结果，不能据此重试。")
        print("这张记录与离线复算一致。未调用模型。退出码 2。")
    print("choice_sha256", answer["choice_sha256"])


def describe(result, en):
    def say(zh, english):
        print(english if en else zh)
    if result["status"] == "PRACTICE_CHECKED":
        say("逐题复算通过，页面和记录相符。", "Replayed every selection. The saved files match.")
    if "page" in result:
        print(result["page"])
        print(result["folder"])
    for mode, (_, display, *_) in PROTOCOLS.items():
        if result.get(mode):
            display.describe(result, en)
            return
    if answer := result["choice"]:
        describe_choice(answer, en)
        print("report_sha256", result["report_sha256"])
        return
    print("report_sha256", result["report_sha256"])
    totals = result["totals"]
    label = ("DeepSeek" if result["reference_record"] else ("Supplied answers" if en else "外部答卷"))
    n, k, possible = (totals[key]["matched"] for key in ("model", "keyword", "all"))
    say(f"可取原件 {possible} 题。{label} 取对 {n} 题，关键词规则取对 {k} 题。",
        f"{possible} questions had an original. {label} retrieved {n}, the keyword rule retrieved {k}.")
    if control := result.get("same_menu"):
        old = control["old_longest"]
        fixed = control["totals"]
        m, k = fixed["model"], fixed["keyword"]
        say(f"原题取唯一最长说明也能取对 {old['matched']} 份，另取错 {old['wrong']} 份。",
            f"Taking the longest description retrieved {old['matched']} originals and {old['wrong']} wrong files.")
        say(f"固定文件换请求。模型取对 {m['matched']} 份、取错 {m['wrong']} 份，关键词取对 {k['matched']} 份、"
            f"取错 {k['wrong']} 份。错件都被拦下。",
            f"Same files, different requests. Model matched {m['matched']}, fetched {m['wrong']} wrong. "
            f"Keywords matched {k['matched']}, fetched {k['wrong']} wrong. All wrong files were rejected.")
    say("本次离线复核未调用模型。取对文件后仍须查业务结果。退出码 2。",
        "No live model call. Check the business outcome separately. Exit 2.")
