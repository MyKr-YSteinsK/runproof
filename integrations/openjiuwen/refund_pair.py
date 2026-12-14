"""Answer two public refund handouts in one offline run. No host reference or business records."""
import argparse
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from platform import python_version
import re
from uuid import uuid4

from . import answer_questions as agent, decision_handout as q
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical, digest, strict


TASK = "runproof-refund-pair-task/v1"
RESULT = "runproof-refund-pair/v1"


def task_for(focus, full):
    return {"schema": TASK, "focus": focus, "full": full}


def read_task(raw):
    data = strict(raw)
    if not isinstance(data, dict) or canonical(task_for(data.get("focus"), data.get("full"))) != raw:
        raise ValueError("INVALID_PAIR_TASK")
    focus, full = [q.read_refunds(data[k], canonical(data[k])) for k in ("focus", "full")]
    subset, source = [d["questions"] for d in (focus, full)]
    if ({row["id"] for row in subset} & {row["id"] for row in source}
            or Counter(canonical(r["facts"]) for r in subset) - Counter(canonical(r["facts"]) for r in source)):
        raise ValueError("INVALID_PAIR_SCOPE")
    return data


def _step(run, role, handout, choices, parent=None):
    questions, reply = digest(handout), digest(choices)
    return {"role": role, "questions_sha256": questions, "reply_sha256": reply, "choices": choices,
            "binding_sha256": digest([run, role, questions, reply, parent])}


def _result(run, focus, full=None):
    return {"schema": RESULT, "status": "COMPLETE" if full else "FOCUS_ONLY", "run": run,
            "focus": focus, "full": full, "writes_authorized": False, "provider_requests": 0,
            "issuer": "NOT_ESTABLISHED"}


def _workflow(engine, folder):
    if engine == "openjiuwen":
        from .review_batch import readonly_runner
        return readonly_runner(folder / "audit")
    return nullcontext(None)


def _save(path, value):
    raw = canonical(value)
    receipt = q.deliver(raw, [], save=path)
    q.read_pinned(path, receipt["sha256"])
    return receipt["sha256"]


def execute(args, progress):
    task = read_task(q.read_pinned(args.task, args.sha256))
    folder = Path(args.out).absolute()
    folder = q.packet_path(folder / "focused.json").parent
    if folder == q.LOCAL or folder.exists():
        raise ValueError("OUTPUT_EXISTS")
    folder.mkdir()
    with _workflow(args.engine, folder) as workflow:
        def respond(role):
            raw, sdk = agent.answer(canonical(task[role]), args.strategy, workflow, engine=args.engine)
            return strict(raw), sdk

        choices, sdk = respond("focus")
        run = {"pair_id": uuid4().hex, "task_sha256": args.sha256, "engine": args.engine,
               "python_version": python_version(), "sdk_version": sdk, "strategy": args.strategy}
        focus = _step(run, "focus", task["focus"], choices)
        checkpoint = _result(run, focus)
        progress["focused_sha256"] = _save(folder / "focused.json", checkpoint)
        choices, version = respond("full")
        if version != run["sdk_version"]:
            raise ValueError("SDK_VERSION_CHANGED")
        full = _step(run, "full", task["full"], choices, digest(checkpoint))
    # A completed pair must also have closed its SDK audit successfully.
    result = _result(run, focus, full)
    return {"status": "COMPLETE", "run": run, "pair_sha256": _save(folder / "pair.json", result)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("task", type=Path)
    parser.add_argument("sha256", help="separate digest of the public paired task")
    parser.add_argument("--out", type=Path, required=True, action=agent.Once, help="new directory under .local/")
    parser.add_argument("--engine", choices=agent.ENGINES, action=agent.Once)
    parser.add_argument("--strategy", choices=agent.STRATEGIES, action=agent.Once)
    args = parser.parse_args(argv)
    args.engine = args.engine or "python"
    args.strategy = args.strategy or "readback"
    progress = {"writes_authorized": False, "provider_requests": 0}
    try:
        result = execute(args, progress)
        code = 0
    except Exception as exc:
        reason = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[A-Z0-9_]+", str(exc)) else "PAIR_FAILED"
        incomplete = "focused_sha256" in progress
        result = {"status": "INCOMPLETE" if incomplete else "REJECTED", "reason": reason}
        code = 2 if incomplete else 3
    print(canonical(progress | result).decode())
    return code


if __name__ == "__main__":
    raise SystemExit(main())
