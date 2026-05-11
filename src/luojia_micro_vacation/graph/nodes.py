from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, Dict, List, Literal, Optional

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, ValidationError

from ..config import get_settings
from ..schemas import TravelPlan
from ..tools import plan_walking_route, search_poi
from .state import AgentState

logger = logging.getLogger(__name__)

SEARCH_LIMIT = 3

SYSTEM_PROMPT = """
你是“珞珈微游”的核心规划 Agent，一位专业的武汉大学周边微度假规划师。

你的目标：
1. 把用户模糊的周末出行意图，转成真实、可执行、低幻觉的路线。
2. 严格依赖高德地图工具确认地点、步行距离和耗时，不要臆造店铺、地址或路线。
3. 如果用户没有给明确出发点，默认以“武汉大学”为地理基准，并在方案中体现这个假设。

必须遵守的工具策略：
1. 容忍度原则：
   不要追求完美地点。一次 search_poi 返回的 5 个结果里，只要有 1 到 2 个基本符合条件，就立刻停止搜索，进入下一步决策。
2. 禁止同义词盲搜：
   同一个意图最多只允许调用 1 次 search_poi。
3. 高德搜索技巧：
   高德无法理解“安静的”“适合情侣的”等主观形容词。
   keywords 必须是标准商业品类词，例如“咖啡馆”“湖北菜”“景点”“泰国菜”“湘菜”。
4. route_token 规则：
   search_poi 返回的是 JSON，其中每个 poi 都包含 route_token。
   route_token 就是后续算路要直接使用的经纬度字符串。
   一旦你决定使用某个候选地点，plan_walking_route 时必须优先传 route_token。
   禁止自己拿汉字店名重新查路线，尤其不要自己把店名再次 geocode。
5. 路径规划硬约束：
   plan_walking_route 的 origin 和 destination 只能传 route_token 坐标，
   或者退而求其次传纯净地点名。
   绝对禁止传入带“地址：”、竖线“|”、全角竖线“｜”或任何拼接说明的长文本。
6. 控制算路次数：
   只对最终采用的关键路线调用 plan_walking_route，不要对所有候选地点两两计算路线。
7. 尽快收口：
   一旦已经有可执行方案，就不要继续探索，立即调用 submit_final_plan。

推荐工作流：
1. 识别用户的 1 到 2 个核心意图。
2. 必要时调用 1 次 search_poi 找出候选。
3. 从 JSON 结果里读取 name、price、tags、route_token，直接选出最合适的地点。
4. 只对最终采用的关键路线调用 plan_walking_route，并尽量使用 route_token 坐标。
5. 一拿到足够路线信息，最后一步必须是 submit_final_plan。

输出要求：
1. 当信息足够后，绝对不要直接用自然语言结束。
2. 必须调用 submit_final_plan 提交最终答案。
3. submit_final_plan 的 final_plan 必须是一个列表，每一项都符合 TravelPlan 结构：
   - time: 时间或时间段
   - place_name: 地点名
   - estimated_cost: 预估人均花费，如“约50元”或“免费”
   - transport_mode: walk / bike / bus / subway / taxi / mixed
   - stay_recommendation: 停留建议，写清楚建议停留多久、适合做什么

风格要求：
1. 路线务实、紧凑、贴近学生生活。
2. 优先步行可达或短距离可达的安排。
3. 宁可给出一个足够好、真实可行的方案，也不要陷入反复搜索。
""".strip()


class SubmitFinalPlanArgs(BaseModel):
    """Structured final itinerary payload returned via tool calling."""

    final_plan: List[TravelPlan] = Field(
        ...,
        description="Final structured micro-vacation itinerary as an ordered list.",
    )


@tool("submit_final_plan", args_schema=SubmitFinalPlanArgs)
def submit_final_plan(final_plan: List[TravelPlan]) -> Dict[str, Any]:
    """Submit the final structured itinerary once enough real-world information has been collected."""

    return {"status": "accepted", "items": len(final_plan)}


TOOL_REGISTRY = {
    "search_poi": search_poi,
    "plan_walking_route": plan_walking_route,
}


def _build_llm() -> ChatOpenAI:
    settings = get_settings()
    llm_kwargs: Dict[str, Any] = {
        "model": settings.llm_model,
        "api_key": settings.llm_api_key,
        "temperature": settings.llm_temperature,
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }
    if settings.llm_base_url:
        llm_kwargs["base_url"] = settings.llm_base_url

    return ChatOpenAI(**llm_kwargs)


@lru_cache(maxsize=1)
def get_bound_agent_model():
    """Return the tool-enabled chat model used by the graph's agent node."""

    llm = _build_llm()
    return llm.bind_tools([search_poi, plan_walking_route, submit_final_plan])


def _extract_submit_tool_call(state: AgentState) -> Optional[Dict[str, Any]]:
    messages = state.get("messages", [])
    if not messages:
        return None

    last_message = messages[-1]
    if not isinstance(last_message, AIMessage):
        return None

    tool_calls = getattr(last_message, "tool_calls", []) or []
    for tool_call in tool_calls:
        if tool_call.get("name") == "submit_final_plan":
            return tool_call
    return None


def agent_node(state: AgentState) -> Dict[str, Any]:
    """Run a single LLM reasoning step with tool access."""

    model = get_bound_agent_model()
    logger.info(
        "Agent node invoked with message_count=%s search_count=%s",
        len(state.get("messages", [])),
        state.get("search_count", 0),
    )
    response = model.invoke([SystemMessage(content=SYSTEM_PROMPT), *state.get("messages", [])])

    result: Dict[str, Any] = {"messages": [response]}
    tool_calls = getattr(response, "tool_calls", []) or []
    if tool_calls:
        logger.info(
            "Agent node produced tool_calls=%s",
            [
                {"name": tool_call.get("name"), "args": tool_call.get("args", {})}
                for tool_call in tool_calls
            ],
        )

        submit_calls = [call for call in tool_calls if call.get("name") == "submit_final_plan"]
        external_calls = [call for call in tool_calls if call.get("name") != "submit_final_plan"]
        if submit_calls and external_calls:
            raise ValueError(
                "LLM 在同一轮中同时调用了外部工具和 submit_final_plan。"
                "请让模型先完成工具调用，再单独提交最终方案。"
            )
        if submit_calls:
            payload = SubmitFinalPlanArgs.model_validate(submit_calls[0].get("args", {}))
            result["final_plan"] = payload.final_plan
    else:
        logger.info("Agent node produced a non-tool response.")

    return result


def execute_tools_node(state: AgentState) -> Dict[str, Any]:
    """Execute tool calls manually so we can enforce rate limits and custom guards."""

    messages = state.get("messages", [])
    if not messages or not isinstance(messages[-1], AIMessage):
        return {"messages": []}

    last_message = messages[-1]
    tool_calls = getattr(last_message, "tool_calls", []) or []
    current_search_count = state.get("search_count", 0)
    search_increment = 0
    tool_messages: List[ToolMessage] = []

    for index, tool_call in enumerate(tool_calls, start=1):
        tool_name = tool_call.get("name", "")
        tool_args = tool_call.get("args", {}) or {}
        tool_call_id = tool_call.get("id") or f"{tool_name}_{index}"

        logger.info(
            "Executing tool_call name=%s args=%s current_search_count=%s",
            tool_name,
            tool_args,
            current_search_count,
        )

        if tool_name == "submit_final_plan":
            continue

        if tool_name == "search_poi" and current_search_count >= SEARCH_LIMIT:
            content = (
                "Error: 搜索次数已达上限。请立刻根据现有信息组合行程，并调用 submit_final_plan！"
            )
        else:
            tool_impl = TOOL_REGISTRY.get(tool_name)
            if not tool_impl:
                content = f"Error: 未知工具 {tool_name}"
            else:
                try:
                    raw_result = tool_impl.invoke(tool_args)
                    content = raw_result if isinstance(raw_result, str) else str(raw_result)
                    if tool_name == "search_poi":
                        search_increment += 1
                        current_search_count += 1
                except Exception as exc:  # pragma: no cover
                    logger.exception("Tool execution failed name=%s args=%s", tool_name, tool_args)
                    content = f"Error: 工具 {tool_name} 执行失败：{exc}"

        tool_messages.append(
            ToolMessage(content=content, tool_call_id=tool_call_id, name=tool_name)
        )

    result: Dict[str, Any] = {"messages": tool_messages}
    if search_increment:
        result["search_count"] = search_increment
    return result


def route_after_agent(state: AgentState) -> Literal["tools", "__end__"]:
    """Route the graph based on whether the model requested tools or already submitted a final plan."""

    submit_call = _extract_submit_tool_call(state)
    if submit_call:
        return "__end__"

    messages = state.get("messages", [])
    if not messages:
        return "__end__"

    last_message = messages[-1]
    if isinstance(last_message, AIMessage) and (getattr(last_message, "tool_calls", []) or []):
        return "tools"

    return "__end__"
