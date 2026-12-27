"""Run both pinned plugin packages through the existing keyless openJiuwen worker."""
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from community.openjiuwen import refund_ledger as ledger
from demo.prepare_openjiuwen import LOCK_PIN
from runtime.runproof_runtime.effectwitness import timeout_jiuwen as sdk
from .inquiry.bridge import worker
from .inquiry.sources import canonical, digest, need, strict

ENGINE = "OPENJIUWEN_REACT_OFFLINE_POLICY"
OPERATIONS = {
    "refund_review": ("reconcile_refund_exports", "refund_result"),
    "refund_supplement": ("receive_refund_evidence", "supplement_result"),
    "refund_collection": ("collect_refund_originals", "collection_result"),
    "evidence_review": ("inspect_registered_originals", "evidence_result"),
}


def native_tools(invocations, catalog=ledger.TOOLS):
    """Use the plugin classes themselves. Only their model-facing text needs a JSON renderer."""
    modules = {}
    # The worker's current directory is the new, private SDK run folder.
    with TemporaryDirectory(dir=Path.cwd()) as folder:
        for family in sorted({spec[0] for spec in catalog.values()}):
            path = Path(folder) / (family + ".py")
            path.write_bytes(ledger.plugin_bytes(family))
            spec = spec_from_file_location("runproof_" + family, path)
            module = module_from_spec(spec)
            spec.loader.exec_module(module)
            modules[family] = module
    tools = []
    for family, name, class_name in catalog.values():
        class JsonTool(getattr(modules[family], class_name)):
            async def invoke(self, inputs, **kwargs):
                output = await super().invoke(inputs, **kwargs)
                invocations.append((self.card.name, canonical(inputs), canonical(output)))
                return output

            def render_for_llm(self, output):
                return canonical(output).decode("ascii")

        tool = JsonTool()
        need(tool.card.name == name, "PLUGIN_CARD")
        tools.append(tool)
    return tools


def refund_operation(supplement, collection):
    need(not (collection and supplement), "CONFLICTING_MODES")
    if collection:
        return "refund_collection"
    return "refund_supplement" if supplement else "refund_review"


async def investigate(case, *, supplement=False, collection=False):
    return await inspect_registered(case, refund_operation(supplement, collection))


async def inspect_registered(case, operation):
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall
    from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig

    # The host selects a fixed operation. Received material never names a tool or module.
    need(operation in OPERATIONS, "OPERATION")
    if operation == "refund_collection":
        from .inquiry import refund_collection as policy
    elif operation == "refund_supplement":
        from community.openjiuwen import refund_progress as policy
    elif operation == "evidence_review":
        from community.openjiuwen import evidence as policy
        policy.check_projection(case)
    else:
        policy = ledger
    purpose, response = OPERATIONS[operation]
    task = {"task": purpose, "case_sha256": digest(case)}
    observations, trace, invocations = {}, [], []
    pending = None
    names = {name for _, name, _ in policy.TOOLS.values()}

    class OfflinePlanner:
        """Choose at most one query per turn from the tool results received so far."""
        async def invoke(self, *, messages, tools, **kwargs):
            nonlocal pending
            need(len(tools) == len(names) and {tool.name for tool in tools} == names, "SDK_TOOLS")
            requests = [m.content for m in messages if m.role == "user"]
            need(requests == [canonical(task).decode()], "SDK_REQUEST")
            feedback = [m for m in messages if m.role == "tool"]
            need(len(feedback) == len(trace) + int(pending is not None), "SDK_FEEDBACK_COUNT")
            if pending is not None:
                action, payload = pending
                result = strict(feedback[-1].content.encode())
                expected = (policy.TOOLS[action][1], canonical({"payload": canonical(payload).decode()}),
                            canonical(result))
                need(len(invocations) == len(feedback) and invocations[-1] == expected, "SDK_DISPATCH")
                trace.append(ledger.record(action, payload, result, policy.TOOLS))
                observations[action] = result
            for i, (message, step) in enumerate(zip(feedback, trace), 1):
                need(message.tool_call_id == f"read{i}" and
                     message.content == canonical(step["result"]).decode(), "SDK_FEEDBACK")
            pending = policy.next_query(case, observations)
            if pending is None:
                return AssistantMessage(content=sdk.ACK, finish_reason="stop")
            action, payload = pending
            need(action not in observations and len(trace) < len(names), "DUPLICATE_READ")
            args = {"payload": canonical(payload).decode()}
            call = ToolCall(id=f"read{len(trace)+1}", type="function", name=policy.TOOLS[action][1],
                            arguments=canonical(args).decode())
            return AssistantMessage(content="", tool_calls=[call], finish_reason="tool_calls")

    identity = uuid4().hex
    desk = operation == "evidence_review"
    agent = ReActAgent(AgentCard(id=identity, name="RunProofEvidenceDesk" if desk else "RunProofRefundReview"))
    name = "offline-evidence-policy" if desk else "offline-refund-policy"
    agent.configure(ReActAgentConfig(model_name=name, max_iterations=5,
                                     max_iterations_hard_limit=5, parallel_tool_calls=False))
    agent.set_llm(OfflinePlanner())
    for tool in native_tools(invocations, policy.TOOLS):
        need(agent.ability_manager.add_ability(tool.card, tool).added, "REGISTRATION")
    result = await agent.invoke({"query": canonical(task).decode(), "conversation_id": identity})
    need(pending is None and result == {"output": sdk.ACK, "result_type": "answer"}, "SDK_ACK")
    return {"op": response, "case_sha256": digest(case), "trace": trace}


def run_session(bridge, case, *, supplement=False, collection=False):
    return run_registered(bridge, case, refund_operation(supplement, collection))


def run_registered(bridge, case, operation):
    need(operation in OPERATIONS, "OPERATION")
    if operation == "evidence_review":
        from community.openjiuwen.evidence import check_projection
        check_projection(case)
    command = {"op": operation, "case": case}
    need(len(canonical(command)) < 16384, "SDK_FRAME")
    bridge.send(command)
    answer = bridge.get()
    need(set(answer) == {"op", "case_sha256", "trace"} and answer["op"] == OPERATIONS[operation][1] and
         answer["case_sha256"] == digest(case), "SDK_CASE")
    return answer["trace"]


@contextmanager
def session(python, folder):
    need(sdk._locked()["lock_sha256"] == LOCK_PIN, "SDK_LOCK")
    with worker(python, folder) as bridge:
        yield bridge
    audit = strict((folder / "sdk" / "audit.json").read_bytes())
    need(audit["blocked_network_or_process_events"] == [] and audit["provider_requests"] == 0, "SDK_BOUNDARY")


def run(python, folder, case):
    with session(python, folder) as bridge:
        return run_session(bridge, case)
