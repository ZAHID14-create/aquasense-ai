"""Purification knowledge dataset API routes."""

import math
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.api.deps import get_data_manager
from app.schemas.common import PaginationMeta
from app.schemas.phase6 import PurificationRecommendationRequest
from app.schemas.purification import (
    PurificationParameterOut,
    PurificationRecordsPage,
    PurificationSummaryResponse,
)
from app.services.data_manager import CentralDataManager
from app.services.purification.recommendation_service import PurificationRecommendationService

router = APIRouter(prefix="/purification", tags=["Purification Knowledge"])


@router.get("/methods")
def list_purification_methods(
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    """Return purification methods and substances catalog from the audited CSV."""
    return PurificationRecommendationService(manager).list_methods_catalog()


@router.post("/recommendations/source/{source_id}")
def recommend_for_source(
    source_id: str,
    req: PurificationRecommendationRequest = Body(default_factory=PurificationRecommendationRequest),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return PurificationRecommendationService(manager).recommend(
            source_id=source_id,
            water_use_category=req.water_use_category,
            scale=req.scale,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/recommendations/observation/{observation_id}")
def recommend_for_observation(
    observation_id: int,
    req: PurificationRecommendationRequest = Body(default_factory=PurificationRecommendationRequest),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return PurificationRecommendationService(manager).recommend(
            observation_id=observation_id,
            water_use_category=req.water_use_category,
            scale=req.scale,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/recommendations/{recommendation_id}")
def get_recommendation_by_id(
    recommendation_id: str,
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    rec = PurificationRecommendationService(manager).get_cached_recommendation(recommendation_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Recommendation not found or invalidated by dataset update.")
    return rec


@router.get("/records", response_model=PurificationRecordsPage)
def list_purification_records(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=50000),
    all: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> PurificationRecordsPage:
    snap = manager._require_pur()
    effective_page = 1 if all else page
    effective_page_size = max(1, len(snap.dataframe)) if all else page_size
    items, total = manager.query_purification_records(
        page=effective_page,
        page_size=effective_page_size,
        search=search,
        role=role,
    )
    returned_page_size = max(1, total) if all else effective_page_size
    total_pages = 1 if all else (max(1, math.ceil(total / effective_page_size)) if total else 1)
    raw_cols = [str(c) for c in snap.dataframe.columns if not str(c).startswith("_")]
    return PurificationRecordsPage(
        pagination=PaginationMeta(
            page=effective_page,
            page_size=returned_page_size,
            total_items=total,
            total_pages=total_pages,
        ),
        columns=raw_cols,
        items=items,
    )


@router.get("/parameters", response_model=List[PurificationParameterOut])
def list_purification_parameters(
    manager: CentralDataManager = Depends(get_data_manager),
) -> List[PurificationParameterOut]:
    return [PurificationParameterOut(**p) for p in manager.get_purification_parameters()]


@router.get("/summary", response_model=PurificationSummaryResponse)
def get_purification_summary(
    manager: CentralDataManager = Depends(get_data_manager),
) -> PurificationSummaryResponse:
    return PurificationSummaryResponse(**manager.get_purification_summary())
