"""Shared Pydantic schemas for system status, pagination, and safe errors."""

from typing import Dict, Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    datasets_loaded: bool
    timestamp: str


class SystemStatusResponse(BaseModel):
    app_name: str
    app_version: str
    environment: str
    water_quality_loaded: bool
    purification_loaded: bool
    water_quality_version: Optional[int] = None
    purification_version: Optional[int] = None
    last_sync_at: Optional[str] = None
    water_types: Dict[str, int]
    total_sources: int
    total_purification_standards: int


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class ErrorResponse(BaseModel):
    error: str
    detail: str
