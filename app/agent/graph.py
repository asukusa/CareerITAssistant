from __future__ import annotations

from typing import TYPE_CHECKING

from langgraph.graph import StateGraph, END

from app.agent.nodes import call_model, tool_node, route_agent_output
from app.agent.state import AgentState

if TYPE_CHECKING:
    from langgraph.checkpoint.base import BaseCheckpointSaver
    from langgraph.graph.state import CompiledStateGraph


def build_graph(
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    workflow = StateGraph(AgentState)  # type: ignore[arg-type]

    workflow.add_node("agent", call_model)
    workflow.add_node("tools", tool_node)

    workflow.set_entry_point("agent")

    workflow.add_conditional_edges(
        "agent",
        route_agent_output,
        {"continue": "tools", "end": END},
    )

    workflow.add_edge("tools", "agent")

    return workflow.compile(checkpointer=checkpointer)
