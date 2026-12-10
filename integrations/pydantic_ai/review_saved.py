"""Verify saved RunProof evidence directly or through an offline Pydantic AI agent."""
import argparse
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import sys

from integrations.config_center.save_evidence import EXIT as CONFIG_SAVE_EXIT
from integrations.config_center.save_evidence import _summarize as summarize_config_save
from integrations.jiuwenswarm import config_save, saved_request
from integrations.jiuwenswarm.saved_files import SHA256, read_saved_file, require_received_directory, require_saved_owner
from runtime.runproof_runtime.effectwitness.product_local_contracts import REQUEST, strict


ROOT = Path(__file__).resolve().parents[2]
MAX_ENTRY_BYTES = 16 * 1024
ENTRY_MODES = {
    "runproof-saved-request": ("--investigation-sha256", "--witness-sha256"),
    "runproof-config-save": ("--config-handoff-sha256", "--config-additional-snapshot-sha256"),
}
EVIDENCE_EXIT = CONFIG_SAVE_EXIT | {"SAVED_EFFECTS_CONFIRMED": 0, "REQUEST_NOT_AVAILABLE": 2}
SUMMARY = {
    "zh-CN": {
        "SAVED_EFFECTS_CONFIRMED": "已从保存的证据核对到原请求的业务效果。",
        "NEEDS_REVIEW": "保存的证据不足以确认业务效果。请保留原请求号，暂停写入并转人工核对。",
        "REQUEST_NOT_AVAILABLE": "该请求不在这份证据的登记范围内。请核对原请求号和注册文件。",
        "REJECTED": "证据未通过核验。请核对原文件和可信指纹。",
        "VERIFIED_BY_ORIGINAL_WITNESS": "原执行已由匹配的原凭证证实完成。",
        "REQUIRES_SUCCESS_WITNESS": "确认原执行完成还需配对的原凭证和可信指纹。",
    },
    "en-US": {
        "SAVED_EFFECTS_CONFIRMED": "The saved evidence confirms the effects of the original request.",
        "NEEDS_REVIEW": "The saved evidence is insufficient. Keep the original request ID, pause writes, and request a manual review.",
        "REQUEST_NOT_AVAILABLE": "This request is outside the registered evidence. Check the original request ID and registration file.",
        "REJECTED": "Evidence verification failed. Check the original files and trusted fingerprints.",
        "VERIFIED_BY_ORIGINAL_WITNESS": "The matching original Witness confirms completion of the original execution.",
        "REQUIRES_SUCCESS_WITNESS": "To confirm completion, obtain the matching original Witness and its trusted fingerprint.",
    },
}


def _print_summary(name, evidence, locale):
    status = evidence["status"]
    if name == "inspect_config_save" and status in CONFIG_SAVE_EXIT:
        summarize_config_save(evidence, locale)
        return
    messages = SUMMARY[locale]
    completion = messages.get(evidence.get("task_completion"))
    if completion:
        print(completion, file=sys.stderr)
    print(messages.get(status, messages["REJECTED"]), file=sys.stderr)


def _prepared_arguments(path, expected_sha256=None):
    if expected_sha256 is not None and not SHA256.fullmatch(expected_sha256):
        raise ValueError("INVALID_ENTRY_SHA256")
    try:
        raw = read_saved_file(path, MAX_ENTRY_BYTES)
    except OSError as error:
        raise ValueError("SAVED_REVIEW_ENTRY_UNREADABLE") from error
    if len(raw) > MAX_ENTRY_BYTES:
        raise ValueError("SAVED_REVIEW_ENTRY_TOO_LARGE")
    if expected_sha256 is not None and sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("ENTRY_DIGEST_MISMATCH")
    try:
        entry = strict(raw.removeprefix(b"\xef\xbb\xbf"))
    except (ValueError, RecursionError) as error:
        raise ValueError("SAVED_REVIEW_ENTRY_INVALID") from error
    if not isinstance(entry, dict) or entry.get("transport") != "stdio" or entry.get("enabled") is not True:
        raise ValueError("SAVED_REVIEW_ENTRY_INVALID")
    name, owner, arguments = (entry.get(key) for key in ("name", "cwd", "args"))
    if (not isinstance(name, str) or name not in ENTRY_MODES or not isinstance(owner, str) or "\0" in owner
            or not isinstance(arguments, list) or not all(isinstance(arg, str) for arg in arguments)
            or len(arguments) not in (6, 8) or arguments[:3] != ["-B", "-m", "integrations.jiuwenswarm.mcp_readonly"]
            or not arguments[3].startswith("--request-id=")):
        raise ValueError("SAVED_REVIEW_ENTRY_INVALID")
    required, optional = ENTRY_MODES[name]
    flags = set(arguments[4::2])
    if (required not in flags or not flags.issubset({required, optional}) or len(flags) != len(arguments[4::2])
            or not all(SHA256.fullmatch(value) for value in arguments[5::2])):
        raise ValueError("SAVED_REVIEW_ENTRY_INVALID")
    return ["--owner", owner, *arguments[3:]]


def _bind_review(root, owner, request_id, query=None, *, investigation_sha256=None, witness_sha256=None,
                 config_handoff_sha256=None, config_additional_snapshot_sha256=None, received_directory=None):
    if owner is None or request_id is None or (investigation_sha256 is None and config_handoff_sha256 is None):
        raise ValueError("provide --entry, or an owner, request ID and evidence digest")
    config = config_handoff_sha256 is not None
    if config and witness_sha256 is not None:
        raise ValueError("--witness-sha256 requires --investigation-sha256")
    if not config and config_additional_snapshot_sha256 is not None:
        raise ValueError("--config-additional-snapshot-sha256 requires --config-handoff-sha256")
    for anchor in (investigation_sha256, config_handoff_sha256, witness_sha256, config_additional_snapshot_sha256):
        if anchor is not None and not SHA256.fullmatch(anchor):
            raise ValueError("evidence SHA-256 values must contain 64 hexadecimal characters")
    pattern = config_save.REQUEST_NUMBER if config else REQUEST
    request = request_id if query is None else query
    if not pattern.fullmatch(request_id) or not pattern.fullmatch(request):
        raise ValueError("invalid saved request ID")
    try:
        owner = (require_saved_owner(root, owner) if received_directory is None
                 else require_received_directory(root, received_directory))
    except (RuntimeError, OSError) as error:
        raise ValueError(str(error) if isinstance(error, RuntimeError) else "TASK_OWNER_CWD_REQUIRED") from error
    if config:
        return "inspect_config_save", request, partial(
            config_save.inspect, owner, request_id, handoff_sha256=config_handoff_sha256,
            additional_snapshot_sha256=config_additional_snapshot_sha256,
        )
    return "inspect_saved_request", request, partial(
        saved_request.inspect, owner, request_id, investigation_sha256=investigation_sha256, witness_sha256=witness_sha256,
    )


def registered_review(root, path, expected_sha256, *, received_directory=None):
    """Bind the original request of one pinned registration to its verifier."""
    if expected_sha256 is None:
        raise ValueError("INVALID_ENTRY_SHA256")
    _, directory, request, *arguments = _prepared_arguments(path, expected_sha256)
    anchors = {flag[2:].replace("-", "_"): value for flag, value in zip(arguments[::2], arguments[1::2], strict=True)}
    return _bind_review(root, Path(directory), request.removeprefix("--request-id="),
                        received_directory=received_directory, **anchors)


def call_fixed_tool(name, implementation, arguments, prompt):
    from pydantic_ai import Agent, Tool
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
    from pydantic_ai.models import override_allow_model_requests
    from pydantic_ai.models.function import FunctionModel
    from pydantic_ai.usage import UsageLimits

    def reply(messages, _):
        if any(isinstance(part, ToolReturnPart) for message in messages for part in message.parts):
            return ModelResponse(parts=[TextPart("Saved evidence checked.")])
        return ModelResponse(parts=[ToolCallPart(name, arguments)])

    agent = Agent(FunctionModel(reply), tools=[Tool(implementation, name=name)], retries=0)
    agent.instrument = False
    with override_allow_model_requests(False):
        result = agent.run_sync(prompt, usage_limits=UsageLimits(request_limit=2, tool_calls_limit=1))
    parts = [part for message in result.new_messages() for part in message.parts]
    calls = [part for part in parts if isinstance(part, ToolCallPart)]
    returns = [part for part in parts if isinstance(part, ToolReturnPart)]
    if (len(calls) != 1 or len(returns) != 1 or calls[0].tool_name != name or returns[0].tool_name != name
            or calls[0].args_as_dict() != arguments or calls[0].tool_call_id != returns[0].tool_call_id):
        raise RuntimeError("SAVED_REVIEW_TOOL_CALL_MISMATCH")
    return returns[0].content


def run_agent(name, inspect, request):
    def review(request_id: str) -> dict:
        """Read verified evidence for the selected saved request."""
        return inspect(request_id)

    evidence = call_fixed_tool(name, review, {"request_id": request}, "Check the saved RunProof evidence.")
    return {"tool": name, "request_id": request, "tool_calls": 1, "provider": 0, "evidence": evidence}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--entry", type=Path, help="saved JSON from a RunProof preparation command")
    parser.add_argument("--entry-sha256", type=str.lower, help="trusted SHA-256 of the original registration file")
    parser.add_argument("--owner", type=Path, help="absolute directory from the prepared entry")
    parser.add_argument("--request-id", help="request bound to the prepared entry")
    parser.add_argument("--query", help="request to check, defaults to the bound request")
    parser.add_argument("--direct", action="store_true", help="use the deterministic verifier without an Agent SDK")
    parser.add_argument("--evidence-exit", action="store_true", help="return a process exit code based on the evidence result")
    parser.add_argument("--summary", choices=tuple(SUMMARY), help="show a readable explanation on stderr")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--investigation-sha256", type=str.lower)
    modes.add_argument("--config-handoff-sha256", type=str.lower)
    parser.add_argument("--witness-sha256", type=str.lower)
    parser.add_argument("--config-additional-snapshot-sha256", type=str.lower)
    args = parser.parse_args(argv)
    direct = args.direct
    evidence_exit = direct or args.evidence_exit
    locale = args.summary
    if args.entry_sha256 is not None and args.entry is None:
        parser.error("--entry-sha256 requires --entry")
    if args.entry is not None:
        allowed = {"entry", "entry_sha256", "query", "direct", "evidence_exit", "summary"}
        if any(value is not None for key, value in vars(args).items() if key not in allowed):
            parser.error("--entry supplies the owner, request ID and evidence digests")
        try:
            registered = _prepared_arguments(args.entry, args.entry_sha256)
        except ValueError as error:
            parser.error(str(error))
        if args.query is not None:
            registered.append("--query=" + args.query)
        args = parser.parse_args(registered)
    try:
        name, request, inspect = _bind_review(
            ROOT, args.owner, args.request_id, args.query,
            investigation_sha256=args.investigation_sha256, witness_sha256=args.witness_sha256,
            config_handoff_sha256=args.config_handoff_sha256,
            config_additional_snapshot_sha256=args.config_additional_snapshot_sha256,
        )
    except ValueError as error:
        parser.error(str(error))
    if direct:
        result = {"tool": name, "request_id": request, "tool_calls": 0, "provider": 0, "evidence": inspect(request)}
    else:
        result = run_agent(name, inspect, request)
    print(json.dumps(result, sort_keys=True))
    if locale is not None:
        _print_summary(name, result["evidence"], locale)
    return EVIDENCE_EXIT.get(result["evidence"]["status"], 3) if evidence_exit else 0


if __name__ == "__main__":
    raise SystemExit(main())
