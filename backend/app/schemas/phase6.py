"""Pydantic schemas for Phase 6 Purification Recommendations & Alternative Sources."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PurificationRecommendationRequest(BaseModel):
    water_use_category: str = Field(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    )
    scale: str = Field(default="community", pattern="^(community|household)$")


class AlternativeSourcesRequest(BaseModel):
    water_use_category: str = Field(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    )
    max_results: int = Field(default=10, ge=1, le=50)
