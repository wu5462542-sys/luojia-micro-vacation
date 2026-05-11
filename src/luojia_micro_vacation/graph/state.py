from __future__ import annotations

from operator import add
from typing import List

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import Annotated, TypedDict

from ..schemas import TravelPlan


class AgentState(TypedDict, total=False):
    """Shared LangGraph state for the micro-vacation planner."""

    messages: Annotated[List[AnyMessage], add_messages]
    final_plan: List[TravelPlan]
    search_count: Annotated[int, add]
