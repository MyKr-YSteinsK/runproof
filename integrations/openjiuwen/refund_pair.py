"""Answer two public refund handouts in one offline run. No host reference or business records."""
import argparse
from collections import Counter
from contextlib import nullcontext
from importlib.metadata import version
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


def _full_step(checkpoint, task, choices, resumed):
    pin = digest(checkpoint)
    parent = [pin, "resume"] if resumed else pin
    step = _step(checkpoint["run"], "full", task["full"], choices, parent)
    return step | {"resumed_from": pin} if resumed else step


def verify_pair(task, record, pin):
    """Reproduce fixed choices and bindings without invoking an SDK or authenticating the issuer."""
    run = record.get("run") if isinstance(record, dict) else None
    if not isinstance(run, dict) or set(run) != {"pair_id", "task_sha256", "engine", "strategy",
                                                 "python_version", "sdk_version"}:
        raise ValueError("INVALID_PAIR")
    sdk = run["sdk_version"]
    if (run["engine"] not in agent.ENGINES or run["strategy"] not in agent.STRATEGIES
            or not isinstance(run["pair_id"], str) or not re.fullmatch("[a-f0-9]{32}", run["pair_id"])
            or not isinstance(run["python_version"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", run["python_version"])
            or (sdk is not None if run["engine"] == "python" else
                not isinstance(sdk, str) or not re.fullmatch(r"[0-9][a-zA-Z0-9.+_-]{0,63}", sdk))):
        raise ValueError("INVALID_PAIR_SETTINGS")
    if run["task_sha256"] != digest(task):
        raise ValueError("PAIR_TASK_MISMATCH")

    def reproduce(role):
        return agent.propose(task[role], run["strategy"], digest(task[role]))

    focus = _step(run, "focus", task["focus"], reproduce("focus"))
    expected = _result(run, focus)
    if record.get("full") is not None:
        resumed = isinstance(record["full"], dict) and "resumed_from" in record["full"]
        expected = _result(run, focus, _full_step(expected, task, reproduce("full"), resumed))
    if canonical(expected) != canonical(record) or digest(expected) != pin:
        raise ValueError("PAIR_MISMATCH")
    return expected


def _resume(args, task):
    path, pin = args.resume
    checkpoint = verify_pair(task, strict(q.read_pinned(path, pin)), pin)
    if checkpoint["full"] is not None:
        raise ValueError("PAIR_ALREADY_COMPLETE")
    run = checkpoint["run"]
    if (args.engine, args.strategy, python_version()) != (run["engine"], run["strategy"], run["python_version"]):
        raise ValueError("RESUME_SETTINGS_MISMATCH")
    if args.engine != "python":
        package = "pydantic-ai-slim" if args.engine == "pydantic-ai" else args.engine
        if version(package) != run["sdk_version"]:
            raise ValueError("RESUME_SETTINGS_MISMATCH")
    return checkpoint


def execute(args, progress):
    task = read_task(q.read_pinned(args.task, args.sha256))
    checkpoint = _resume(args, task) if args.resume else None
    folder = Path(args.out).absolute()
    folder = q.packet_path(folder / "focused.json").parent
    if folder == q.LOCAL or folder.exists():
        raise ValueError("OUTPUT_EXISTS")
    folder.mkdir()
    with _workflow(args.engine, folder) as workflow:
        def respond(role):
            raw, sdk = agent.answer(canonical(task[role]), args.strategy, workflow, engine=args.engine)
            return strict(raw), sdk

        if checkpoint is None:
            choices, sdk = respond("focus")
            run = {"pair_id": uuid4().hex, "task_sha256": args.sha256, "engine": args.engine,
                   "python_version": python_version(), "sdk_version": sdk, "strategy": args.strategy}
            focus = _step(run, "focus", task["focus"], choices)
            checkpoint = _result(run, focus)
        else:
            run, focus = checkpoint["run"], checkpoint["focus"]
        progress["focused_sha256"] = _save(folder / "focused.json", checkpoint)
        choices, version = respond("full")
        if version != run["sdk_version"]:
            raise ValueError("SDK_VERSION_CHANGED")
        full = _full_step(checkpoint, task, choices, bool(args.resume))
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
    parser.add_argument("--resume", nargs=2, action=agent.Once, metavar=("FOCUSED_FILE", "SHA256"),
                        help="reuse a checked checkpoint with matching settings, writing only into a new directory")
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
