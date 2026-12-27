"""Water-quality assessment API routes across the four independent categories."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_data_manager
from app.schemas.assessment import MultiUseAssessmentResponse
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES, WATER_USE_CATEGORIES
from app.services.data_manager import CentralDataManager

router = APIRouter(prefix="/assessment", tags=["Assessment Engine"])


@router.get("/categories")
def get_categories() -> Dict[str, Dict[str, str]]:
    """Return metadata for the four independent water-use categories."""
    return WATER_USE_CATEGORIES


@router.get("/standards")
def get_configured_standards(
    manager: CentralDataManager = Depends(get_data_manager),
) -> List[Dict[str, Any]]:
    """Return verified structured criteria mapped from the active purification CSV."""
    pur_df = manager._require_pur().dataframe
    dom_proxy = (
        "Domestic_Use_Criteria_Source" in pur_df.columns
        and pur_df["Domestic_Use_Criteria_Source"].astype(str).str.lower().str.contains("irrigation_limit_or_guidance|proxy", na=False).any()
    )
    return [
        {
            "dataset_column": r.dataset_column,
            "csv_parameter": r.csv_parameter,
            "unit": r.unit,
            "drinking_acceptable": r.dw_acceptable_text,
            "drinking_permissible": r.dw_permissible_text,
            "drinking_qualified": r.dw_qualified,
            "domestic_non_drinking": (
                f"{r.irr_text} (Project-configured irrigation proxy; not an official domestic standard)"
                if dom_proxy and r.irr_text
                else "Criteria not configured"
            ),
            "irrigation_guidance": r.irr_text,
            "aquatic_life_criteria": r.aq_text,
        }
        for r in VERIFIED_CRITERIA_RULES
    ]


@router.post("/source/{source_id}", response_model=MultiUseAssessmentResponse)
def assess_source_post(
    source_id: str,
    category: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> MultiUseAssessmentResponse:
    engine = WaterQualityAssessmentEngine(manager)
    try:
        res = engine.assess(source_id=source_id, category_filter=category)
        res.setdefault("dataset_version", manager._require_wq().version)
        return MultiUseAssessmentResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/source/{source_id}", response_model=MultiUseAssessmentResponse)
def assess_source_get(
    source_id: str,
    category: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> MultiUseAssessmentResponse:
    engine = WaterQualityAssessmentEngine(manager)
    try:
        res = engine.assess(source_id=source_id, category_filter=category)
        res.setdefault("dataset_version", manager._require_wq().version)
        return MultiUseAssessmentResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/observation/{observation_id}", response_model=MultiUseAssessmentResponse)
def assess_observation_post(
    observation_id: int,
    category: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> MultiUseAssessmentResponse:
    engine = WaterQualityAssessmentEngine(manager)
    try:
        res = engine.assess(observation_id=observation_id, category_filter=category)
        res.setdefault("dataset_version", manager._require_wq().version)
        return MultiUseAssessmentResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
