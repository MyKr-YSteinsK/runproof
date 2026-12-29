"""Review explicitly selected saved requests in Python or an offline Agent SDK."""

import argparse
import asyncio
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import sys

from integrations.langgraph.review import run_review
from integrations.pydantic_ai.review_saved import call_fixed_tool, registered_review
from runtime.runproof_runtime.effectwitness import timeout_jiuwen
from runtime.runproof_runtime.effectwitness.policy_evaluation import _plain

from runtime.runproof_runtime.effectwitness.product_local_contracts import canonical

from .batch_report import REVIEW_FIELDS, read_report, report_bytes, save_report


ROOT = Path(__file__).resolve().parents[2]
MAX_REQUESTS = 8
CONFIRMED = {"SAVED_EFFECTS_CONFIRMED", "CONFIRMED_COMMITTED", "CONFIRMED_ROLLED_BACK"}


def read_selections(entries, received_directories=None):
    if not 1 <= len(entries) <= MAX_REQUESTS:
        raise ValueError("BATCH_SIZE_OUT_OF_RANGE")
    directories = [None] * len(entries) if received_directories is None else received_directories
    selected = [registered_review(ROOT, Path(path), pin.lower(), received_directory=directory)
                for (path, pin), directory in zip(entries, directories, strict=True)]
    if len({(tool, request) for tool, request, _ in selected}) != len(selected):
        raise ValueError("DUPLICATE_SAVED_REQUEST")
    return selected


def inspect_selections(selected):
    return [{"tool": tool, "request_id": request, "evidence": inspect(request)}
            for tool, request, inspect in selected]


def requires_manual_review(evidence):
    return evidence.get("status") not in CONFIRMED or evidence.get("next") != "REVIEW_SAVED_EVIDENCE"


def summarize(cases):
    manual = [
        {"tool": row["tool"], "request_id": row["request_id"]}
        for row in cases
        if requires_manual_review(row["evidence"])
    ]
    return {"status": "MANUAL_REVIEW_REQUIRED" if manual else "SAVED_REVIEWS_CHECKED",
            "checked": len(cases), "manual_review": manual, "cases": cases, "provider_requests": 0}


def run_workflow(check_batch, audit_dir):
    return run_readonly_workflow(lambda: check_batch()["cases"], summarize, audit_dir)


def run_readonly_workflow(read, project, audit_dir):
    with readonly_runner(audit_dir) as run:
        return run(read, project)


@contextmanager
def readonly_runner(audit_dir):
    """Initialize the pinned SDK once. Each call creates a separate workflow and session."""
    local = ROOT / ".local"
    audit_dir = Path(os.path.abspath(audit_dir))
    if audit_dir == local or not audit_dir.is_relative_to(local):
        raise ValueError("WORKFLOW_AUDIT_DIRECTORY_SCOPE")
    audit_dir = _plain(audit_dir)
    if audit_dir.exists():
        raise ValueError("OUTPUT_EXISTS")
    metadata = timeout_jiuwen.environment()
    with redirect_stdout(sys.stderr), timeout_jiuwen.driver(audit_dir) as driver:
        yield bind_workflow(driver, metadata, audit_dir)


def bind_workflow(driver, metadata, audit_dir):
    """Share the audited driver, with a fresh workflow and SDK session for every call."""
    return lambda read, project: _invoke(driver, read, project, metadata["version"], audit_dir)


def _invoke(driver, read, project, sdk_version, audit_dir):
    from openjiuwen.core.workflow import (
        End, Start, Workflow, WorkflowComponent, WorkflowExecutionState, create_workflow_session,
    )

    class Verify(WorkflowComponent):
        async def invoke(self, inputs, session, context):
            return {"payload": read()}

    class Triage(WorkflowComponent):
        async def invoke(self, inputs, session, context):
            return {"review": project(inputs["payload"])}

    workflow = Workflow()
    workflow.set_start_comp("start", Start())
    workflow.add_workflow_comp("verify", Verify())
    workflow.add_workflow_comp("triage", Triage(), inputs_schema={"payload": "${verify.payload}"})
    workflow.set_end_comp("end", End(), inputs_schema={"review": "${triage.review}"})
    workflow.add_connection("start", "verify")
    workflow.add_connection("verify", "triage")
    workflow.add_connection("triage", "end")
    session = create_workflow_session()
    output = driver.runner.run(asyncio.wait_for(workflow.invoke({}, session), timeout=35))
    if driver.blocked or output.state != WorkflowExecutionState.COMPLETED:
        raise ValueError("WORKFLOW_REVIEW_INCOMPLETE")
    return output.result["output"]["review"] | {
        "engine": "openjiuwen", "sdk_version": sdk_version, "audit_dir": str(audit_dir),
    }


def run_pydantic_batch(check_batch):
    def inspect_saved_batch() -> dict:
        """Recheck the selected evidence and identify which requests need manual review."""
        return check_batch()

    result = call_fixed_tool("inspect_saved_batch", inspect_saved_batch, {}, "Check the selected RunProof batch.")
    return result | {"engine": "pydantic-ai", "sdk_version": version("pydantic-ai-slim"), "tool_calls": 1}


def acknowledge_manual(pending):
    print(json.dumps(pending, ensure_ascii=False, sort_keys=True), file=sys.stderr)
    print("Type retain to record that these requests are held for manual review.", file=sys.stderr, flush=True)
    return sys.stdin.readline(128).strip() == "retain"


def checked_engine(args, verify):
    """Bind an SDK response and any operator acknowledgement to the original read."""
    frozen = None
    calls = 0
    acknowledgement = None

    def check_once():
        nonlocal frozen, calls
        calls += 1
        if calls != 1:
            raise ValueError("BATCH_ENGINE_REPEATED")
        observed = verify()
        frozen = canonical({key: observed[key] for key in REVIEW_FIELDS})
        return json.loads(frozen)

    def confirm(pending):
        nonlocal acknowledgement
        if (frozen is None or acknowledgement is not None or not json.loads(frozen)["manual_review"] or
                canonical(pending) != canonical({"action": "MANUAL_REVIEW_NO_REPLAY",
                                                "requests": json.loads(frozen)["manual_review"]})):
            raise ValueError("BATCH_ENGINE_INTERRUPT_MISMATCH")
        acknowledgement = acknowledge_manual(pending)
        return acknowledgement

    if args.engine == "openjiuwen":
        result = run_workflow(check_once, args.audit_dir)
    elif args.engine == "pydantic-ai":
        result = run_pydantic_batch(check_once)
    else:
        result = run_review(check_once, confirm if args.acknowledge_manual else None)
    if (calls != 1 or frozen is None or not isinstance(result, dict)
            or canonical({key: result.get(key) for key in REVIEW_FIELDS}) != frozen
            or (args.engine == "langgraph" and result.get("handoff_acknowledged") is not bool(acknowledgement))):
        raise ValueError("BATCH_ENGINE_RESULT_MISMATCH")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--entry", nargs=2, action="append", metavar=("FILE", "SHA256"),
                           help="prepared entry and its independently retained SHA-256")
    selection.add_argument("--received-entry", nargs=3, action="append", metavar=("FILE", "SHA256", "DIRECTORY"),
                           help="pinned original entry and the recipient's copy of its evidence directory")
    selection.add_argument("--handoff", nargs=2, metavar=("DIRECTORY", "INDEX_SHA256"),
                           help="recheck a complete received batch before handing it to the selected engine")
    parser.add_argument("--engine", choices=("direct", "openjiuwen", "pydantic-ai", "langgraph"), default="direct")
    parser.add_argument("--audit-dir", type=Path, help="new directory under .local for the native SDK run")
    parser.add_argument("--acknowledge-manual", action="store_true", help="read a local acknowledgement when LangGraph pauses")
    reports = parser.add_mutually_exclusive_group()
    reports.add_argument("--save-report", type=Path, help="new JSON file under .local for the saved batch review")
    reports.add_argument("--verify-report", type=Path, help="recompute a saved batch review in ordinary Python")
    reports.add_argument("--save-manual-receipt", type=Path, help="save a receipt after the operator retains the manual queue")
    parser.add_argument("--report-sha256", type=str.lower, help="trusted fingerprint for --verify-report")
    args = parser.parse_args(argv)
    if (args.engine == "openjiuwen") != (args.audit_dir is not None):
        parser.error("use --audit-dir with --engine openjiuwen")
    if args.acknowledge_manual and args.engine != "langgraph":
        parser.error("--acknowledge-manual requires --engine langgraph")
    if args.save_manual_receipt is not None and (args.handoff is None or not args.acknowledge_manual):
        parser.error("--save-manual-receipt requires --handoff and --acknowledge-manual")
    if (args.verify_report is None) != (args.report_sha256 is None):
        parser.error("--verify-report and --report-sha256 are required together")
    if args.verify_report is not None and args.engine != "direct":
        parser.error("--verify-report requires the direct engine")
    try:
        stored = read_report(args.verify_report, args.report_sha256) if args.verify_report is not None else None
        source = None
        if args.handoff is not None:
            from .batch_handoff import verify_with_index

            directory, pin = args.handoff
            for destination in (args.audit_dir, args.save_report):
                if destination is not None and destination.resolve().is_relative_to(Path(directory).resolve()):
                    raise ValueError("BATCH_ENGINE_OUTPUT_OVERLAPS_HANDOFF")
            verified, index = verify_with_index(directory, pin.lower())
            source = verified["handoff"]
            entries = [(None, item["entry.json"]) for item in index["cases"]]

            def check_batch():
                return verified
        else:
            entries, directories = args.entry, None
            if args.received_entry is not None:
                entries = [(file, pin) for file, pin, _ in args.received_entry]
                directories = [directory for _, _, directory in args.received_entry]
            selected = read_selections(entries, directories)

            def check_batch():
                return summarize(inspect_selections(selected))

        result = check_batch() | {"engine": "direct"} if args.engine == "direct" else checked_engine(args, check_batch)
        if source is not None:
            result["handoff"] = source
        if args.save_manual_receipt is not None and result["handoff_acknowledged"]:
            from .manual_receipt import receipt_summary, save_receipt

            requests = [(item["tool"], item["request_id"]) for item in result["manual_review"]]
            receipt = save_receipt(Path(directory), args.save_manual_receipt, result, requests)
            result["manual_receipt"] = receipt_summary(receipt, "SAVED")
        if args.save_report is not None or stored is not None:
            raw = report_bytes(entries, result)
            if args.save_report is not None:
                save_report(ROOT, args.save_report, raw)
                report_status = "SAVED"
            elif raw != stored:
                raise ValueError("BATCH_REPORT_RESULT_MISMATCH")
            else:
                report_status = "VERIFIED_BY_RECOMPUTATION"
            result["report"] = {"status": report_status, "sha256": sha256(raw).hexdigest()}
    except ImportError:
        print(json.dumps({"status": "REJECTED", "reason": "SAVED_BATCH_ENGINE_UNAVAILABLE"}))
        return 3
    except (ValueError, OSError, RuntimeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "SAVED_BATCH_UNAVAILABLE"
        print(json.dumps({"status": "REJECTED", "reason": reason}, ensure_ascii=False))
        return 3
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 2 if result["manual_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
