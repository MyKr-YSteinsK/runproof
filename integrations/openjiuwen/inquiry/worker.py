"""Keyless SDK worker. Exchange only allowlisted messages with the host, never free-form code."""
import asyncio
from contextlib import redirect_stdout
from pathlib import Path
import sys
from uuid import uuid4

from runtime.runproof_runtime.effectwitness import timeout_jiuwen as sdk
from .sources import READS, canonical, fields, need, strict
from .wire import call_for


def receive():
    raw = sys.stdin.buffer.readline(16385)
    need(0 < len(raw) <= 16384 and raw.endswith(b"\n"), "HOST_FRAME")
    return strict(raw)


async def investigate(request, emit, *, config=False):
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall
    from openjiuwen.core.foundation.tool import tool
    from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig

    observations, results = {}, []
    pending = None
    done = False
    reads = ("receipt", "history", "current") if config else READS

    def call(action):
        if config and action in reads:
            return action, {"id": request["id"]}
        return call_for(action, request["id"])

    def execute(name, args):
        nonlocal pending, done
        need(pending is not None and (name, args) == call(pending), "DISPATCH_MISMATCH")
        emit({"op": "execute", "action": pending, "id": args["id"]})
        reply = receive()
        fields(reply, "result")
        results.append(reply["result"])
        done = name == "propose"
        pending = None
        return canonical(reply["result"]).decode()

    @tool(name=reads[0], description="Check the save receipt." if config else "Check the transaction and current state for this request.")
    def state(id: str) -> str:
        return execute(reads[0], {"id": id})

    @tool(name=reads[1], description="Locate the requested revision." if config else "Inspect receipt rows and whether a pinned original is required.")
    def receipts(id: str) -> str:
        return execute(reads[1], {"id": id})

    @tool(name=reads[2], description="Read the current revision." if config else "Compare the supplied original against the registered digest.")
    def original(id: str) -> str:
        return execute(reads[2], {"id": id})

    @tool(name="propose", description="Record a proposed disposition for checking. Never execute it.")
    def propose(id: str, decision: str) -> str:
        return execute("propose", {"id": id, "decision": decision})

    actions = []

    class HostModel:
        async def invoke(self, *, messages, tools, **kwargs):
            nonlocal pending
            need(pending is None and len(actions) == len(results), "MISSING_TOOL")
            need(len(tools) == 4 and {item.name for item in tools} == {*reads, "propose"}, "SDK_TOOLS")
            users = [m for m in messages if m.role == "user"]
            need(len(users) == 1 and strict(users[0].content.encode()) == request, "SDK_REQUEST")
            feedback = [m for m in messages if m.role == "tool"]
            need(len(feedback) == len(results), "SDK_FEEDBACK_COUNT")
            for index, message in enumerate(feedback):
                value = strict(message.content.encode())
                need(message.tool_call_id == f"step{index + 1}" and
                     canonical(value) == canonical(results[index]), "SDK_FEEDBACK")
                if actions[index] in reads:
                    observations[actions[index]] = value
            if done:
                return AssistantMessage(content=sdk.ACK, finish_reason="stop")
            need(len(actions) < 4, "STEP_LIMIT")
            emit({"op": "choose", "view": {"request": request, "observations": observations}})
            reply = receive()
            fields(reply, "action")
            pending = reply["action"]
            name, args = call(pending)
            actions.append(pending)
            selected = ToolCall(id=f"step{len(actions)}", type="function", name=name,
                                arguments=canonical(args).decode())
            return AssistantMessage(finish_reason="tool_calls", tool_calls=[selected])

    session = uuid4().hex
    agent = ReActAgent(AgentCard(id=session, name="RunProofInvestigator"))
    agent.configure(ReActAgentConfig(model_name="runproof-host", max_iterations=5,
                                    max_iterations_hard_limit=5, parallel_tool_calls=False))
    agent.set_llm(HostModel())
    for item in (state, receipts, original, propose):
        need(agent.ability_manager.add_ability(item.card, item).added, "REGISTRATION")
    answer = await agent.invoke({"query": canonical(request).decode(), "conversation_id": session})
    need(done and answer == {"output": sdk.ACK, "result_type": "answer"}, "SDK_ACK")
    return actions


def main():
    pipe = sys.stdout.buffer

    def emit(message):
        pipe.write(canonical(message) + b"\n")
        pipe.flush()

    with redirect_stdout(sys.stderr):
        env = sdk.environment()
        with sdk.driver(Path(sys.argv[1])) as driver:
            emit({"op": "ready", "lock": env["lock_sha256"], "sdk": env["version"]})
            while True:
                command = receive()
                if command == {"op": "exit"}:
                    break
                if command.get("op") == "refund_context":
                    from ..answer_context import answer
                    from ..review_batch import bind_workflow
                    fields(command, "op", "packet", "rule")
                    workflow = bind_workflow(driver, env, Path(sys.argv[1]))
                    emit(answer(command["packet"], "openjiuwen", command["rule"], workflow))
                    continue
                if command.get("op") == "refund_retest":
                    from ..answer_trial import one_question
                    from ..review_batch import bind_workflow
                    fields(command, "op", "paper", "rule")
                    workflow = bind_workflow(driver, env, Path(sys.argv[1]))
                    emit(one_question(command["paper"], command["rule"], workflow))
                    continue
                if command.get("op") in ("refund_priority", "refund_branches"):
                    from .desk_pickup_agent import investigate as prioritize
                    fields(command, "op", "counts")
                    run = prioritize(command["counts"], scenario=command["op"] == "refund_branches")
                    result = driver.runner.run(asyncio.wait_for(run, timeout=45))
                    need(not driver.blocked, "SDK_BOUNDARY")
                    emit(result)
                    continue
                if command.get("op") == "refund_desk":
                    from .desk_agent import investigate as investigate_desk
                    fields(command, "op", "question")
                    run = investigate_desk(command["question"], emit, receive)
                    result = driver.runner.run(asyncio.wait_for(run, timeout=45))
                    need(not driver.blocked, "SDK_BOUNDARY")
                    emit(result)
                    continue
                if command.get("op") in ("clarification", "clarification_step", "dispute"):
                    from .clarify_agent import investigate as clarify
                    fields(command, "op", "catalog")
                    single = command["op"] == "clarification_step"
                    run = clarify(command["catalog"], emit, None if single else receive,
                                  dispute=command["op"] == "dispute")
                    result = driver.runner.run(asyncio.wait_for(run, timeout=45 if single else 300))
                    need(not driver.blocked, "SDK_BOUNDARY")
                    emit(result)
                    continue
                if command.get("op") in ("refund_review", "refund_supplement", "refund_collection", "evidence_review"):
                    from ..refund_ledger import inspect_registered
                    fields(command, "op", "case")
                    run = inspect_registered(command["case"], command["op"])
                    result = driver.runner.run(asyncio.wait_for(run, timeout=45))
                    need(not driver.blocked, "SDK_BOUNDARY")
                    emit(result)
                    continue
                if command.get("op") in ("shift", "shift_follow"):
                    from .followup import MODES
                    from .rollback import run_tools
                    mode, heads = None, 0
                    if command["op"] == "shift_follow":
                        fields(command, "op", "case", "mode", "heads")
                        mode, heads = command["mode"], command["heads"]
                        need(mode in MODES and type(heads) is int and 1 <= heads <= 24, "SHIFT_FOLLOW")
                    else:
                        fields(command, "op", "case")

                    def exchange(tool, case):
                        need(case == command["case"], "WRONG_CASE")
                        emit({"op": "inspect", "case": case, "tool": tool})
                        response = receive()
                        fields(response, "observation")
                        return response["observation"]

                    result = driver.runner.run(asyncio.wait_for(run_tools(command["case"], exchange, mode, heads), timeout=30))
                    need(not driver.blocked, "SDK_BOUNDARY")
                    emit(result)
                    continue
                config = command.get("op") == "config_inquiry"
                if config:
                    fields(command, "op", "request")
                else:
                    fields(command, "request")
                actions = driver.runner.run(asyncio.wait_for(investigate(command["request"], emit, config=config), timeout=300))
                need(not driver.blocked, "SDK_BOUNDARY")
                emit({"op": "done", "actions": actions})


if __name__ == "__main__":
    main()
