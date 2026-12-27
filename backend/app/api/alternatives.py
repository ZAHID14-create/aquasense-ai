"""Same-district alternative water-source discovery & comparison API routes (Phase 6)."""

from typing import Any, Dict
from fastapi import APIRouter, Body, Depends, HTTPException, Query

from app.api.deps import get_data_manager
from app.schemas.phase6 import AlternativeSourcesRequest
from app.services.alternatives.alternative_service import AlternativeSourceService
from app.services.assessment.standards_registry import WATER_USE_CATEGORIES
from app.services.data_manager import CentralDataManager

router = APIRouter(prefix="/alternatives", tags=["Alternative Sources"])


@router.get("/categories")
def get_alternative_categories() -> Dict[str, Dict[str, str]]:
    """Return the four independent water-use categories."""
    return WATER_USE_CATEGORIES


@router.post("/source/{source_id}")
def discover_alternatives(
    source_id: str,
    req: AlternativeSourcesRequest = Body(default_factory=AlternativeSourcesRequest),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return AlternativeSourceService(manager).find_alternatives(
            source_id=source_id,
            water_use_category=req.water_use_category,
            max_results=req.max_results,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/source/{source_id}/map")
def get_alternatives_map_data(
    source_id: str,
    water_use_category: str = Query(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    ),
    max_results: int = Query(default=10, ge=1, le=50),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        res = AlternativeSourceService(manager).find_alternatives(
            source_id=source_id,
            water_use_category=water_use_category,
            max_results=max_results,
        )
        return {
            "water_quality_dataset_version": res["water_quality_dataset_version"],
            "water_use_category": water_use_category,
            "district": res.get("district"),
            "district_boundary_available": res.get("district_boundary_available", False),
            "selected_source": res["selected_source"],
            "alternative_markers": res["ranked_alternatives"],
            "message": res["message"],
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/source/{source_id}/comparison")
def get_alternatives_comparison(
    source_id: str,
    water_use_category: str = Query(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    ),
    max_results: int = Query(default=5, ge=1, le=20),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        res = AlternativeSourceService(manager).find_alternatives(
            source_id=source_id,
            water_use_category=water_use_category,
            max_results=max_results,
        )
        return {
            "water_quality_dataset_version": res["water_quality_dataset_version"],
            "water_use_category": water_use_category,
            "selected_source": res["selected_source"],
            "candidates": res["ranked_alternatives"],
            "message": res["message"],
            "ranking_explanation": res.get("ranking_explanation"),
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
