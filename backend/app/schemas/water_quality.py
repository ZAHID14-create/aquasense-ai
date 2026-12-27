"""Pydantic schemas for water-quality endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.common import PaginationMeta


class WaterQualitySummaryResponse(BaseModel):
    selected_sheet: str
    available_sheets: List[str]
    total_rows: int
    total_columns: int
    total_unique_sources: int
    district_count: int
    water_type_counts: Dict[str, int]
    agency_counts: Dict[str, int]
    valid_coordinates_count: int
    missing_coordinates_count: int
    has_sampling_date_column: bool
    flagged_anomaly_rows: int
    dataset_version: int


class WaterQualityRecordOut(BaseModel):
    row_index: int
    source_id: str
    state: Optional[str] = None
    district: Optional[str] = None
    district_lgd_code: Optional[int] = None
    water_type: Optional[str] = None
    source_agency: Optional[str] = None
    station: Optional[str] = None
    river: Optional[str] = None
    local_river: Optional[str] = None
    tehsil: Optional[str] = None
    block: Optional[str] = None
    village: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    measured_parameters_count: int
    measurements: Dict[str, Optional[float]]
    raw_values: Dict[str, Any] = Field(default_factory=dict)
    anomaly_flags: List[Dict[str, Any]]


class WaterQualityRecordsPage(BaseModel):
    pagination: PaginationMeta
    columns: List[str] = Field(default_factory=list)
    items: List[WaterQualityRecordOut]


class WaterSourceOut(BaseModel):
    source_id: str
    station: str
    district: str
    district_lgd_code: Optional[int] = None
    water_type: str
    source_agency: str
    river: Optional[str] = None
    local_river: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    coordinate_valid: bool
    observation_count: int
    measured_parameters_count: int


class WaterSourcesPage(BaseModel):
    pagination: PaginationMeta
    items: List[WaterSourceOut]


class WaterSourceDetailOut(BaseModel):
    source: WaterSourceOut
    observations: List[WaterQualityRecordOut]
    sampling_date_available: bool


class DistrictSummaryOut(BaseModel):
    district: str
    district_lgd_code: Optional[int] = None
    total_records: int
    water_type_counts: Dict[str, int]
    agency_counts: Dict[str, int]


class ParameterMetadataOut(BaseModel):
    name: str
    unit: Optional[str] = None
    non_missing_count: int
    missing_count: int
    missing_pct: float
    min_value: Optional[float] = None
    median_value: Optional[float] = None
    max_value: Optional[float] = None
    zero_count: int
    negative_count: int
