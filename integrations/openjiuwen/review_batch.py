"""Review explicitly selected saved requests in Python or a local openJiuwen workflow."""

import argparse
import asyncio
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys

from integrations.pydantic_ai.review_saved import registered_review
from runtime.runproof_runtime.effectwitness import timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain


ROOT = Path(__file__).resolve().parents[2]
MAX_REQUESTS = 8
CONFIRMED = {"SAVED_EFFECTS_CONFIRMED", "CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}


def read_selections(entries):
    if not 1 <= len(entries) <= MAX_REQUESTS:
        raise ValueError("BATCH_SIZE_OUT_OF_RANGE")
    selected = [registered_review(ROOT, Path(path), pin.lower()) for path, pin in entries]
    if len({(tool, request) for tool, request, _ in selected}) != len(selected):
        raise ValueError("DUPLICATE_SAVED_REQUEST")
    return selected


def inspect_selections(selected):
    return [{"tool": tool, "request_id": request, "evidence": inspect(request)}
            for tool, request, inspect in selected]


def summarize(cases):
    manual = [
        {"tool": row["tool"], "request_id": row["request_id"]}
        for row in cases
        if row["evidence"].get("status") not in CONFIRMED or row["evidence"].get("next") != "REVIEW_SAVED_EVIDENCE"
    ]
    return {"status": "MANUAL_REVIEW_REQUIRED" if manual else "SAVED_REVIEWS_CHECKED",
            "checked": len(cases), "manual_review": manual, "cases": cases, "provider_requests": 0}


def run_workflow(selected, audit_dir):
    local = ROOT / ".local"
    audit_dir = Path(os.path.abspath(audit_dir))
    if audit_dir == local or not audit_dir.is_relative_to(local):
        raise ValueError("WORKFLOW_AUDIT_DIRECTORY_SCOPE")
    audit_dir = _plain(audit_dir)
    if audit_dir.exists():
        raise ValueError("OUTPUT_EXISTS")
    metadata = timeout_jiuwen.environment()
    with redirect_stdout(sys.stderr), timeout_jiuwen.driver(audit_dir) as driver:
        from openjiuwen.core.workflow import (
            End, Start, Workflow, WorkflowComponent, WorkflowExecutionState, create_workflow_session,
        )

        class Verify(WorkflowComponent):
            async def invoke(self, inputs, session, context):
                return {"cases": inspect_selections(selected)}

        class Triage(WorkflowComponent):
            async def invoke(self, inputs, session, context):
                return {"review": summarize(inputs["cases"])}

        workflow = Workflow()
        workflow.set_start_comp("start", Start())
        workflow.add_workflow_comp("verify", Verify())
        workflow.add_workflow_comp("triage", Triage(), inputs_schema={"cases": "${verify.cases}"})
        workflow.set_end_comp("end", End(), inputs_schema={"review": "${triage.review}"})
        workflow.add_connection("start", "verify")
        workflow.add_connection("verify", "triage")
        workflow.add_connection("triage", "end")
        session = create_workflow_session()
        output = driver.runner.run(asyncio.wait_for(workflow.invoke({}, session), timeout=35))
        if driver.blocked or output.state != WorkflowExecutionState.COMPLETED:
            raise ValueError("WORKFLOW_REVIEW_INCOMPLETE")
    return output.result["output"]["review"] | {
        "engine": "openjiuwen", "sdk_version": metadata["version"], "audit_dir": str(audit_dir),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", nargs=2, action="append", required=True, metavar=("FILE", "SHA256"),
                        help="prepared entry and its independently retained SHA-256")
    parser.add_argument("--engine", choices=("direct", "openjiuwen"), default="direct")
    parser.add_argument("--audit-dir", type=Path, help="new directory under .local for the native SDK run")
    args = parser.parse_args(argv)
    if (args.engine == "openjiuwen") != (args.audit_dir is not None):
        parser.error("use --audit-dir with --engine openjiuwen")
    try:
        selected = read_selections(args.entry)
        if args.engine == "openjiuwen":
            result = run_workflow(selected, args.audit_dir)
        else:
            result = summarize(inspect_selections(selected)) | {"engine": "direct"}
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SAVED_BATCH_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}, ensure_ascii=False))
        return 3
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 2 if result["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
