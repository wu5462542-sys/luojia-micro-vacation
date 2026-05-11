from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field

from src.luojia_micro_vacation.graph.workflow import app as graph_app
from src.luojia_micro_vacation.schemas import TravelPlan


logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    query: str = Field(..., description="User planning request.")
    preferences: List[str] = Field(
        default_factory=list,
        description="Structured preference tags selected in the frontend.",
    )
    excluded_poi_names: List[str] = Field(
        default_factory=list,
        description="POI names that should be avoided during regeneration.",
    )
    regenerate_index: int | None = Field(
        default=None,
        description="Zero-based stop index the user wants to replace.",
    )


def _coerce_travel_plan(item: Any) -> TravelPlan:
    if isinstance(item, TravelPlan):
        return item
    if isinstance(item, dict):
        return TravelPlan.model_validate(item)
    return TravelPlan.model_validate(item.model_dump())


def _normalize_text(value: str) -> str:
    return (value or "").strip()


def _normalize_text_list(values: List[str]) -> List[str]:
    normalized: List[str] = []
    for value in values:
        cleaned = _normalize_text(value)
        if cleaned and cleaned not in normalized:
            normalized.append(cleaned)
    return normalized


def _build_user_prompt(
    query: str,
    preferences: List[str],
    excluded_poi_names: List[str],
    regenerate_index: int | None,
) -> str:
    sections = [query]

    if preferences:
        sections.append(
            "Structured preferences: "
            + ", ".join(preferences)
            + ". Treat them as hard planning constraints whenever possible."
        )

    if regenerate_index is not None:
        sections.append(
            f"The user clicked 'replace this one' for stop #{regenerate_index + 1}. "
            "Regenerate the itinerary with a different option for that stop while keeping the rest of the route coherent."
        )

    if excluded_poi_names:
        sections.append(
            "Do not recommend these POIs again in this attempt: "
            + ", ".join(excluded_poi_names)
            + "."
        )
    sections.append(
        "You must still finish by calling submit_final_plan with a valid structured final plan."
    )

    return "\n\n".join(sections)


def _infer_category(plan: TravelPlan) -> str:
    haystack = f"{plan.place_name} {plan.stay_recommendation}".lower()

    if any(keyword in haystack for keyword in ["咖啡", "cafe", "coffee", "甜品"]):
        return "cafe"
    if any(
        keyword in haystack
        for keyword in ["餐", "菜", "火锅", "小吃", "饭店", "restaurant", "food"]
    ):
        return "food"
    if any(
        keyword in haystack
        for keyword in ["公园", "江滩", "景区", "博物馆", "美术馆", "展览", "绿道", "citywalk"]
    ):
        return "sightseeing"
    if any(keyword in haystack for keyword in ["书店", "自习", "看书", "学习"]):
        return "study"
    return "general"


def _transport_label(value: Any) -> str:
    raw = getattr(value, "value", str(value))
    labels = {
        "walk": "步行",
        "bike": "骑行",
        "bus": "公交",
        "subway": "地铁",
        "taxi": "打车",
        "mixed": "混合交通",
    }
    return labels.get(raw, raw)


def _transport_code(value: Any) -> str:
    return getattr(value, "value", str(value))


def _build_cards(final_plan: List[TravelPlan]) -> List[Dict[str, Any]]:
    cards: List[Dict[str, Any]] = []

    for index, stop in enumerate(final_plan):
        next_transit_label = None
        next_transit_code = None
        if index < len(final_plan) - 1:
            next_stop = final_plan[index + 1]
            next_transit_label = _transport_label(next_stop.transport_mode)
            next_transit_code = _transport_code(next_stop.transport_mode)

        cards.append(
            {
                "id": index + 1,
                "time": stop.time,
                "title": stop.place_name,
                "description": stop.stay_recommendation,
                "poiName": stop.place_name,
                "costPerPerson": stop.estimated_cost,
                "category": _infer_category(stop),
                "transportMode": _transport_label(stop.transport_mode),
                "transportModeCode": _transport_code(stop.transport_mode),
                "transitToNext": next_transit_label or "行程结束",
                "transitToNextCode": next_transit_code,
                "stayRecommendation": stop.stay_recommendation,
            }
        )

    return cards


app = FastAPI(
    title="Luojia Micro-Vacation API",
    description="FastAPI wrapper for the LangGraph-based WHU micro-vacation planner.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/api/plan")
def plan_trip(request: ChatRequest) -> Dict[str, Any]:
    query = _normalize_text(request.query)
    preferences = _normalize_text_list(request.preferences)
    excluded_poi_names = _normalize_text_list(request.excluded_poi_names)
    regenerate_index = request.regenerate_index

    if not query:
        raise HTTPException(status_code=400, detail="query 不能为空。")

    prompt = _build_user_prompt(
        query=query,
        preferences=preferences,
        excluded_poi_names=excluded_poi_names,
        regenerate_index=regenerate_index,
    )
    logger.info(
        "Received API planning request: query=%s preferences=%s excluded=%s regenerate_index=%s",
        query,
        preferences,
        excluded_poi_names,
        regenerate_index,
    )

    try:
        result_state = graph_app.invoke(
            {"messages": [("user", prompt)]},
            config={"recursion_limit": 15},
        )
    except GraphRecursionError as exc:
        logger.exception(
            "Graph recursion limit reached for query=%s preferences=%s excluded=%s regenerate_index=%s: %s",
            query,
            preferences,
            excluded_poi_names,
            regenerate_index,
            exc,
        )
        raise HTTPException(
            status_code=504,
            detail="规划超时：Agent 在限制步数内未完成收口，请缩短需求或补充更明确的约束。",
        ) from exc
    except Exception as exc:
        logger.exception(
            "Graph invocation failed for query=%s preferences=%s excluded=%s regenerate_index=%s: %s",
            query,
            preferences,
            excluded_poi_names,
            regenerate_index,
            exc,
        )
        raise HTTPException(
            status_code=500,
            detail="规划失败：后端调用 LangGraph 时出现异常，请检查终端日志。",
        ) from exc

    raw_final_plan = result_state.get("final_plan") or []
    normalized_final_plan = [_coerce_travel_plan(item) for item in raw_final_plan]

    if not normalized_final_plan:
        return {
            "success": False,
            "query": query,
            "preferences": preferences,
            "excludedPoiNames": excluded_poi_names,
            "message": "本次规划未生成结构化行程，请尝试补充预算、人数、交通偏好或目标场景。",
            "cards": [],
            "finalPlan": [],
        }

    cards = _build_cards(normalized_final_plan)
    logger.info("Returning API planning response with %s cards.", len(cards))

    return {
        "success": True,
        "query": query,
        "preferences": preferences,
        "excludedPoiNames": excluded_poi_names,
        "message": "规划完成",
        "cards": cards,
        "finalPlan": [
            item.model_dump(mode="json") for item in normalized_final_plan
        ],
    }
