"""Ask about the opportunity to reach a ledger read. No private request or grant enters this tool."""
from uuid import uuid4

from .desk_review import LIMIT
from .sources import canonical, fields, need

TOOL = "rp_desk_prioritize"


def propose(counts):
    fields(counts, "one", "two")
    one, two = counts["one"], counts["two"]
    need(type(one) is type(two) is int and min(one, two) >= 0 and one + two <= LIMIT, "PICKUP_INPUT")
    if one:
        return "LAST_FILE" if one == 1 else "TIE"
    return "PARTIAL_ONLY" if two else "NO_CANDIDATE"


def call(counts):
    return {"name": TOOL, "input": counts, "proposal": propose(counts)}


def check(counts, channel):
    expected = call(counts)
    if channel:
        channel.send({"op": "refund_priority", "counts": counts})
        need(canonical(channel.get()) == canonical(expected), "SDK_PRIORITY_CHANGED")
    return expected


async def investigate(counts):
    """One real, offline ReAct dispatch. The holder and its filesystem are outside the worker."""
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall
    from openjiuwen.core.foundation.tool import tool
    from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig
    from runtime.runproof_runtime.effectwitness.timeout_jiuwen import ACK

    expected = call(counts)
    prompt = canonical(counts).decode()
    sent, replies = [], []

    @tool(name=TOOL, description="Compare eligible requests still missing one or two originals. Suggest only.")
    def prioritize(one: int, two: int) -> str:
        actual = call(dict(one=one, two=two))
        need(sent == [prompt] and not replies and canonical(actual) == canonical(expected), "SDK_PRIORITY_CALL")
        replies.append(canonical(actual).decode())
        return replies[0]

    class OfflinePlanner:
        async def invoke(self, *, messages, tools, **kwargs):
            need([t.name for t in tools] == [TOOL], "SDK_TOOLS")
            need([m.content for m in messages if m.role == "user"] == [prompt], "SDK_PROMPT")
            feedback = [(m.tool_call_id, m.content) for m in messages if m.role == "tool"]
            need(feedback == [("p1", response) for response in replies], "SDK_PRIORITY_FEEDBACK")
            if replies:
                return AssistantMessage(content=ACK, finish_reason="stop")
            need(not sent, "SDK_PRIORITY_LIMIT")
            sent.append(prompt)
            action = ToolCall(id="p1", type="function", name=TOOL, arguments=prompt)
            return AssistantMessage(finish_reason="tool_calls", tool_calls=[action])

    identity = uuid4().hex
    agent = ReActAgent(AgentCard(id=identity, name="RunProofRefundPriority"))
    agent.configure(ReActAgentConfig(model_name="offline-refund-priority", max_iterations=2,
                                    max_iterations_hard_limit=2, parallel_tool_calls=False))
    agent.set_llm(OfflinePlanner())
    need(agent.ability_manager.add_ability(prioritize.card, prioritize).added, "REGISTRATION")
    answer = await agent.invoke({"query": prompt, "conversation_id": identity})
    need(len(replies) == 1 and answer == {"output": ACK, "result_type": "answer"}, "SDK_ACK")
    return expected
