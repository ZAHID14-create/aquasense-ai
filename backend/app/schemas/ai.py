"""Pydantic schemas for the eight AI algorithms and model status."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SourceOrObservationRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    water_use_category: Optional[str] = None


class BayesianNetworkRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    evidence: Optional[Dict[str, str]] = None


class CBRRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    top_k: int = Field(default=5, ge=1, le=20)
    same_water_type_only: bool = True


class ConstraintSatisfactionRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    scale: str = Field(default="community", pattern="^(household|community)$")


class GeneticAlgorithmRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    stage_cost_table: Optional[Dict[str, float]] = None
    stage_efficiency_table: Optional[Dict[str, float]] = None
    population_size: int = Field(default=20, ge=10, le=100)
    generations: int = Field(default=25, ge=5, le=100)


class SupervisedMLRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    target: str = Field(default="water_type", pattern="^(water_type|chloride_high)$")
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    val_size: float = Field(default=0.15, ge=0.1, le=0.3)
    compute_shap: bool = True


class KMeansRequest(BaseModel):
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    water_type_filter: Optional[str] = Field(default="Groundwater")
    k_min: int = Field(default=2, ge=2, le=6)
    k_max: int = Field(default=6, ge=2, le=10)
    selected_k: Optional[int] = Field(default=None, ge=2, le=10)


class AIAlgorithmResponse(BaseModel):
    algorithm: str
    status: str  # "completed" | "unavailable" | "limited"
    model_version: str
    source_id: Optional[str] = None
    observation_id: Optional[int] = None
    result: Dict[str, Any]
    evidence_and_explanations: List[str]
    limitations_and_warnings: List[str]
