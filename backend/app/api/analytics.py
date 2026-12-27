"""Modular Data Science, EDA, Statistics, PCA, and Analytics API router (Phase 4)."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_data_manager, get_sync_coordinator
from app.services.analytics.correlation_pca_service import CorrelationPCAService
from app.services.analytics.data_quality_service import DataQualityService
from app.services.analytics.eda_service import EDAService
from app.services.analytics.outlier_ml_service import OutlierAndMLAnalyticsService
from app.services.analytics.public_insights_service import PublicAnalyticsInsightsService
from app.services.analytics.schema_service import SchemaDiscoveryService
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator

router = APIRouter(prefix="/analytics", tags=["Data Science & Analytics"])

TWELVE_STAGE_WORKFLOW = [
    {"stage": 1, "name": "Data collection and integration", "status": "implemented"},
    {"stage": 2, "name": "Data quality assessment", "status": "implemented"},
    {"stage": 3, "name": "Data cleaning (non-destructive)", "status": "implemented"},
    {"stage": 4, "name": "Data preprocessing", "status": "implemented"},
    {"stage": 5, "name": "Exploratory Data Analysis", "status": "implemented"},
    {"stage": 6, "name": "Descriptive statistics", "status": "implemented"},
    {"stage": 7, "name": "Correlation analysis", "status": "implemented"},
    {"stage": 8, "name": "Feature engineering", "status": "implemented"},
    {"stage": 9, "name": "Principal Component Analysis (PCA)", "status": "implemented"},
    {"stage": 10, "name": "Machine learning analysis", "status": "implemented"},
    {"stage": 11, "name": "Model evaluation & outlier diagnostics", "status": "implemented"},
    {"stage": 12, "name": "Interpretation and reporting", "status": "implemented"},
]


@router.get("/overview")
def get_analytics_overview(
    manager: CentralDataManager = Depends(get_data_manager),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    wq = manager.get_water_quality_summary()
    status = manager.get_data_status()
    schema = SchemaDiscoveryService(manager).discover_schema()
    val_rep = manager.get_validation_report().get("water_quality", {})
    snap = manager._require_wq()
    unique_stations = int(snap.dataframe["Station"].astype(str).str.strip().nunique()) if "Station" in snap.dataframe.columns else 0
    return {
        "dataset_version": wq["dataset_version"],
        "cache_generation": status["cache_generation"],
        "last_sync_at": status["last_sync_at"],
        "total_observations": wq["total_rows"],
        "total_columns": schema["total_columns"],
        "numeric_columns_count": schema["numeric_columns_count"],
        "categorical_columns_count": schema["categorical_columns_count"],
        "total_missing_cells": schema["total_missing_cells"],
        "duplicate_rows": val_rep.get("exact_duplicate_rows", 0),
        "unique_stations": unique_stations,
        "total_unique_sources": wq["total_unique_sources"],
        "represented_districts": wq["district_count"],
        "water_types": wq["water_type_counts"],
        "agencies": wq["agency_counts"],
        "has_sampling_date_column": wq["has_sampling_date_column"],
        "available_parameters": [c["column"] for c in schema["columns"] if c["eligible_for_statistics"]],
        "categorical_columns": schema["categorical_columns"],
        "workflow_stages": TWELVE_STAGE_WORKFLOW,
        "freshness": {
            "analytics_eda": coordinator.get_component_freshness("analytics_eda"),
            "analytics_pca_correlation": coordinator.get_component_freshness("analytics_pca_correlation"),
        },
    }


@router.get("/schema")
def get_analytics_schema(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return SchemaDiscoveryService(manager).discover_schema()


@router.get("/categorical-distribution")
def get_categorical_distribution(
    column: str = Query(...),
    top_n: int = Query(default=25, ge=1, le=100),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return SchemaDiscoveryService(manager).get_categorical_distribution(column=column, top_n=top_n)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/data-quality")
def get_data_quality(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return DataQualityService(manager).get_report()


@router.get("/district-distribution")
def get_district_distribution(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return EDAService(manager).get_district_distribution()


@router.get("/water-type-distribution")
def get_water_type_distribution(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return EDAService(manager).get_water_type_distribution()


@router.get("/agency-distribution")
def get_agency_distribution(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return EDAService(manager).get_agency_distribution()


@router.get("/parameter-statistics")
def get_parameter_statistics(
    district: Optional[str] = Query(default=None),
    water_type: Optional[str] = Query(default=None),
    agency: Optional[str] = Query(default=None),
    source_id: Optional[str] = Query(default=None),
    parameter: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return EDAService(manager).get_parameter_statistics(
        district=district,
        water_type=water_type,
        agency=agency,
        source_id=source_id,
        parameter=parameter,
    )


@router.get("/district-statistics")
def get_district_statistics(
    parameter: str = Query(default="Potential of Hydrogen (pH)"),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return EDAService(manager).get_district_statistics(parameter=parameter)


@router.get("/source-statistics")
def get_source_statistics(
    source_id: str = Query(...),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return EDAService(manager).get_source_statistics(source_id=source_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/distributions")
def get_distributions(
    parameter: str = Query(default="Potential of Hydrogen (pH)"),
    water_type: Optional[str] = Query(default=None),
    bins: int = Query(default=12, ge=4, le=40),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return EDAService(manager).get_distributions(parameter=parameter, water_type=water_type, bins=bins)


@router.get("/correlation")
def get_correlation(
    method: str = Query(default="spearman", pattern="^(pearson|spearman)$"),
    water_type: Optional[str] = Query(default=None),
    district: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return CorrelationPCAService(manager).get_correlation(method=method, water_type=water_type, district=district)


@router.get("/feature-engineering")
def get_feature_engineering(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return CorrelationPCAService(manager).get_feature_engineering_summary()


@router.get("/pca")
def get_pca(
    water_type: Optional[str] = Query(default="Groundwater"),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    return CorrelationPCAService(manager).get_pca(water_type=water_type)


@router.get("/clusters")
def get_clusters(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return OutlierAndMLAnalyticsService(manager).get_clusters_with_diagnostics()


@router.get("/model-evaluation")
def get_model_evaluation(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    return OutlierAndMLAnalyticsService(manager).get_model_evaluation()


@router.get("/outliers")
def get_outliers(
    parameter: Optional[str] = Query(default=None),
    method: str = Query(default="iqr", pattern="^(iqr|zscore)$"),
    limit: int = Query(default=50, ge=1, le=2500),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    try:
        return OutlierAndMLAnalyticsService(manager).get_outliers(parameter=parameter, method=method, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/water-use-summary")
def get_water_use_summary(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    """Summarize observation counts across the four independent water-use categories."""
    payload = WaterQualityAssessmentEngine(manager).build_map_sources_payload()
    categories = (
        ("drinking_water", "Drinking Water"),
        ("domestic_non_drinking", "Domestic Non-Drinking"),
        ("agricultural_irrigation", "Agricultural Irrigation"),
        ("aquatic_life", "Aquatic Life"),
    )
    statuses = [
        "Meets configured criteria",
        "Exceeds configured criteria",
        "Insufficient data",
        "Criteria not configured",
    ]
    summary = []
    for cat_key, cat_label in categories:
        counts = {s: 0 for s in statuses}
        for item in payload["items"]:
            st = item["category_statuses"].get(cat_key, "Criteria not configured")
            counts[st] = counts.get(st, 0) + 1
        summary.append({
            "category_key": cat_key,
            "category_label": cat_label,
            **counts,
        })
    return {
        "dataset_version": payload["dataset_version"],
        "total_observations": payload["total_observations"],
        "categories": summary,
    }


@router.get("/data-availability")
def get_data_availability(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    """Return available and missing observation counts and percentages for each measured parameter."""
    return PublicAnalyticsInsightsService(manager).get_data_availability()


@router.get("/water-quality-concerns")
def get_water_quality_concerns(
    category: str = Query(
        default="drinking_water",
        pattern="^(drinking_water|domestic_non_drinking|agricultural_irrigation|aquatic_life)$",
    ),
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    """Identify parameters most frequently exceeding configured criteria for a water-use category."""
    try:
        return PublicAnalyticsInsightsService(manager).get_water_quality_concerns(category=category)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/insights")
def get_key_insights(manager: CentralDataManager = Depends(get_data_manager)) -> Dict[str, Any]:
    """Return plain-language key insights dynamically computed from the active dataset."""
    return PublicAnalyticsInsightsService(manager).get_key_insights()
