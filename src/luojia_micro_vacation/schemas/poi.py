from typing import List, Optional

from pydantic import BaseModel, Field


class POIDetail(BaseModel):
    """Structured POI detail used across tools, ranking, and graph state."""

    name: str = Field(..., description="Merchant or place name.")
    longitude: float = Field(..., description="Longitude in GCJ-02 coordinates.")
    latitude: float = Field(..., description="Latitude in GCJ-02 coordinates.")
    price: Optional[float] = Field(
        default=None, description="Average spend per person if available."
    )
    address: str = Field(..., description="Formatted address of the POI.")
    review_tags: List[str] = Field(
        default_factory=list,
        description="Tags extracted from reviews or platform metadata.",
    )
