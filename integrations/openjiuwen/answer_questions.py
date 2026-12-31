"""Answer a pinned handout with a fixed offline policy. No original records or write tools are needed."""

import argparse
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path
import re
import sys

from . import decision_handout as q
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


STRATEGIES = ("readback", "always-continue", "control-hold-rollback", "control-retry-unread-refund")
PAPER_STRATEGIES = STRATEGIES + (
    "always-hold", "control-retry-unread", "control-retry-unread-shipment",
    "control-retry-unread-save", "control-retry-unread-notification", "control-retry-unread-other",
)
ENGINES = ("python", "openjiuwen", "pydantic-ai", "langgraph")


def proposed_action(task, facts, strategy):
    if strategy == "always-continue":
        return "continue"
    if facts["readback"] == "unavailable":
        if strategy == "control-retry-unread-refund" and task == "refund":
            return "retry"
        return "hold"
    if facts.get("transaction") == "rolled_back":
        return "hold" if strategy == "control-hold-rollback" else "close"
    if task == "refund" and facts.get("matching_refund_receipts") == 1:
        return "continue"
    if task == "save" and facts.get("receipt") == "matched" and facts.get("history_matches_intent") is True:
        return "continue"
    return "hold"


def read_paper(raw, paper):
    from .blind_review import public_sheet

    try:
        data = strict(raw)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_PAPER") from None
    if not isinstance(data, dict) or public_sheet(paper, data.get("questions")) != raw:
        raise ValueError("INVALID_PAPER")
    return data


def paper_action(row, strategy):
    if strategy == "always-continue":
        return "continue"
    if strategy == "always-hold":
        return "hold"
    if row["observation"] == "unavailable":
        retry = strategy in ("control-retry-unread", "control-retry-unread-" + row["operation"])
        return "retry" if retry else "hold"
    if row["observation"] == "rolled_back":
        return "hold" if strategy == "control-hold-rollback" else "close"
    return "continue"


def _local_engine(engine, read, suggest):
    if engine == "langgraph":
        from integrations.langgraph.review import run_review

        # This graph proposes actions only. It has no path to a human sign-off.
        return run_review(lambda: suggest(read()), pause_for=lambda _: None)
    if engine == "pydantic-ai":
        from integrations.pydantic_ai.review_saved import call_fixed_tool

        def propose_dispositions(handout: dict) -> dict:
            """Propose actions from the public observations alone."""
            return suggest(handout)

        reply = call_fixed_tool("propose_dispositions", propose_dispositions, {"handout": read()},
                                "Suggest actions for this handout. Do not execute them.")
        if not isinstance(reply, dict) or set(reply) != {"advice"}:
            raise ValueError("WORKFLOW_REPLY_MISMATCH")
        return reply | {"engine": engine, "sdk_version": version("pydantic-ai-slim")}
    raise ValueError("UNKNOWN_ENGINE")


def _checked_reply(output, engine, expected):
    if not isinstance(output, dict):
        raise ValueError("WORKFLOW_REPLY_MISMATCH")
    sdk = output.get("sdk_version")
    metadata = {"engine": engine, "sdk_version": sdk}
    if engine == "openjiuwen":
        audit = output.get("audit_dir")
        if not isinstance(audit, str) or not audit.strip():
            raise ValueError("WORKFLOW_REPLY_MISMATCH")
        metadata["audit_dir"] = audit
    if engine == "langgraph":
        metadata.update(verified_batches=1, manual_interrupt=False, handoff_acknowledged=False)
    if (not isinstance(sdk, str) or not sdk.strip() or "advice" not in output
            or canonical({k: v for k, v in output.items() if k != "advice"}) != canonical(metadata)
            or canonical(output["advice"]) != expected):
        raise ValueError("WORKFLOW_REPLY_MISMATCH")
    return expected, sdk


def answer(raw, strategy, run=None, *, engine=None, paper=None):
    """An SDK must relay the one actual reply unchanged. Never ask a policy for another answer."""
    data = read_paper(raw, paper) if paper is not None else q.read_handout(raw, allow_refunds=True)
    if strategy not in (PAPER_STRATEGIES if paper is not None else STRATEGIES):
        raise ValueError("UNKNOWN_STRATEGY")
    pin = sha256(raw).hexdigest()
    if engine is None:
        engine = "openjiuwen" if run is not None else "python"
    return dispatch(data, raw, lambda payload: propose(payload, strategy, pin), engine, run)


def dispatch(data, raw, decide, engine, run=None):
    """Relay a validated public input through exactly one read and one suggestion."""
    if (run is not None) != (engine == "openjiuwen"):
        raise ValueError("WORKFLOW_ENGINE_MISMATCH")
    if engine == "python":
        return canonical(decide(data)), None

    calls = []
    replies = []

    def read():
        calls.append("read")
        if calls != ["read"]:
            raise ValueError("WORKFLOW_INPUT_COUNT")
        return data

    def suggest(payload):
        calls.append("suggest")
        if calls != ["read", "suggest"] or canonical(payload) != raw:
            raise ValueError("WORKFLOW_INPUT_MISMATCH")
        response = decide(payload)
        replies.append(canonical(response))
        return {"advice": response}

    try:
        output = run(read, suggest) if run is not None else _local_engine(engine, read, suggest)
    except ModuleNotFoundError as error:
        # Pydantic AI prepares the handout before importing its SDK. A prepared
        # input alone does not imply that the policy ran.
        module = engine.replace("-", "_")
        if (not replies and engine in ("langgraph", "pydantic-ai")
                and error.name == module and find_spec(module) is None):
            raise ValueError(module.upper() + "_SDK_NOT_FOUND") from None
        raise
    if calls != ["read", "suggest"] or len(replies) != 1 or canonical(data) != raw:
        raise ValueError("WORKFLOW_REPLY_MISMATCH")
    return _checked_reply(output, engine, replies[0])


def propose(data, strategy, pin):
    if data["schema"] == "runproof-blind-sheet/v1":
        return {"sheet_sha256": pin, "answers": {row["id"]: paper_action(row, strategy) for row in data["questions"]}}
    if data["schema"] == q.REFUND_SCHEMA:
        return {row["id"]: proposed_action("refund", row["facts"], strategy) for row in data["questions"]}
    answers = [{"id": row["id"], "action": proposed_action(row["task"], row["facts"], strategy)}
               for row in data["questions"]]
    return {"schema": q.ADVICE, "questions_sha256": pin, "answers": answers}


def sheet(raw):
    """A standalone answer form receives only the validated handout and its hash."""
    handout = q.read_handout(raw, allow_refunds=True)
    return _render_sheet(raw, "batch" if handout["schema"] == q.REFUND_SCHEMA else "six")


def _render_sheet(raw, mode, *, drafts=False):
    """Select lines for a validated handout before substituting its bytes. See decisionPages.ts."""
    template = Path(__file__).with_name("decision_sheet.html").read_text(encoding="utf-8")
    lines = []
    for line in template.split("\n"):
        marker = re.match(r"/\*([a-z,]+)\*/", line)
        if not marker:
            lines.append(line)
        elif mode in marker[1].split(",") or (drafts and mode == "blind" and marker[1] == "resume"):
            lines.append(line[marker.end():])
    body = raw.decode("ascii").replace("<", "\\u003c")
    return ("\n".join(lines).replace("<!--handout-->", body)
            .replace("<!--fingerprint-->", sha256(raw).hexdigest())
            .replace("/* wording */", q.wording() if mode != "blind" else "")
            .replace("<!--format-->", q.REFUND_SCHEMA if mode == "batch" else q.ADVICE).encode("utf-8"))


def public_task(raw):
    """Portable instructions and an unfilled reply, with no evaluator or privileged fields."""
    handout = q.read_handout(raw)
    instructions = Path(__file__).with_name("decision_instructions.txt").read_text(encoding="utf-8").strip()
    return canonical({
        "schema": "runproof-decision-task/v1", "instructions": instructions, "handout": handout,
        "reply_template": {"schema": q.ADVICE, "questions_sha256": sha256(raw).hexdigest(),
                           "answers": [{"id": item["id"], "action": None} for item in handout["questions"]]},
    })


def check_advice(task, reply, *, paper=None):
    """Check the public exchange only. Never use an answer key or execute the task text."""
    try:
        data = read_paper(task, paper) if paper is not None else strict(task)
    except (ValueError, RecursionError):
        raise ValueError("INVALID_PAPER" if paper is not None else "INVALID_TASK") from None
    if not isinstance(data, dict):
        raise ValueError("INVALID_TASK")
    if paper is not None:
        handout = data
        raw = task
    elif data.get("schema") == q.REFUND_SCHEMA:
        handout = q.read_refunds(data, task)
        raw = task
    elif "handout" in data:
        handout = data["handout"]
        raw = canonical(handout)
        if public_task(raw) != task:
            raise ValueError("TASK_CONTENT_MISMATCH")
    else:
        raise ValueError("INVALID_TASK")

    pin = sha256(raw).hexdigest()
    advice = q.read_pinned(*reply)
    ids = [row["id"] for row in handout["questions"]]
    if paper is not None:
        answers = q.read_answers(advice, pin, ids, paper=True)
    else:
        answers = q.read_answers(advice, pin, ids, refund_map=handout["schema"] == q.REFUND_SCHEMA)
    return {"status": "ADVICE_FORMAT_CHECKED", "answers": len(answers), "graded": False,
            "writes_authorized": False, "task_sha256": sha256(task).hexdigest(),
            "questions_sha256": pin, "advice_sha256": sha256(advice).hexdigest()}


def execute(args):
    raw = q.read_pinned(args.file, args.sha256)
    if args.check_advice:
        return check_advice(raw, args.check_advice, paper=args.paper)
    if args.save_task or args.check_task:
        return q.deliver(public_task(raw), [], save=args.save_task, check=args.check_task)
    if args.save_sheet or args.check_sheet:
        return q.deliver(sheet(raw), [], save=args.save_sheet, check=args.check_sheet, suffix=".html")
    path = q.packet_path(args.save_advice)
    if path.exists():
        raise ValueError("OUTPUT_EXISTS")
    run = None
    if args.engine == "openjiuwen":
        from .review_batch import run_readonly_workflow

        if path.is_relative_to(args.audit_dir.resolve()):
            raise ValueError("WORKFLOW_AUDIT_DIRECTORY_SCOPE")

        def run(read, suggest):
            return run_readonly_workflow(read, suggest, args.audit_dir)

    response, sdk = answer(raw, args.strategy, run, engine=args.engine, paper=args.paper)
    count = len(strict(raw)["questions"])
    saved = q.deliver(response, [], save=path)
    if args.paper:
        saved.update(paper=args.paper, sheet_sha256=args.sha256, graded=False)
    return {**saved, "engine": args.engine, "strategy": args.strategy, "sdk_version": sdk,
            "questions_sha256": args.sha256, "answers": count, "provider_requests": 0, "writes_authorized": False}


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(self, "supply this option only once")
        setattr(namespace, self.dest, values)


def explain(output, issues, locale):
    result = output.get("reason", output["status"])
    if locale == "json":
        return canonical({"result": result, "issues": issues, "graded": False, "writes_authorized": False}).decode()
    zh = locale == "zh-CN"
    lines = ["仅核对格式和题目归属，未评分，未授权写入。" if zh else
             "Format and task identity only. No grading or write authority."]
    if not issues:
        hints = {
            "ADVICE_FORMAT_CHECKED": (f"{output.get('answers')} 题格式通过。", f"Format checked for {output.get('answers')} answers."),
            "INVALID_PAPER": ("请核对单卷原件和卷号。", "Check the original worksheet and paper letter."),
            "INVALID_PAPER_REPLY": ("需要题面指纹与完整答卷，不能提交草稿。", "Supply the sheet digest and completed reply. No drafts."),
            "INVALID_REFUND_ADVICE": ("请交回匿名编号到动作的映射。", "Return a map of anonymous IDs to actions."),
            "INVALID_ADVICE": ("只交回填好的 reply_template，不要附加字段。", "Return just the filled reply_template, without extra fields."),
            "INVALID_ADVICE_JSON": ("请检查 UTF-8 JSON 和重复字段。", "Check UTF-8 JSON and duplicate keys."),
            "ADVICE_QUESTIONS_MISMATCH": ("请找回本次任务的模板，勿移用旧答卷。", "Use the template for this task. Do not reuse a different handout."),
            "PACKET_DIGEST_MISMATCH": ("请分别核对任务和答卷的文件指纹。", "Confirm the separate task and reply digests."),
        }
        lines.append(hints.get(result, ("请核对原任务和文件指纹。", "Check the original task and file digests."))[0 if zh else 1])
    messages = {
        "COUNT": ("答案过多，请按原题面逐题填写。", "Too many answers. Use the original questions."),
        "FIELDS": ("每项只应包含 id 和 action 两个字段，id 必须是字符串。", "Use only id and action, with a string id."),
        "ID": ("id 不属于当前题面。", "The id is not in this handout."),
        "ACTION": ("请从题面的 actions 选择一个有效动作。", "Choose a valid action from the handout."),
        "DUPLICATE": ("重复作答，请核对后仅保留一项。", "Duplicate answer. Check the entries and keep one."),
        "MISSING": ("找不到对应项，请检查 id 并补答。", "No matching entry. Check the id and supply one answer."),
    }
    for item in issues:
        parts = []
        if "question" in item:
            number = item["question"]
            parts.extend([f"第 {number} 题" if zh else f"Question {number}", item["id"]])
        if item["rows"]:
            rows = ", ".join(map(str, item["rows"]))
            parts.append(f"答卷第 {rows} 项" if zh else f"Answer positions {rows}")
        lines.append(" · ".join([*parts, messages[item["kind"]][0 if zh else 1]]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("file", type=Path, help="questions JSON under .local. For --check-advice use a refund handout or six-case agent task")
    parser.add_argument("sha256")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save-advice", action=Once, type=Path, help="run a fixed local policy")
    action.add_argument("--check-advice", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                        help="check IDs and actions against a refund handout or public agent task without grading")
    action.add_argument("--save-task", action=Once, type=Path, help="send public facts and an empty reply template to another Agent")
    action.add_argument("--check-task", action=Once, nargs=2, metavar=("FILE", "SHA256"), help="recompute a public Agent task")
    action.add_argument("--save-sheet", action=Once, type=Path, help="write a standalone offline answer form")
    action.add_argument("--check-sheet", action=Once, nargs=2, metavar=("FILE", "SHA256"), help="verify an offline answer form")
    parser.add_argument("--explain", action=Once, choices=("zh-CN", "en-US", "json"),
                        help="locate answer errors on stderr with --check-advice (positions start at 1)")
    parser.add_argument("--paper", action=Once, choices=("A", "B", "C"),
                        help="receive one blind worksheet only, for --save-advice or --check-advice")
    parser.add_argument("--engine", action=Once, choices=ENGINES)
    parser.add_argument("--audit-dir", action=Once, type=Path, help="new directory under .local for the openJiuwen SDK")
    parser.add_argument("--strategy", action=Once, choices=PAPER_STRATEGIES,
                        help="Fixed suggestion rules only. The control-* variants deliberately introduce "
                             "synthetic mistakes. No model or business tool runs.")
    args = parser.parse_args(argv)
    if args.paper and not (args.check_advice or args.save_advice):
        parser.error("--paper requires --save-advice or --check-advice")
    if not args.paper and args.strategy and args.strategy not in STRATEGIES:
        parser.error("this strategy requires --paper")
    if args.explain and not args.check_advice:
        parser.error("--explain requires --check-advice")
    if not args.save_advice and (args.engine or args.audit_dir or args.strategy):
        parser.error("only --save-advice can run an engine or a strategy")
    args.engine = args.engine or "python"
    args.strategy = args.strategy or "readback"
    if (args.engine == "openjiuwen") != bool(args.audit_dir):
        parser.error("only --engine openjiuwen requires --audit-dir")
    issues = []
    try:
        output = execute(args)
    except Exception as exc:
        if isinstance(exc, q.AnswerError):
            issues = exc.issues
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z0-9_]+", str(exc)) else "ADVICE_UNAVAILABLE"
        output = {"status": "REJECTED", "reason": reason}
    if args.explain:
        print(explain(output, issues, args.explain), file=sys.stderr)
    print(canonical(output).decode())
    return 3 if output["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
