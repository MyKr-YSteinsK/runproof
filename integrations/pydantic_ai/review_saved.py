"""Exercise one RunProof saved-evidence tool through an offline Pydantic AI agent."""
import argparse
from functools import partial
import json
from pathlib import Path

from integrations.jiuwenswarm import config_save, saved_request
from integrations.jiuwenswarm.saved_files import SHA256, require_saved_owner
from runtime.runproof_runtime.effectwitness.product_local_contracts import REQUEST


ROOT = Path(__file__).resolve().parents[2]


def run_agent(name, inspect, request):
    from pydantic_ai import Agent, Tool
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
    from pydantic_ai.models import override_allow_model_requests
    from pydantic_ai.models.function import FunctionModel
    from pydantic_ai.usage import UsageLimits

    def review(request_id: str) -> dict:
        """Read verified evidence for the selected saved request."""
        return inspect(request_id)

    def reply(messages, _):
        if any(isinstance(part, ToolReturnPart) for message in messages for part in message.parts):
            return ModelResponse(parts=[TextPart("Saved evidence checked.")])
        return ModelResponse(parts=[ToolCallPart(name, {"request_id": request})])

    agent = Agent(FunctionModel(reply), tools=[Tool(review, name=name)], retries=0)
    with override_allow_model_requests(False):
        result = agent.run_sync("Check the saved RunProof evidence.", usage_limits=UsageLimits(request_limit=2, tool_calls_limit=1))
    parts = [part for message in result.new_messages() for part in message.parts]
    calls = [part for part in parts if isinstance(part, ToolCallPart)]
    returns = [part for part in parts if isinstance(part, ToolReturnPart)]
    if (len(calls) != 1 or len(returns) != 1 or calls[0].tool_name != name or returns[0].tool_name != name
            or calls[0].args_as_dict() != {"request_id": request} or calls[0].tool_call_id != returns[0].tool_call_id):
        raise RuntimeError("SAVED_REVIEW_TOOL_CALL_MISMATCH")
    return {"tool": name, "request_id": request, "tool_calls": len(calls), "provider": 0, "evidence": returns[0].content}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", required=True, type=Path, help="absolute directory from the prepared entry")
    parser.add_argument("--request-id", required=True, help="request bound to the prepared entry")
    parser.add_argument("--query", help="request to check, defaults to the bound request")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--investigation-sha256", type=str.lower)
    modes.add_argument("--config-handoff-sha256", type=str.lower)
    parser.add_argument("--witness-sha256", type=str.lower)
    parser.add_argument("--config-additional-snapshot-sha256", type=str.lower)
    args = parser.parse_args(argv)
    config = args.config_handoff_sha256 is not None
    if config and args.witness_sha256 is not None:
        parser.error("--witness-sha256 requires --investigation-sha256")
    if not config and args.config_additional_snapshot_sha256 is not None:
        parser.error("--config-additional-snapshot-sha256 requires --config-handoff-sha256")
    for anchor in (args.investigation_sha256, args.config_handoff_sha256, args.witness_sha256,
                   args.config_additional_snapshot_sha256):
        if anchor is not None and not SHA256.fullmatch(anchor):
            parser.error("evidence SHA-256 values must contain 64 hexadecimal characters")
    pattern = config_save.REQUEST_NUMBER if config else REQUEST
    request = args.request_id if args.query is None else args.query
    if not pattern.fullmatch(args.request_id) or not pattern.fullmatch(request):
        parser.error("invalid saved request ID")
    try:
        owner = require_saved_owner(ROOT, args.owner)
    except (RuntimeError, OSError) as error:
        parser.error(str(error) if isinstance(error, RuntimeError) else "TASK_OWNER_CWD_REQUIRED")
    if config:
        name = "inspect_config_save"
        inspect = partial(config_save.inspect, owner, args.request_id, handoff_sha256=args.config_handoff_sha256,
                          additional_snapshot_sha256=args.config_additional_snapshot_sha256)
    else:
        name = "inspect_saved_request"
        inspect = partial(saved_request.inspect, owner, args.request_id, investigation_sha256=args.investigation_sha256,
                          witness_sha256=args.witness_sha256)
    print(json.dumps(run_agent(name, inspect, request), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
