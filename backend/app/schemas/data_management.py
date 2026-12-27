"""Pydantic schemas for centralized data management and synchronization."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class DatasetStatusItem(BaseModel):
    dataset_key: str
    dataset_name: str
    loaded: bool
    version: Optional[int] = None
    checksum_sha256: Optional[str] = None
    row_count: int
    column_count: int
    selected_sheet: Optional[str] = None
    available_sheets: Optional[List[str]] = None
    last_loaded_at: Optional[str] = None


class DataStatusResponse(BaseModel):
    last_sync_at: Optional[str] = None
    datasets: List[DatasetStatusItem]
    cache_generation: int


class DatasetVersionOut(BaseModel):
    dataset_key: str
    version: int
    checksum_sha256: str
    row_count: int
    column_count: int
    loaded_at: str
    status: str
    notes: str


class ValidationReportOut(BaseModel):
    generated_at: str
    water_quality_report: Dict[str, Any]
    purification_report: Dict[str, Any]
