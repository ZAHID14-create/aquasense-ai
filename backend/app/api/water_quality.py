"""Water quality dataset API routes."""

import math
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_data_manager
from app.schemas.common import PaginationMeta
from app.schemas.water_quality import (
    DistrictSummaryOut,
    ParameterMetadataOut,
    WaterQualityRecordsPage,
    WaterQualitySummaryResponse,
    WaterSourceDetailOut,
    WaterSourcesPage,
)
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager

router = APIRouter(prefix="/water-quality", tags=["Water Quality"])


@router.get("/map-sources")
def get_map_sources(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    """Return bulk map-ready sources with valid coordinates and all 4 category statuses."""
    return WaterQualityAssessmentEngine(manager).build_map_sources_payload()


@router.get("/summary", response_model=WaterQualitySummaryResponse)
def get_summary(manager: CentralDataManager = Depends(get_data_manager)) -> WaterQualitySummaryResponse:
    return WaterQualitySummaryResponse(**manager.get_water_quality_summary())


@router.get("/records", response_model=WaterQualityRecordsPage)
def list_records(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=50000),
    all: bool = Query(default=False),
    district: Optional[str] = Query(default=None),
    water_type: Optional[str] = Query(default=None),
    agency: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="row_index", pattern="^(row_index|district|station|water_type|measured_parameters_count)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    manager: CentralDataManager = Depends(get_data_manager),
) -> WaterQualityRecordsPage:
    snap = manager._require_wq()
    effective_page = 1 if all else page
    effective_page_size = max(1, len(snap.dataframe)) if all else page_size
    items, total = manager.query_water_quality_records(
        page=effective_page,
        page_size=effective_page_size,
        district=district,
        water_type=water_type,
        agency=agency,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    returned_page_size = max(1, total) if all else effective_page_size
    total_pages = 1 if all else (max(1, math.ceil(total / effective_page_size)) if total else 1)
    raw_cols = [c for c in snap.dataframe.columns if not c.startswith("_")]
    return WaterQualityRecordsPage(
        pagination=PaginationMeta(
            page=effective_page,
            page_size=returned_page_size,
            total_items=total,
            total_pages=total_pages,
        ),
        columns=raw_cols,
        items=items,
    )


@router.get("/sources", response_model=WaterSourcesPage)
def list_sources(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    district: Optional[str] = Query(default=None),
    water_type: Optional[str] = Query(default=None),
    agency: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort_by: str = Query(default="station", pattern="^(station|district|water_type|source_id|observation_count|measured_parameters_count)$"),
    sort_order: str = Query(default="asc", pattern="^(asc|desc)$"),
    manager: CentralDataManager = Depends(get_data_manager),
) -> WaterSourcesPage:
    items, total = manager.query_water_sources(
        page=page,
        page_size=page_size,
        district=district,
        water_type=water_type,
        agency=agency,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    return WaterSourcesPage(
        pagination=PaginationMeta(page=page, page_size=page_size, total_items=total, total_pages=total_pages),
        items=items,
    )


@router.get("/sources/{source_id}", response_model=WaterSourceDetailOut)
def get_source(source_id: str, manager: CentralDataManager = Depends(get_data_manager)) -> WaterSourceDetailOut:
    detail = manager.get_source_detail(source_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Water source not found.")
    return WaterSourceDetailOut(**detail)


@router.get("/districts", response_model=List[DistrictSummaryOut])
def list_districts(manager: CentralDataManager = Depends(get_data_manager)) -> List[DistrictSummaryOut]:
    return [DistrictSummaryOut(**d) for d in manager.get_districts_summary()]


@router.get("/parameters", response_model=List[ParameterMetadataOut])
def list_parameters(manager: CentralDataManager = Depends(get_data_manager)) -> List[ParameterMetadataOut]:
    return [ParameterMetadataOut(**p) for p in manager.get_water_quality_parameters()]
