from langgraph.graph import END, START, StateGraph

from .nodes import agent_node, execute_tools_node, route_after_agent
from .state import AgentState


def build_graph():
    """Assemble the LangGraph workflow for the micro-vacation planner."""

    builder = StateGraph(AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", execute_tools_node)

    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent",
        route_after_agent,
        {
            "tools": "tools",
            "__end__": END,
        },
    )
    builder.add_edge("tools", "agent")

    return builder.compile()


app = build_graph()
