"""Supply a read-only RunProof batch to a LangGraph human handoff."""

from copy import deepcopy
from importlib.metadata import version
from typing import TypedDict
from uuid import uuid4


def run_review(check_batch, confirm_manual=None):
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.types import Command, interrupt
    from langsmith import tracing_context

    class ReviewState(TypedDict, total=False):
        review: dict
        handoff_acknowledged: bool

    checks = 0

    def inspect(state: ReviewState):
        nonlocal checks
        checks += 1
        return {"review": check_batch()}

    def next_node(state: ReviewState):
        return "manual" if state["review"]["manual_review"] else END

    def manual(state: ReviewState):
        confirmation = interrupt({"action": "MANUAL_REVIEW_NO_REPLAY", "requests": state["review"]["manual_review"]})
        if confirmation != "retain":
            raise ValueError("INVALID_MANUAL_ACKNOWLEDGEMENT")
        return {"handoff_acknowledged": True}

    graph = StateGraph(ReviewState)
    graph.add_node("inspect", inspect)
    graph.add_node("manual", manual)
    graph.add_edge(START, "inspect")
    graph.add_conditional_edges("inspect", next_node, {"manual": "manual", END: END})
    graph.add_edge("manual", END)
    workflow = graph.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 8}
    with tracing_context(enabled=False):
        result = workflow.invoke({}, config)
        review = result["review"]
        manual_queue = review["manual_review"]
        interruptions = result.get("__interrupt__", ())
        expected_interruptions = 1 if manual_queue else 0
        if len(interruptions) != expected_interruptions:
            raise RuntimeError("LANGGRAPH_REVIEW_INCOMPLETE")
        acknowledged = False
        if interruptions and confirm_manual is not None:
            pending, = interruptions
            if confirm_manual(deepcopy(pending.value)):
                result = workflow.invoke(Command(resume="retain"), config)
                acknowledged = result.get("handoff_acknowledged") is True
                if not acknowledged or result.get("__interrupt__") or result["review"] != review:
                    raise RuntimeError("LANGGRAPH_REVIEW_INCOMPLETE")
    if checks != 1:
        raise RuntimeError("LANGGRAPH_REVIEW_REPEATED")
    return review | {
        "engine": "langgraph", "sdk_version": version("langgraph"), "verified_batches": checks,
        "manual_interrupt": bool(interruptions), "handoff_acknowledged": acknowledged,
    }
