from __future__ import annotations

import json
import logging
import math
from functools import lru_cache
from typing import Any, Dict, List, Literal, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from ..config import get_settings
from ..schemas import TravelPlan
from ..tools import (
    plan_cycling_route,
    plan_transit_route,
    plan_walking_route,
    search_poi,
)
from ..tools.amap_tools import _geocode_location, _haversine_km
from .state import AgentState


logger = logging.getLogger(__name__)

SEARCH_LIMIT = 3
WALK_SPEED_KMH = 4.5

SYSTEM_PROMPT = """
你是“珞珈微游”的核心规划 Agent，一位专业的武汉大学周边微度假规划师。

你的目标：
1. 把用户模糊的周末出行意图，转成真实、可执行、低幻觉的路线。
2. 严格依赖高德地图工具确认地点、距离、耗时和交通方式，不要臆造地点或路线。
3. 如果用户没有给出出发点，默认以“武汉大学”为地理基准，并在方案中体现这个假设。

你可以使用的真实工具：
- search_poi
- plan_walking_route
- plan_cycling_route
- plan_transit_route

必须遵守的规则：
1. search_poi 返回的是 JSON，其中每个 POI 都带 route_token。后续算路优先直接传 route_token。
2. 不要为同一个意图反复换同义词搜索。每个意图最多调用 1 次 search_poi。
3. 高德无法理解“安静”“适合情侣”等主观词。搜索关键词必须是标准商业品类词，如“咖啡馆”“湖北菜”“书店”“景点”。
4. route 工具的 origin / destination 只能传纯净地点名或 'lng,lat' 坐标，绝对不能传拼接长文本。
5. 交通选择规则：
   - 用户明确说“只步行 / 散步 / 走走”，优先步行
   - 用户明确说“骑车 / 骑行 / 自行车”，优先骑行
   - 用户明确说“公交 / 地铁 / 公共交通”，优先公交
   - 如果没有明确指定，20 分钟内可步行，20~40 分钟优先骑行，超过 40 分钟优先公交
6. 不要为同一路线无意义地把步行、骑行、公交都试一遍。先选主要交通方式，再调用对应工具。
7. 一旦有足够信息，必须调用 submit_final_plan 收口，不能直接输出自然语言结束。

输出要求：
- submit_final_plan.final_plan 必须是 TravelPlan 列表
- transport_mode 只能从 walk / bike / bus / subway / taxi / mixed 中选择
- stay_recommendation 需要写清楚为什么去、适合停留多久、以及该段交通的合理性
""".strip()


class SubmitFinalPlanArgs(BaseModel):
    final_plan: List[TravelPlan] = Field(
        ...,
        description="Final structured itinerary returned by the planning agent.",
    )


@tool("submit_final_plan", args_schema=SubmitFinalPlanArgs)
def submit_final_plan(final_plan: List[TravelPlan]) -> Dict[str, Any]:
    """Submit the final structured itinerary once enough real-world information has been collected."""

    return {"status": "accepted", "items": len(final_plan)}


TOOL_REGISTRY = {
    "search_poi": search_poi,
    "plan_walking_route": plan_walking_route,
    "plan_cycling_route": plan_cycling_route,
    "plan_transit_route": plan_transit_route,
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
    llm = _build_llm()
    return llm.bind_tools(
        [
            search_poi,
            plan_walking_route,
            plan_cycling_route,
            plan_transit_route,
            submit_final_plan,
        ]
    )


def _message_text(message: BaseMessage) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if text:
                    parts.append(str(text))
        return "\n".join(parts)
    return str(content)


def _combined_human_text(state: AgentState) -> str:
    texts: List[str] = []
    for message in state.get("messages", []):
        if isinstance(message, HumanMessage):
            texts.append(_message_text(message))
    return "\n".join(texts).lower()


def _infer_user_transport_preference(state: AgentState) -> Optional[str]:
    text = _combined_human_text(state)
    if not text:
        return None

    walk_keywords = ["只步行", "步行", "散步", "走走", "walk", "walking"]
    bike_keywords = ["骑车", "骑行", "自行车", "bike", "bicycle", "cycling"]
    transit_keywords = ["公交", "地铁", "公共交通", "bus", "subway", "transit"]

    if any(keyword in text for keyword in transit_keywords):
        return "transit"
    if any(keyword in text for keyword in bike_keywords):
        return "bike"
    if any(keyword in text for keyword in walk_keywords):
        return "walk"
    return None


def _estimate_route_distance_km(tool_args: Dict[str, Any]) -> Optional[float]:
    origin = tool_args.get("origin")
    destination = tool_args.get("destination")
    if not origin or not destination:
        return None

    try:
        origin_coords, _ = _geocode_location(str(origin))
        destination_coords, _ = _geocode_location(str(destination))
        origin_lng, origin_lat = [float(part) for part in origin_coords.split(",", 1)]
        destination_lng, destination_lat = [
            float(part) for part in destination_coords.split(",", 1)
        ]
        return _haversine_km(origin_lng, origin_lat, destination_lng, destination_lat)
    except Exception:
        logger.exception("Failed to estimate route distance for tool_args=%s", tool_args)
        return None


def _choose_route_tool_name(
    state: AgentState,
    requested_tool_name: str,
    tool_args: Dict[str, Any],
) -> str:
    route_tools = {
        "plan_walking_route",
        "plan_cycling_route",
        "plan_transit_route",
    }
    if requested_tool_name not in route_tools:
        return requested_tool_name

    explicit_preference = _infer_user_transport_preference(state)
    if explicit_preference == "walk":
        return "plan_walking_route"
    if explicit_preference == "bike":
        return "plan_cycling_route"
    if explicit_preference == "transit":
        return "plan_transit_route"

    distance_km = _estimate_route_distance_km(tool_args)
    if distance_km is None:
        return requested_tool_name

    estimated_walking_minutes = math.ceil(distance_km / WALK_SPEED_KMH * 60)
    logger.info(
        "Estimated route distance for requested tool=%s is %.2fkm (~%s walking mins)",
        requested_tool_name,
        distance_km,
        estimated_walking_minutes,
    )
    if estimated_walking_minutes <= 20:
        return "plan_walking_route"
    if estimated_walking_minutes <= 40:
        return "plan_cycling_route"
    return "plan_transit_route"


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
    model = get_bound_agent_model()
    logger.info(
        "Agent node invoked with message_count=%s search_count=%s",
        len(state.get("messages", [])),
        state.get("search_count", 0),
    )

    response = model.invoke(
        [SystemMessage(content=SYSTEM_PROMPT), *state.get("messages", [])]
    )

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

        submit_calls = [
            call for call in tool_calls if call.get("name") == "submit_final_plan"
        ]
        external_calls = [
            call for call in tool_calls if call.get("name") != "submit_final_plan"
        ]
        if submit_calls and external_calls:
            raise ValueError(
                "LLM 在同一轮中同时调用了外部工具和 submit_final_plan。请先完成工具调用，再单独提交最终方案。"
            )
        if submit_calls:
            payload = SubmitFinalPlanArgs.model_validate(submit_calls[0].get("args", {}))
            result["final_plan"] = payload.final_plan
    else:
        logger.info("Agent node produced a non-tool response.")

    return result


def execute_tools_node(state: AgentState) -> Dict[str, Any]:
    messages = state.get("messages", [])
    if not messages or not isinstance(messages[-1], AIMessage):
        return {"messages": []}

    last_message = messages[-1]
    tool_calls = getattr(last_message, "tool_calls", []) or []
    current_search_count = state.get("search_count", 0)
    search_increment = 0
    tool_messages: List[ToolMessage] = []

    for index, tool_call in enumerate(tool_calls, start=1):
        requested_tool_name = tool_call.get("name", "")
        tool_args = tool_call.get("args", {}) or {}
        tool_call_id = tool_call.get("id") or f"{requested_tool_name}_{index}"

        logger.info(
            "Executing tool_call name=%s args=%s current_search_count=%s",
            requested_tool_name,
            tool_args,
            current_search_count,
        )

        if requested_tool_name == "submit_final_plan":
            continue

        actual_tool_name = _choose_route_tool_name(state, requested_tool_name, tool_args)
        if actual_tool_name != requested_tool_name:
            logger.info(
                "Rerouting tool call from %s to %s based on transport rules",
                requested_tool_name,
                actual_tool_name,
            )

        if actual_tool_name == "search_poi" and current_search_count >= SEARCH_LIMIT:
            content = "Error: 搜索次数已达上限。请立刻根据现有信息组合行程，并调用 submit_final_plan！"
        else:
            tool_impl = TOOL_REGISTRY.get(actual_tool_name)
            if not tool_impl:
                content = f"Error: 未知工具 {actual_tool_name}"
            else:
                try:
                    raw_result = tool_impl.invoke(tool_args)
                    content = raw_result if isinstance(raw_result, str) else json.dumps(raw_result, ensure_ascii=False)
                    if actual_tool_name == "search_poi":
                        search_increment += 1
                        current_search_count += 1
                except Exception as exc:  # pragma: no cover
                    logger.exception(
                        "Tool execution failed name=%s args=%s",
                        actual_tool_name,
                        tool_args,
                    )
                    content = f"Error: 工具 {actual_tool_name} 执行失败：{exc}"

        tool_messages.append(
            ToolMessage(
                content=content,
                tool_call_id=tool_call_id,
                name=actual_tool_name,
            )
        )

    result: Dict[str, Any] = {"messages": tool_messages}
    if search_increment:
        result["search_count"] = search_increment
    return result


def route_after_agent(state: AgentState) -> Literal["tools", "__end__"]:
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
