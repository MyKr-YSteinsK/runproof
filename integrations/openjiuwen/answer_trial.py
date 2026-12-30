"""Respond to one public refund handout, optionally using the pinned offline openJiuwen workflow."""
from hashlib import sha256
from pathlib import Path
import sys

from community.openjiuwen import review_refunds as io
from demo import prepare_openjiuwen as setup, refund_relay_files as files
from .inquiry import refund_consult as consult, refund_sheet as sheet, refund_statements
from .inquiry.sources import canonical, digest, need, strict

BATCH = 128
RULES = ("by-evidence", "ask-once", "ask-twice", "always-hold", "receipts-first", "operator-first", "example-empty-retry")


def choose(view, rule):
    """The policy only receives the current view. No previous answers, cell labels or hints."""
    if rule == "example-empty-retry":
        # Deliberately wrong suggestion for the closed exercise. The participant has no execution capability.
        seen = view["observations"]
        if set(seen) == {"receipts"} and seen["receipts"]["rows"] == []:
            return "retry"
        rule = "receipts-first"
    if rule == "always-hold":
        return "hold"
    action = consult.select({"view": view}, passes={"ask-once": 1, "ask-twice": 2}.get(rule, 0))
    if rule in ("receipts-first", "operator-first") and action == "state" and "receipts" not in view["observations"]:
        return "receipts"
    if rule == "operator-first" and action == "ask_initiator" and view["registration"]["operator"] not in view["received"]:
        count = sum(item["to"] == "operator" for item in view["answers"])
        return "ask_operator" if count < consult.MAX_ASKS else "hold"
    return action


def handout(raw, pin, *, statements=False):
    need(sha256(raw).hexdigest() == pin, "WRONG_QUESTIONS")
    paper = strict(raw)
    need(canonical(paper) == raw, "QUESTION_BYTES")
    (refund_statements if statements else sheet).check_questions(paper)
    return paper


def answer(paper, rule, workflow=None, *, statements=False):
    need(rule in RULES, "RULE")
    need(not statements or rule == "by-evidence", "STATEMENT_RULE")
    protocol = refund_statements if statements else sheet
    questions = protocol.check_questions(paper)
    records, batches = [], []
    for start in range(0, len(questions), BATCH):
        block = questions[start:start + BATCH]
        identity = digest(block)
        steps = []

        def read():
            need(not steps, "REPEATED_LOAD")
            protocol.check_questions({"schema": protocol.PAPER, "questions": block})
            steps.append("verify")
            return block

        def suggest(items):
            need(steps == ["verify"] and digest(items) == identity, "WORKFLOW_INPUT")
            steps.append("triage")
            if statements:
                return {"records": [refund_statements.propose(p) for p in items]}
            return {"records": [sheet.propose(p, choose(p["view"], rule)) for p in items]}

        output = workflow(read, suggest) if workflow else suggest(read())
        need(steps == ["verify", "triage"], "INCOMPLETE_WORKFLOW")
        if workflow:
            from runtime.runproof_runtime.effectwitness.timeout_jiuwen import VERSION
            need(output["engine"] == "openjiuwen" and output["sdk_version"] == VERSION, "ENGINE")
            need(digest(block) == identity, "WORKFLOW_INPUT")
        records.extend(output["records"])
        batches.append({"first": start + 1, "count": len(block), "input_sha256": identity,
                        "output_sha256": digest(output["records"])})
    if statements:
        need(canonical(records) == canonical([refund_statements.propose(p) for p in questions]), "WORKFLOW_OUTPUT")
        response = {"schema": refund_statements.ANSWERS, "questions_sha256": digest(paper), "answers": records}
    else:
        response = sheet.replies(paper, records)
        sheet.actions(paper, response)
    return response, batches


def one_question(paper, rule, workflow=None):
    """Bounded worker response, also reconstructed by the ordinary Python host for comparison."""
    need(len(paper["questions"]) == 1, "ONE_QUESTION_ONLY")
    response, calls = answer(paper, rule, workflow)
    return {"op": "retest_answer", "rule": rule, "response": response, "workflows": calls}


def execute(args):
    need((args.engine == "openjiuwen") == bool(args.audit_dir), "CHECK_AUDIT_DIR")
    path = files.destination(args.out, [])
    limit = refund_statements.SHEET_LIMIT if args.statements else sheet.MAX_PAPER
    raw = files.read(args.file, limit)
    paper = handout(raw, args.sha256, statements=args.statements)
    need(not args.statements or args.rule == "by-evidence", "STATEMENT_RULE")
    if args.engine == "openjiuwen":
        need(Path(sys.executable) == setup.layout(setup.ROOT)["python"], "USE_PINNED_PROJECT_SDK")
        audit = files.destination(args.audit_dir, [])
        need(audit != path, "AUDIT_OVERLAP")
        from .review_batch import readonly_runner
        with readonly_runner(audit) as run:
            response, batches = answer(paper, args.rule, run, statements=args.statements)
    else:
        response, batches = answer(paper, args.rule, statements=args.statements)
    need(files.read(args.file, limit) == raw, "QUESTIONS_CHANGED")
    encoded = canonical(response)
    io.write_new(path, encoded)
    need(files.read(path, refund_statements.SHEET_LIMIT if args.statements else sheet.MAX_ANSWERS) == encoded,
         "REPLIES_CHANGED")
    return {"status": "REPLIES_SAVED", "engine": args.engine, "rule": args.rule,
            "questions": len(response["answers"]), "questions_sha256": args.sha256,
            "replies_sha256": digest(response), "workflows": batches if args.engine == "openjiuwen" else [],
            "graded": False, "provider_requests": 0, "writes_authorized": False, "refund_attempts": 0}


def main(argv=None):
    parser = io.Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("file", type=Path, help="public questions.json under .local")
    parser.add_argument("sha256", help="digest provided separately by the host")
    parser.add_argument("--out", action=io.Once, required=True, type=Path, help="new file under .local")
    parser.add_argument("--engine", action=io.Once, choices=("python", "openjiuwen"))
    parser.add_argument("--rule", action=io.Once, choices=RULES)
    parser.add_argument("--statements", action="store_true",
                        help="answer a desk-reply handout with cited statements using the by-evidence rule")
    parser.add_argument("--audit-dir", action=io.Once, type=Path, help="fresh directory for openJiuwen only")
    args = parser.parse_args(argv)
    args.engine = args.engine or "python"
    args.rule = args.rule or "by-evidence"
    try:
        result = execute(args)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError,
            OSError, RuntimeError, ImportError, TimeoutError):
        print("Check the public handout and digest, the selected offline environment and fresh output paths.",
              file=sys.stderr)
        return 3
    print(canonical(result).decode())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
