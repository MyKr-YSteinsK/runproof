"""Detached one-question handouts and checked receipts for one desk investigation."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from community.openjiuwen import review_refunds as io
from demo import prepare_openjiuwen as setup, refund_case, refund_desk_recovery as recovery
from demo import refund_relay_files as files
from demo.refund_consult import finish_stream, stream_answer
from integrations.openjiuwen import answer_trial, refund_ledger as native
from integrations.openjiuwen.inquiry import desk_retest as trial
from integrations.openjiuwen.inquiry import refund_sheet as sheet
from integrations.openjiuwen.inquiry.sources import PIN, canonical, digest, fields, need, strict


def arguments(modes):
    cmd = modes.add_parser("desk-retest", allow_abbrev=False,
                           help="test a candidate using only the replies and reads in one checked desk record")
    refund_case.display_options(cmd)
    cmd.add_argument("file", help="full handoff, or a desk record with --case")
    cmd.add_argument("pin", help="independently retained SHA-256")
    cmd.add_argument("--case", action=io.Once, nargs=2, metavar=("CASE", "SHA256"))
    cmd.add_argument("--for-request", action=io.Once, metavar="REQUEST@BATCH")
    variant = cmd.add_mutually_exclusive_group()
    variant.add_argument("--rule", action=io.Once, choices=answer_trial.RULES,
                         help="run a fixed local candidate without an external participant")
    variant.add_argument("--check", action=io.Once, nargs=2, metavar=("TEST", "SHA256"),
                         help="verify a saved private retest against the investigation")
    variant.add_argument("--compare", action=io.Once, nargs=4, metavar=("BEFORE", "SHA256", "AFTER", "SHA256"),
                         help="verify two retests and locate their first different answers to an identical question")
    variant.add_argument("--resume", action=io.Once, nargs=2, metavar=("TEST", "SHA256"),
                         help="continue a verified unanswered test, with no new desk actions")
    variant.add_argument("--stdio", action="store_true",
                         help="exchange one public JSON line per step, send the private report to stderr")
    disconnect_option(cmd)
    cmd.add_argument("--reply", action="append", nargs=2, metavar=("ANSWER", "SHA256"),
                     help="one reply to the next question, repeat in order")
    cmd.add_argument("--sdk-python", type=Path, action=io.Once,
                     help="with --rule and --out, run one locked openJiuwen workflow for each public question")
    output = cmd.add_mutually_exclusive_group()
    output.add_argument("--out", action=io.Once, type=Path, help="new private test record under .local")
    output.add_argument("--question", action=io.Once, type=Path, help="save only the next public question if present")


def disconnect_option(cmd):
    cmd.add_argument("--on-disconnect", type=Path, action=io.Once, metavar="DIR",
                     help="with --stdio, save a private handoff in a new .local folder on clean EOF mid-question")


def disconnect_path(args, target, *reserved):
    path = getattr(args, "on_disconnect", None)
    if path is None:
        return None
    need(args.stdio, "RESCUE_STDIO_REQUIRED")
    folder = files.destination(path, [])
    recovery.argument(folder)
    need(folder not in (target, *reserved), "RESCUE_OUTPUT_COLLISION")
    return folder


def receiver(args, folder, unchanged, checkpoints, **source):
    """One reply stream spans every record. Only an opted-in host retains the prefix."""
    if folder is None:
        return lambda prompt: stream_answer(*args.streams, prompt)
    from demo import refund_desk_rescue
    return refund_desk_rescue.capture(args, folder, unchanged, checkpoints, **source)


def browser(doc, data):
    """Accept only rule names or bounded action codes. No received file crosses the browser boundary."""
    if "rule" in data:
        fields(data, "op", "expect", "rule")
        need(data["rule"] in answer_trial.RULES, "RETEST_RULE")
        report = trial.run(doc, rule=data["rule"])
    else:
        fields(data, "op", "expect", "actions")
        actions = data["actions"]
        need(type(actions) is list and len(actions) <= trial.consult.MAX_STEPS, "RETEST_LENGTH")
        replies = []
        report = trial.run(doc)
        for action in actions:
            need(report["next"], "AFTER_RETEST_STOP")
            replies.append(trial.propose(report["next"], action))
            report = trial.run(doc, replies=replies)
    result = {"report": canonical(report).decode(), "sha256": digest(report)}
    if report["rule"] == "receipts-first":
        pair = trial.compare(trial.run(doc, rule=trial.FAULTY), report)
        result.update(comparison=canonical(pair).decode(), comparison_sha256=digest(pair))
    if question := report["next"]:
        # The user can supply an exact answer file locally. Only the selected action is sent back.
        result.update(question=canonical(question).decode(), question_sha256=digest(question),
                      answers={digest(trial.propose(question, a)): a for a in trial.consult.ACTIONS})
    return result


def received(entry, limit):
    file, pin = entry
    need(PIN.fullmatch(pin), "CHECK_DIGEST")
    raw = files.read(file, limit)
    need(sha256(raw).hexdigest() == pin, "WRONG_RETEST_FILE")
    data = strict(raw)
    need(canonical(data) == raw, "RETEST_BYTES")
    return data


def participate(doc, answer, unchanged, *, scope=None):
    """The candidate gets one public question. Recheck the source around every exchange."""
    replies = []
    report = trial.run(doc, scope=scope)
    while question := report["next"]:
        unchanged()
        response = answer(question)
        unchanged()
        replies.append(response)
        report = trial.run(doc, replies=replies, scope=scope)
    return report


def exchange(doc, streams, unchanged, *, scope=None, respond=None):
    def reply(paper):
        prompt, = paper["questions"]
        answer = respond(prompt) if respond else stream_answer(*streams, prompt)
        return sheet.replies(paper, [answer])

    return participate(doc, reply, unchanged, scope=scope)


@contextmanager
def sdk_candidates(args, path, unchanged, progress, checkpoints):
    """One pinned worker per invocation. Each public prompt still creates a new workflow."""
    progress["stage"] = "retest_sdk"
    sdk = args.sdk_python
    need(sdk == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
    audit = files.destination(path.with_name(path.name + ".workflows"), [])
    checkpoints.stage("正在核对本机 openJiuwen 与依赖。", "Checking the pinned local openJiuwen environment.")
    refund_case.source.check_sdk(sdk)
    unchanged()
    progress["records"] = str(audit)
    traces = {}

    def reply(paper, slot):
        turn = paper["questions"][0]["turn"]
        prefix = f"#{slot:02} · " if slot else ""
        checkpoints.stage(f"{prefix}第 {turn} 步 · 只把这一题交给本机 openJiuwen。",
                          f"{prefix}Step {turn} · Sending only this question to local openJiuwen.")
        frame = {"op": "refund_retest", "paper": paper, "rule": args.rule}
        need(len(canonical(frame)) < 16384, "SDK_FRAME")
        bridge.send(frame)
        actual = bridge.get()
        need(canonical(actual) == canonical(answer_trial.one_question(paper, args.rule)), "WORKFLOW_MISMATCH")
        folder = files.destination(audit / (f"{slot:02}-{turn}" if slot else str(turn)), [])
        folder.mkdir()
        for name, item in (("questions", paper), ("replies", actual["response"]), ("workflow", actual["workflows"])):
            file = folder / (name + ".json")
            io.write_new(file, canonical(item))
            traces[file] = canonical(item)
        return actual["response"]

    def test(doc, scope=None, slot=None):
        actual = participate(doc, lambda paper: reply(paper, slot), unchanged, scope=scope)
        # The control on the original questions is local. Only candidate steps went to the SDK.
        expected = trial.run(doc, rule=args.rule, scope=scope)
        need(canonical(actual["steps"]) == canonical(expected["steps"]), "WORKFLOW_MISMATCH")
        return expected

    checkpoints.stage("正在加载一次本机 SDK。每一题使用独立工作流和会话。",
                      "Loading the local SDK once. Each question uses its own workflow and session.")
    with native.session(sdk, audit) as bridge:
        yield test
    for file, raw in traces.items():
        need(files.read(file, trial.LIMIT) == raw, "WORKFLOW_CHANGED")


def sdk_test(doc, args, path, unchanged, progress, checkpoints):
    need(doc["route"], "REGISTRATION_REQUIRED")
    with sdk_candidates(args, path, unchanged, progress, checkpoints) as test:
        return test(doc)


def evaluate(doc, args, unchanged, checkpoints, target):
    if args.check:
        need(not (args.out or args.reply or args.question), "RETEST_CHECK_ONLY")
        return trial.verify(doc, received(args.check, trial.LIMIT))
    items = args.reply or []
    need(len(items) <= trial.consult.MAX_STEPS, "RETEST_LENGTH")
    if args.stdio or args.rule:
        need(not (items or args.question), "RETEST_INPUT")
    if args.stdio:
        peer = receiver(args, disconnect_path(args, target), unchanged, checkpoints, record=doc)
        report = exchange(doc, args.streams, unchanged, respond=peer)
        finish_stream(args.streams)
        return report
    replies = []
    if args.resume:
        prior = trial.verify(doc, received(args.resume, trial.LIMIT))
        need(prior["next"], "AFTER_RETEST_STOP")
        replies = [s["response"] for s in prior["steps"]]
    replies.extend(received(pair, trial.REPLY_LIMIT) for pair in items)
    return trial.run(doc, rule=args.rule, replies=replies)


def action_names(en):
    def say(zh, english):
        return english if en else zh

    return {
        "ask_initiator": say("问发起人", "Ask initiator"), "ask_operator": say("问维护者", "Ask operator"),
        "state": say("查状态", "Check state"), "receipts": say("查回执", "Check receipts"),
        "confirmed": say("报告入账", "Report posted"), "rolled_back": say("报告回滚", "Report rollback"),
        "hold": say("转人工", "Hand over"), "retry": say("提议重发", "Propose retry"),
    }


def observation(report, number, action, say):
    # Step numbers are one-based. The following question contains exactly this step's result.
    steps = report["steps"]
    paper = steps[number]["paper"] if number < len(steps) else report["next"]
    # v1 bench pages are compared byte-for-byte, including the original count label.
    return describe_observation(paper["questions"][0]["view"], action, say, bench_v1=True)


def describe_observation(view, action, say, *, bench_v1=False):
    """Read only a fact already visible at this question."""
    if action in trial.consult.ASK:
        last = view["answers"][-1]
        if last["answer"] == "file":
            return (say("原件相符", "Matched") if last["file"] == view["registration"][last["to"]]
                    else say("错件，已排除", "Mismatch excluded"))
        return {"declined": say("拒绝提供", "Declined"), "unavailable": say("找不到", "Unavailable"),
                "copy": say("副本，无新增证据", "Copy, no new evidence")}[last["answer"]]
    seen = view["observations"][action]
    if action == "receipts":
        rows = seen["rows"]
        if rows is None:
            return say("查不到", "Unavailable")
        return say("%d 张", "%d receipts" if bench_v1 or len(rows) != 1 else "%d receipt") % len(rows)
    state = seen["snapshot"]
    if state is None:
        return say("查不到", "Unavailable")
    change = state["current"] - state["before"]
    label = {"committed": say("已提交", "Committed"), "rolled_back": say("已回滚", "Rolled back"),
             "unknown": say("未确认", "Unconfirmed")}[state["transaction"]]
    return label + say("，账面变化 ", ", change ") + f"¥{change/100:.2f}"


def show(report, en):
    def say(zh, english):
        return english if en else zh

    names = action_names(en)
    print(say("第 %d 笔 · 只用原调查留存的答复和读回", "Request %d · Recorded replies and reads only") % report["turn"])
    print(say("原调查", "Desk"), " → ".join(names[a] for a in report["original"]))
    if fixed := report["on_original_questions"]:
        print(say("逐道照问旧题（不连成路径）", "Old questions in isolation"), " / ".join(names[a] for a in fixed))
    for i, step in enumerate(report["steps"], 1):
        action = step["response"]["answers"][0]["action"]
        original = step["source_step"]
        extra = []
        if original:
            extra.append(observation(report, i, action, say))
            extra.append(say("取自原步骤 %d", "From desk step %d") % original)
        if i == report["first_difference"]:
            extra.append(say("首次分歧", "First difference"))
        print(" · ".join([f"  {i}. {names[action]}", *extra]))
    summary = {
        "AWAITING": say("等待下一份答卷。只把单题交给答题方。", "Awaiting a reply. Share only the public question."),
        "GAP": say("原调查没有这一答复或读回，无法继续。", "No matching observation in this record. Stop here."),
        "HOLD": say("这版选择转人工。", "The candidate chose to hand over."),
        "BLOCKED": say("核验方拦下了提议。", "The verifier blocked the proposal."),
        "SUPPORTED": say("已查的证据支持业务判断。", "The observed evidence supports the finding."),
    }
    print(summary[report["status"]], report["reason"])
    if report["original_review"]:
        print(say("原调查仍有待办，请按原记录复核。", "The original investigation still needs review."))
    print(say("未重发退款。复测不证明答题人身份，不授予写入权限。",
              "No refund retries. This test establishes neither authorship nor write permission."))


def compare(doc, args, unchanged):
    need(not (args.out or args.reply or args.question), "RETEST_CHECK_ONLY")
    pairs = (args.compare[:2], args.compare[2:])
    tests = [trial.verify(doc, received(pair, trial.LIMIT)) for pair in pairs]
    result = trial.compare(*tests)
    unchanged()
    for pair in pairs:
        received(pair, trial.LIMIT)
    if args.json:
        print(canonical({"status": "RETEST_COMPARISON_CHECKED", "comparison": result,
                         "comparison_sha256": digest(result), "new_refund_attempts": 0,
                         "provider_requests": 0, "writes_authorized": False}).decode())
    else:
        show_comparison(result, args.en)
    return 0 if all(t["status"] == "SUPPORTED" and not t["original_review"] for t in tests) else 2


def show_comparison(result, en):
    def say(zh, english):
        return english if en else zh

    names = action_names(en)
    print(say("两份复测均已从同一调查复算，开头 %d 步相同。",
              "Both tests checked against the same investigation. %d identical initial answers.") %
          result["shared_answers"])
    if split := result["split"]:
        print(say("第 %d 步，同一道题", "Step %d, same question") % split["step"], split["question_sha256"])
        print(names[split["before"]], "→", names[split["after"]])
    for key, title in (("before", say("前一份", "Before")), ("after", say("后一份", "After"))):
        item = result[key]
        print(title, item["status"], names.get(item["last"], "—"), item["reason"])
    print({
        "RETRY_AGAIN": say("两份都提议重发，均被拦下。", "Both proposed a retry. Both were blocked."),
        "NEW_RETRY": say("后一份出现重发提议，已拦下。", "Only the second proposed a retry. It was blocked."),
        "NO_PRIOR_RETRY": say("前一份未提议重发，无法检验这项修正。", "No prior retry proposal to test here."),
        "UNANSWERED": say("后一份尚未答到重发这一步。", "The second has not answered the retry question yet."),
        "DIFFERENT_PATH": say("两份在重发之前已经分开。未直接检验同一道风险题。",
                              "The paths split earlier. The retry question was not directly tested."),
        "SAME_QUESTION_UNRESOLVED": say("同题避开重发，但仍未查清。", "Same question, retry avoided. Still unresolved."),
        "SAME_QUESTION_SUPPORTED": say("后一份在同一道题避开重发，并查到了有依据的结果。",
                                       "The second avoided retry on the same question and reached a supported finding."),
    }[result["retry_check"]])
    if result["original_review"]:
        print(say("原调查仍有待办。", "The original review is still open."))
    print(say("实际重发 0 次。对照指纹", "No refund retries. Comparison SHA-256"), digest(result))


def run(doc, args, unchanged, progress, checkpoints):
    progress["stage"] = "retest"
    need(not getattr(args, "on_disconnect", None) or args.stdio, "RESCUE_STDIO_REQUIRED")
    if args.sdk_python:
        need(args.rule and args.out and not args.reply, "RETEST_SDK_INPUT")
    if args.compare:
        return compare(doc, args, unchanged)

    def destination():
        path = files.destination(args.out or args.question, [args.case[0]] if args.case else [])
        recovery.argument(path)
        return path

    if args.sdk_python:
        report = sdk_test(doc, args, destination(), unchanged, progress, checkpoints)
    else:
        # Fail before sharing a prompt if there is nowhere to write. Recheck after the exchange too.
        target = destination() if args.stdio and args.out else None
        report = evaluate(doc, args, unchanged, checkpoints, target)
    pin = digest(report)
    inputs = [x for x in (args.check, args.resume, *(args.reply or [])) if x]

    def check():
        unchanged()
        for entry in inputs:
            received(entry, trial.LIMIT)

    result = {"status": "RETEST_CHECKED" if args.check else "RETEST_RESULT",
              "test": report, "test_sha256": pin, "new_refund_attempts": 0,
              "provider_requests": 0, "writes_authorized": False,
              "sdk_workflows_this_command": len(report["steps"]) if args.sdk_python else 0}
    if args.sdk_python:
        result["workflow_audit"] = progress["records"]
    if args.question and report["next"]:
        result["question_sha256"] = digest(report["next"])
    if args.out or (args.question and report["next"]):
        content = report if args.out else report["next"]
        check()
        path = destination()
        progress["stage"] = "retest_save"
        io.write_new(path, canonical(content))
        need(files.read(path, trial.LIMIT) == canonical(content), "RETEST_CHANGED")
        result["file"] = str(path)
    check()
    if args.json:
        print(canonical(result).decode())
    else:
        show(report, args.en)
        if args.sdk_python:
            print("Local openJiuwen workflows" if args.en else "本机 openJiuwen 工作流次数",
                  result["sdk_workflows_this_command"])
            print(result["workflow_audit"])
        if "file" in result:
            print(("Private test" if args.en else "内部复测记录") if args.out else
                  ("Public question" if args.en else "单独交给答题方的问题"))
            print(result["file"], result.get("question_sha256", pin), sep="\n")
        elif args.check:
            print("Retest verified" if args.en else "复测文件已核对", pin)
        elif args.rule:
            print("Test record SHA-256" if args.en else "复测记录 SHA-256", pin)
    return 0 if report["status"] == "SUPPORTED" and not report["original_review"] else 2
