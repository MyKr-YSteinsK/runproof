"""Run a public-only compare/ask loop with an offline openJiuwen ReAct agent."""
from uuid import uuid4

from community.openjiuwen import clarify
from .sources import canonical, digest, fields, need

COMPARE = "rp_evi_compare"
ASK = "rp_evi_ask"


def chooser(channel, calls):
    """Custodian side. Advance the worker by exactly the new answer, never a future answer."""
    if not channel:
        return clarify.decide
    previous = None
    complete = False

    def choose(public):
        nonlocal previous, complete
        need(not complete, "SESSION_CLOSED")
        expected = clarify.decide(public)
        answers = public["answers"]
        if previous is None:
            need(not answers, "ANSWER_BEFORE_QUESTION")
            channel.send({"op": "clarification", "catalog": public})
        else:
            need(answers and digest({**public, "answers": answers[:-1]}) == previous, "WRONG_TURN")
            channel.send({"answer": answers[-1]})
        previous = digest(public)
        observed = channel.get()
        fields(observed, "op", "view", "step", "tools")
        complete = expected["action"] != "ask"
        tools = [COMPARE] if complete else [COMPARE, ASK]
        need(observed["view"] == previous and observed["op"] == ("finished" if complete else "asking")
             and observed["tools"] == tools and canonical(observed["step"]) == canonical(expected), "SDK_QUESTION")
        calls.extend(tools)
        return observed["step"]

    return choose


async def investigate(catalog, emit, receive):
    """SDK side. A comparison may request a single answer. It cannot open a candidate."""
    from openjiuwen.core.foundation.llm import AssistantMessage, ToolCall
    from openjiuwen.core.foundation.tool import tool
    from openjiuwen.core.single_agent import AgentCard, ReActAgent, ReActAgentConfig
    from runtime.runproof_runtime.effectwitness.timeout_jiuwen import ACK

    need(catalog.get("answers") == [], "ANSWER_BEFORE_QUESTION")
    history = []
    pending = None
    view = catalog

    def expect(name, args):
        nonlocal pending
        need(pending == (name, args), "DISPATCH_MISMATCH")
        pending = None

    def record(name, result):
        raw = canonical(result).decode()
        history.append((name, raw))
        return raw

    @tool(name=COMPARE, description="Partition the current public catalog using only replies received so far.")
    def compare(view_id: str) -> str:
        expect(COMPARE, {"view_id": view_id})
        need(view_id == digest(view), "STALE_VIEW")
        return record(COMPARE, clarify.decide(view))

    @tool(name=ASK, description="Ask one outstanding question and wait for the holder's bound reply.")
    def ask(field: str, question_id: str) -> str:
        nonlocal view
        expect(ASK, {"field": field, "question_id": question_id})
        step = clarify.decide(view)
        need(step["action"] == "ask" and step["field"] == field and step["question_sha256"] == question_id,
             "STALE_QUESTION")
        emit({"op": "asking", "view": digest(view), "step": step, "tools": [COMPARE, ASK]})
        frame = receive()
        fields(frame, "answer")
        view = {**view, "answers": [*view["answers"], frame["answer"]]}
        clarify.decide(view)  # Reject a stale or malformed answer before it becomes a tool result.
        return record(ASK, frame["answer"])

    class OfflinePlanner:
        async def invoke(self, *, messages, tools, **kwargs):
            nonlocal pending
            need(pending is None and len(tools) == 2 and {t.name for t in tools} == {COMPARE, ASK}, "SDK_TOOLS")
            need([m.content for m in messages if m.role == "user"] == [canonical(catalog).decode()], "SDK_CATALOG")
            feedback = [m for m in messages if m.role == "tool"]
            need(len(feedback) == len(history), "MISSING_TOOL")
            for i, (msg, (_, raw)) in enumerate(zip(feedback, history), 1):
                need(msg.tool_call_id == f"read{i}" and msg.content == raw, "SDK_FEEDBACK")
            if history and history[-1][0] == COMPARE:
                step = clarify.decide(view)
                need(history[-1][1] == canonical(step).decode(), "SDK_DECISION")
                if step["action"] != "ask":
                    return AssistantMessage(content=ACK, finish_reason="stop")
                pending = ASK, {"field": step["field"], "question_id": step["question_sha256"]}
            else:
                pending = COMPARE, {"view_id": digest(view)}
            need(len(history) < 5, "STEP_LIMIT")
            name, args = pending
            call = ToolCall(id=f"read{len(history)+1}", type="function", name=name, arguments=canonical(args).decode())
            return AssistantMessage(finish_reason="tool_calls", tool_calls=[call])

    session = uuid4().hex
    agent = ReActAgent(AgentCard(id=session, name="RunProofClarification"))
    agent.configure(ReActAgentConfig(model_name="offline-clarification", max_iterations=6,
                                     max_iterations_hard_limit=6, parallel_tool_calls=False))
    agent.set_llm(OfflinePlanner())
    for item in (compare, ask):
        need(agent.ability_manager.add_ability(item.card, item).added, "REGISTRATION")
    result = await agent.invoke({"query": canonical(catalog).decode(), "conversation_id": session})
    step = clarify.decide(view)
    need(step["action"] != "ask" and result == {"output": ACK, "result_type": "answer"}
         and history[-1] == (COMPARE, canonical(step).decode()), "SDK_ACK")
    return {"op": "finished", "view": digest(view), "step": step, "tools": [COMPARE]}
