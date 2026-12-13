"""Answer a pinned handout with a fixed offline policy. No original records or write tools are needed."""

import argparse
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path
import re

from . import decision_handout as q
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, strict


STRATEGIES = ("readback", "always-continue", "control-hold-rollback", "control-retry-unread-refund")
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


def _local_engine(engine, read, suggest):
    if engine == "langgraph":
        from integrations.langgraph.review import run_review

        # This graph proposes actions only. It has no path to a human sign-off.
        return run_review(lambda: suggest(read()), pause_for=lambda _: None)
    if engine == "pydantic-ai":
        from integrations.pydantic_ai.review_saved import call_fixed_tool

        def propose_dispositions(handout: dict) -> dict:
            """Propose six actions from the public observations alone."""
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


def answer(raw, strategy, run=None, *, engine=None):
    """An SDK must relay the one actual reply unchanged. Never ask a policy for another answer."""
    data = q.read_handout(raw)
    if strategy not in STRATEGIES:
        raise ValueError("UNKNOWN_STRATEGY")
    pin = sha256(raw).hexdigest()
    if engine is None:
        engine = "openjiuwen" if run is not None else "python"
    if (run is not None) != (engine == "openjiuwen"):
        raise ValueError("WORKFLOW_ENGINE_MISMATCH")
    if engine == "python":
        return canonical(propose(data, strategy, pin)), None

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
        response = propose(payload, strategy, pin)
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
    if calls != ["read", "suggest"] or len(replies) != 1:
        raise ValueError("WORKFLOW_REPLY_MISMATCH")
    return _checked_reply(output, engine, replies[0])


def propose(data, strategy, pin):
    answers = [{"id": row["id"], "action": proposed_action(row["task"], row["facts"], strategy)}
               for row in data["questions"]]
    return {"schema": q.ADVICE, "questions_sha256": pin, "answers": answers}


def sheet(raw):
    """A standalone answer form receives only the validated handout and its hash."""
    q.read_handout(raw)
    template = Path(__file__).with_name("decision_sheet.html").read_text(encoding="utf-8")
    body = raw.decode("ascii").replace("<", "\\u003c")
    return (template.replace("<!--handout-->", body)
            .replace("<!--fingerprint-->", sha256(raw).hexdigest())
            .replace("/* wording */", q.wording())
            .replace("<!--format-->", q.ADVICE).encode("utf-8"))


def public_task(raw):
    """Portable instructions and an unfilled reply, with no evaluator or privileged fields."""
    handout = q.read_handout(raw)
    instructions = Path(__file__).with_name("decision_instructions.txt").read_text(encoding="utf-8").strip()
    return canonical({
        "schema": "runproof-decision-task/v1", "instructions": instructions, "handout": handout,
        "reply_template": {"schema": q.ADVICE, "questions_sha256": sha256(raw).hexdigest(),
                           "answers": [{"id": item["id"], "action": None} for item in handout["questions"]]},
    })


def check_advice(task, reply):
    """Check the public exchange only. Never use an answer key or execute the task text."""
    try:
        handout = strict(task)["handout"]
        raw = canonical(handout)
    except (ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("INVALID_TASK") from None
    if public_task(raw) != task:
        raise ValueError("TASK_CONTENT_MISMATCH")

    pin = sha256(raw).hexdigest()
    advice = q.read_pinned(*reply)
    answers = q.read_answers(advice, pin, [row["id"] for row in handout["questions"]])
    return {"status": "ADVICE_FORMAT_CHECKED", "answers": len(answers), "graded": False,
            "writes_authorized": False, "task_sha256": sha256(task).hexdigest(),
            "questions_sha256": pin, "advice_sha256": sha256(advice).hexdigest()}


def execute(args):
    raw = q.read_pinned(args.file, args.sha256)
    if args.check_advice:
        return check_advice(raw, args.check_advice)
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

    response, sdk = answer(raw, args.strategy, run, engine=args.engine)
    saved = q.deliver(response, [], save=path)
    return {**saved, "engine": args.engine, "strategy": args.strategy, "sdk_version": sdk,
            "questions_sha256": args.sha256, "answers": 6, "provider_requests": 0, "writes_authorized": False}


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(self, "supply this option only once")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("file", type=Path, help="questions JSON under .local, or agent-task.json for --check-advice")
    parser.add_argument("sha256")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save-advice", action=Once, type=Path, help="run a fixed local policy")
    action.add_argument("--check-advice", action=Once, nargs=2, metavar=("FILE", "SHA256"),
                        help="check a reply against a public agent task without grading its suggestions")
    action.add_argument("--save-task", action=Once, type=Path, help="send public facts and an empty reply template to another Agent")
    action.add_argument("--check-task", action=Once, nargs=2, metavar=("FILE", "SHA256"), help="recompute a public Agent task")
    action.add_argument("--save-sheet", action=Once, type=Path, help="write a standalone offline answer form")
    action.add_argument("--check-sheet", action=Once, nargs=2, metavar=("FILE", "SHA256"), help="verify an offline answer form")
    parser.add_argument("--engine", action=Once, choices=ENGINES)
    parser.add_argument("--audit-dir", action=Once, type=Path, help="new directory under .local for the openJiuwen SDK")
    parser.add_argument("--strategy", action=Once, choices=STRATEGIES,
                        help="Fixed suggestion rules only. The control-* variants deliberately introduce "
                             "synthetic mistakes. No model or business tool runs.")
    args = parser.parse_args(argv)
    if not args.save_advice and (args.engine or args.audit_dir or args.strategy):
        parser.error("only --save-advice can run an engine or a strategy")
    args.engine = args.engine or "python"
    args.strategy = args.strategy or "readback"
    if (args.engine == "openjiuwen") != bool(args.audit_dir):
        parser.error("only --engine openjiuwen requires --audit-dir")
    try:
        output = execute(args)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z0-9_]+", str(exc)) else "ADVICE_UNAVAILABLE"
        output = {"status": "REJECTED", "reason": reason}
    print(canonical(output).decode())
    return 3 if output["status"] == "REJECTED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
