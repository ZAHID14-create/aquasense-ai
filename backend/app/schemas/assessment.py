"""Pydantic schemas for the four-category water-quality assessment engine."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ParameterEvaluationOut(BaseModel):
    parameter_column: str
    standard_parameter: str
    measured_value: Optional[float] = None
    unit: Optional[str] = None
    status: str  # "Meets configured criteria" | "Exceeds configured criteria" | "Missing measurement" | "Criteria not configured" | "Qualified / Requires basis"
    acceptable_limit: Optional[str] = None
    permissible_limit: Optional[str] = None
    within_acceptable: Optional[bool] = None
    within_permissible: Optional[bool] = None
    explanation: str
    reference_standard: Optional[str] = None


class CategoryAssessmentOut(BaseModel):
    category: str  # drinking_water | domestic_non_drinking | agricultural_irrigation | aquatic_life
    category_label: str
    assessment_status: str  # "Meets configured criteria" | "Exceeds configured criteria" | "Insufficient data" | "Criteria not configured"
    parameters_assessed: int
    applicable_parameters_total: int
    missing_measurements: int
    unconfigured_criteria: int
    coverage_pct: float
    exceeded_parameters: List[str]
    parameter_evaluations: List[ParameterEvaluationOut]
    triggered_rules: List[Dict[str, Any]]
    limitations_and_warnings: List[str]


class PurityAndImpurityOut(BaseModel):
    score_status: str  # "Computed" | "Insufficient Data"
    basis_category: str
    water_quality_score: Optional[float] = None
    purity_pct: Optional[float] = None
    impurity_pct: Optional[float] = None
    criteria_passed_pct: Optional[float] = None
    passed_count: int
    failed_count: int
    unassessed_count: int
    assessed_count: int
    critical_exceedance_capped: bool = False
    scoring_method_note: str
    criteria_pass_note: str


class MultiUseAssessmentResponse(BaseModel):
    source_id: str
    observation_id: Optional[int] = None
    station: Optional[str] = None
    district: Optional[str] = None
    water_type: Optional[str] = None
    source_agency: Optional[str] = None
    sampling_date_available: bool
    dataset_version: Optional[int] = None
    purity_and_impurity: Optional[PurityAndImpurityOut] = None
    regulatory_use_status: Optional[str] = None
    domestic_proxy_disclaimer: Optional[str] = None
    categories: Dict[str, CategoryAssessmentOut]
    disclaimer: str
