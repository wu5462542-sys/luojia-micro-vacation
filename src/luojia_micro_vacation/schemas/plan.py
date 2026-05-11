from enum import Enum

from pydantic import BaseModel, Field


class TransportMode(str, Enum):
    WALK = "walk"
    BIKE = "bike"
    BUS = "bus"
    SUBWAY = "subway"
    TAXI = "taxi"
    MIXED = "mixed"


class TravelPlan(BaseModel):
    """Typed itinerary node for LangGraph state transitions."""

    time: str = Field(..., description="Planned time or time slot for this stop.")
    place_name: str = Field(..., description="Destination or venue name.")
    estimated_cost: str = Field(
        ..., description="预估人均花费，如 '约50元' 或 '免费'"
    )
    transport_mode: TransportMode = Field(
        ..., description="Transport mode used to reach this stop."
    )
    stay_recommendation: str = Field(
        ..., description="Suggested dwell time or activity guidance."
    )
