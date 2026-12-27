"""Pydantic schemas for purification knowledge endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.common import PaginationMeta


class PurificationRecordOut(BaseModel):
    row_index: int = 0
    parameter: str
    unit_or_reporting_basis: str
    parameter_role: str
    drinking_water_limit: str
    domestic_use_limit: str
    irrigation_limit_or_guidance: str
    aquatic_life_limit_or_guidance: str
    purification_substances: str
    purification_methods: str
    treatment_conditions: str
    treatment_notes_and_limitations: str
    reference_standard: str
    validation_status: str
    applicable_sampling_point: str
    raw_values: Dict[str, Any] = Field(default_factory=dict)


class PurificationRecordsPage(BaseModel):
    pagination: PaginationMeta
    columns: List[str] = Field(default_factory=list)
    items: List[PurificationRecordOut]


class PurificationParameterOut(BaseModel):
    parameter: str
    unit_or_reporting_basis: str
    parameter_role: str
    has_drinking_limit: bool
    has_domestic_limit: bool
    has_irrigation_guidance: bool
    has_aquatic_life_guidance: bool
    validation_status: str


class PurificationSummaryResponse(BaseModel):
    total_records: int
    total_columns: int
    missing_cells: int
    exact_duplicate_rows: int
    drinking_criteria_count: int
    domestic_criteria_count: int
    domestic_display_policy: str
    irrigation_guidance_count: int
    aquatic_life_criteria_count: int
    parameter_roles: Dict[str, int]
    dataset_version: int
