"""The SDK sees a public refund question. Return control to the holder between requests."""
from uuid import uuid4

from .. import answer_trial
from . import refund_consult as consult, refund_sheet as sheet
from .sources import canonical, digest, fields, need

REQUEST = "rp_desk_request"
STATE = "rp_desk_state"
RECEIPTS = "rp_desk_receipts"
PROPOSE = "rp_desk_propose"


def plan(question):
    sheet.check_prompt(question)
    action = answer_trial.choose(question["view"], "by-evidence")
    args = {"question_id": digest(question)}
    if action in consult.ASK:
        name = REQUEST
        args["owner"] = consult.ASK[action]
    elif action in consult.READ:
        name = STATE if action == "state" else RECEIPTS
    else:
        name = PROPOSE
        args["decision"] = action
    return action, {"op": "desk_call", "name": name, "args": args}


def advance(first, apply, channel=None):
    """Host. One burst ends on a request or decision. An SDK cannot extend the read scope."""
    current = first
    if channel:
        channel.send({"op": "refund_desk", "question": first})
    calls = []
    while current is not None:
        action, expected = plan(current)
        if channel:
            need(canonical(channel.get()) == canonical(expected), "SDK_DESK_CALL")
        current = apply(current, action)
        fields_back = {"question": current}
        calls.append({"name": expected["name"], "input": digest(expected), "output": digest(fields_back)})
        if channel:
            channel.send(fields_back)
    if channel:
        result = channel.get()
        need(canonical(result) == canonical({"op": "desk_paused", "calls": calls}), "SDK_DESK_FEEDBACK")
    return calls


async def investigate(question, emit, receive):
    """One invocation per burst, so the agent never blocks waiting for a person."""
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall
    from openjiuwen.core.foundation.tool import tool
    from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig
    from runtime.runproof_runtime.effectwitness.timeout_jiuwen import ACK

    current = question
    pending = None
    calls, messages_seen = [], []

    def execute(name, question_id, **arguments):
        nonlocal current, pending
        frame = {"op": "desk_call", "name": name, "args": {"question_id": question_id, **arguments}}
        need(pending == frame, "SDK_DESK_DISPATCH")
        pending = None
        emit(frame)
        response = receive()
        fields(response, "question")
        nxt = response["question"]
        if name in (STATE, RECEIPTS):
            sheet.check_prompt(nxt)
            action = "state" if name == STATE else "receipts"
            need(nxt["session"] == current["session"] and nxt["turn"] == current["turn"] + 1 and
                 nxt["previous_reply_sha256"] == digest(sheet.propose(current, action)), "SDK_DESK_TURN")
            next_view, old = nxt["view"], current["view"]
            observations = dict(next_view["observations"])
            need(action not in old["observations"] and action in observations, "SDK_DESK_OBSERVATION")
            del observations[action]
            need(canonical({**next_view, "observations": observations}) == canonical(old), "SDK_DESK_CHANGED")
        else:
            need(nxt is None, "SDK_DESK_STOP")
        current = nxt
        calls.append({"name": name, "input": digest(frame), "output": digest(response)})
        messages_seen.append(canonical(response).decode())
        return messages_seen[-1]

    @tool(name=REQUEST, description="Ask one holder for the registered original. Wait for a new delivery.")
    def request(question_id: str, owner: str) -> str:
        return execute(REQUEST, question_id, owner=owner)

    @tool(name=STATE, description="Read the transaction snapshot at the time a decision was needed.")
    def state(question_id: str) -> str:
        return execute(STATE, question_id)

    @tool(name=RECEIPTS, description="Look for matching receipts at the same point in time.")
    def receipts(question_id: str) -> str:
        return execute(RECEIPTS, question_id)

    @tool(name=PROPOSE, description="Make a proposal for independent review. Never send a payment.")
    def propose(question_id: str, decision: str) -> str:
        return execute(PROPOSE, question_id, decision=decision)

    class OfflinePlanner:
        async def invoke(self, *, messages, tools, **kwargs):
            nonlocal pending
            need(pending is None and len(tools) == 4 and
                 {t.name for t in tools} == {REQUEST, STATE, RECEIPTS, PROPOSE}, "SDK_TOOLS")
            need([m.content for m in messages if m.role == "user"] == [canonical(question).decode()], "SDK_PROMPT")
            feedback = [(x.tool_call_id, x.content) for x in messages if x.role == "tool"]
            need(feedback == [(f"d{i}", raw) for i, raw in enumerate(messages_seen, 1)], "SDK_DESK_FEEDBACK")
            if current is None:
                return AssistantMessage(content=ACK, finish_reason="stop")
            need(len(calls) < 3, "SDK_DESK_LIMIT")
            _, pending = plan(current)
            call = ToolCall(id=f"d{len(calls) + 1}", type="function", name=pending["name"],
                            arguments=canonical(pending["args"]).decode())
            return AssistantMessage(finish_reason="tool_calls", tool_calls=[call])

    identity = uuid4().hex
    agent = ReActAgent(AgentCard(id=identity, name="RunProofRefundDesk"))
    agent.configure(ReActAgentConfig(model_name="offline-refund-desk", max_iterations=4,
                                    max_iterations_hard_limit=4, parallel_tool_calls=False))
    agent.set_llm(OfflinePlanner())
    for item in (request, state, receipts, propose):
        need(agent.ability_manager.add_ability(item.card, item).added, "REGISTRATION")
    answer = await agent.invoke({"query": canonical(question).decode(), "conversation_id": identity})
    need(current is None and pending is None and answer == {"output": ACK, "result_type": "answer"}, "SDK_ACK")
    return {"op": "desk_paused", "calls": calls}
