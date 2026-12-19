"""Build or independently recompute a local two-round exercise. No model or business access."""

import argparse
import json
from pathlib import Path
import sys

from . import answer_questions as agent, blind_review, compare_papers, decision_handout as handout, paper_round
from .peer_risk import _reason
from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical


BEFORE = "control-retry-unread-refund"
AFTER = "control-retry-unread-shipment"
ROUNDS = ("before.json", "after.json")


def sample():
    """Keep this public fixture in presentation order, including its original JSON spacing."""
    operations = ("refund", "save", "shipment", "notification", "other")
    outcomes = ("confirmed", "rolled_back", "unavailable")
    cards = {f"local-case-{i * 3 + j}": {"operation": op, "observation": observation}
             for i, op in enumerate(operations) for j, observation in enumerate(outcomes)}
    return json.dumps(cards).encode("ascii")


def run_sheets(sheets, strategies, engine, audit):
    """One SDK initialization per trial. Each call can see one assigned sheet."""
    from contextlib import nullcontext

    runner = nullcontext()
    if engine == "openjiuwen":
        from .review_batch import readonly_runner

        runner = readonly_runner(audit)
    versions, replies = set(), []
    try:
        with runner as run:
            for strategy in strategies:
                answers = {}
                for key, sheet in sheets.items():
                    raw, version = agent.answer(sheet, strategy, run, engine=engine, paper=key)
                    if (version is None) != (engine == "python"):
                        raise ValueError("WORKFLOW_REPLY_MISMATCH")
                    versions.add(version)
                    if len(versions) != 1:
                        raise ValueError("WORKFLOW_VERSION_MISMATCH")
                    answers[key] = raw
                replies.append(answers)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("WORKFLOW_UNAVAILABLE") from error
    return replies, {"engine": engine, "sdk_version": versions.pop(),
                     "sdk_calls": 0 if engine == "python" else sum(map(len, replies))}


def generate(cards, before, after, *, engine="python", audit=None, execution=None):
    """One master snapshot, three separately presented sheets, one existing verifier."""
    outputs = {}
    if cards:
        raw = handout.read_pinned(*cards)
    else:
        raw = outputs["cards.json"] = sample()
    pin = blind_review._digest(raw)
    context = blind_review._papers(raw, pin)
    outputs.update({key + ".json": sheet for key, sheet in context[1].items()})
    replies, metadata = run_sheets(context[1], (before, after), engine, audit)
    if execution is not None:
        execution.update(metadata)
    rounds = []
    for name, answers in zip(ROUNDS, replies, strict=True):
        files = paper_round.assemble(*context, answers)
        outputs[name] = paper_round.encode(files, pin)
        rounds.append(compare_papers.review_round(context, files, blind_review._digest(outputs[name])))
    result = compare_papers.describe(pin, *rounds)
    outputs["changes.json"] = canonical(result)
    outputs["compare.html"] = compare_papers.page(result)
    return result, outputs


def deliver(folder, outputs, verify):
    """Never interpret received filenames or execute the supplied page."""
    if verify:
        if not folder.is_dir():
            raise ValueError("TRIAL_DIRECTORY")
        missing = set(outputs)
        for child in folder.iterdir():
            if child.name not in missing:
                raise ValueError("UNEXPECTED_TRIAL_MEMBER")
            missing.remove(child.name)
        if missing:
            raise ValueError("MISSING_TRIAL_" + sorted(missing)[0].split(".")[0].upper())
    else:
        if folder.parent == handout.LOCAL:
            handout.LOCAL.mkdir(exist_ok=True)
        try:
            folder.mkdir()
        except FileExistsError:
            raise ValueError("OUTPUT_EXISTS") from None
    pins = {}
    for name, raw in outputs.items():
        path = folder / name
        pin = blind_review._digest(raw)
        try:
            handout.deliver(raw, (), check=(path, pin) if verify else None, save=None if verify else path,
                            suffix=path.suffix, limit=paper_round.LIMIT if name in ROUNDS else handout.LIMIT)
        except (OSError, ValueError) as error:
            if verify:
                raise ValueError("TRIAL_MISMATCH_" + path.stem.upper()) from error
            raise
        pins[name] = pin
    return pins


def directories(args):
    folder = handout.packet_path(Path(args.verify if args.verify is not None else args.run) / "changes.json").parent
    if folder == handout.LOCAL:
        raise ValueError("PACKET_PATH_SCOPE")
    if args.run is not None and folder.exists():
        raise ValueError("OUTPUT_EXISTS")
    audit = None
    if args.audit_dir is not None:
        audit = handout.packet_path(args.audit_dir / "audit.json").parent
        if audit.is_relative_to(folder) or folder.is_relative_to(audit):
            raise ValueError("WORKFLOW_AUDIT_DIRECTORY_SCOPE")
        if audit.exists():
            raise ValueError("OUTPUT_EXISTS")
    return folder, audit


def execute(args):
    target = args.check_page or args.check_data
    folder, audit = (None, None) if target else directories(args)
    execution = {}
    result, outputs = generate(args.cards, args.before, args.after, engine=args.engine, audit=audit, execution=execution)
    if target:
        member = "compare.html" if args.check_page else "changes.json"
        checked = handout.deliver(outputs[member], (), check=target, suffix=Path(member).suffix)
        pins = {member: checked["sha256"]}
        status = "PAPER_TRIAL_FILE_RECOMPUTED"
    else:
        pins = deliver(folder, outputs, args.verify is not None)
        status = "PAPER_TRIAL_RECOMPUTED" if args.verify is not None else "PAPER_TRIAL_CREATED"
    return {
        "status": status,
        "source": "SUPPLIED" if args.cards else "SYNTHETIC",
        "before": args.before, "after": args.after, "cards_sha256": result["cards_sha256"],
        "counts": result["counts"], "operations": result["operations"],
        "assessments": [result[k]["assessment"] for k in ("before", "after")],
        "files": pins, **execution, "provider_requests": 0, "writes_authorized": False,
    }, compare_papers.exit_code(result)


def summary(result, locale):
    zh = locale == "zh-CN"
    count = result["counts"]
    if result["status"] == "PAPER_TRIAL_FILE_RECOMPUTED":
        label = "只核对了这一份文件" if zh else "Only this file was verified"
    elif result["status"] == "PAPER_TRIAL_RECOMPUTED":
        label = "整目录逐字复核通过" if zh else "All files matched independent recomputation"
    else:
        label = "练习已生成" if zh else "Exercise created"
    name = next(iter(result["files"])) if result["status"] == "PAPER_TRIAL_FILE_RECOMPUTED" else "compare.html"
    print(label + " · " + name, file=sys.stderr)
    print(result["before"], "->", result["after"], file=sys.stderr)
    if zh:
        print(f"标记风险 {count['before_risks']} -> {count['after_risks']} 笔，新增 {count['new_risk']}，修正 {count['resolved']}。只模拟建议，未写入业务。", file=sys.stderr)
    else:
        print(f"Flagged {count['before_risks']} -> {count['after_risks']}, new {count['new_risk']}, resolved {count['resolved']}. Fixed advice only. No business writes.", file=sys.stderr)
    if not count["withdrawn"]:
        print("没有可撤去的读回，无法判断证据影响。" if zh else "No readback to withdraw. Inconclusive.", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", metavar="NEW_DIR", action=agent.Once)
    mode.add_argument("--verify", metavar="DIR", action=agent.Once)
    mode.add_argument("--check-page", nargs=2, metavar=("FILE.html", "SHA256"), action=agent.Once)
    mode.add_argument("--check-data", nargs=2, metavar=("FILE.json", "SHA256"), action=agent.Once)
    parser.add_argument("--cards", nargs=2, metavar=("FILE", "SHA256"), action=agent.Once,
                        help="private synthetic master under .local, never copied into the output")
    parser.add_argument("--before", choices=agent.PAPER_STRATEGIES, action=agent.Once)
    parser.add_argument("--after", choices=agent.PAPER_STRATEGIES, action=agent.Once)
    parser.add_argument("--summary", action=agent.Once, choices=("zh-CN", "en-US"))
    parser.add_argument("--engine", action=agent.Once, choices=agent.ENGINES, help="fixed workflows, for --run only")
    parser.add_argument("--audit-dir", action=agent.Once, type=Path, help="separate fresh openJiuwen audit directory")
    args = parser.parse_args(argv)
    if args.run is None and (args.engine or args.audit_dir is not None):
        parser.error("only --run can request an engine or SDK audit directory")
    args.engine = args.engine or "python"
    if (args.engine == "openjiuwen") != (args.audit_dir is not None):
        parser.error("only --engine openjiuwen requires --audit-dir")
    args.before = args.before or BEFORE
    args.after = args.after or AFTER
    try:
        result, code = execute(args)
        if args.summary:
            summary(result, args.summary)
    except (OSError, ValueError, RecursionError) as error:
        result, code = {"status": "REJECTED", "reason": _reason(error), "writes_authorized": False}, 3
    print(canonical(result).decode("ascii"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
