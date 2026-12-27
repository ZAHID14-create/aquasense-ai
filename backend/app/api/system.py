"""System health and status API routes."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Request

from app.api.deps import get_data_manager
from app.config.settings import get_settings
from app.schemas.common import HealthResponse, SystemStatusResponse
from app.services.data_manager import CentralDataManager

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
def health_check(request: Request) -> HealthResponse:
    """Basic liveness and dataset readiness check."""
    settings = get_settings()
    manager = getattr(request.app.state, "data_manager", None)
    ready = bool(manager and manager.is_ready)
    return HealthResponse(
        status="ok" if ready else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        datasets_loaded=ready,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(manager: CentralDataManager = Depends(get_data_manager)) -> SystemStatusResponse:
    """Detailed system and dataset readiness summary."""
    settings = get_settings()
    wq_summary = manager.get_water_quality_summary()
    pur_summary = manager.get_purification_summary()
    data_status = manager.get_data_status()
    return SystemStatusResponse(
        app_name=settings.app_name,
        app_version=settings.app_version,
        environment=settings.app_env,
        water_quality_loaded=True,
        purification_loaded=True,
        water_quality_version=wq_summary["dataset_version"],
        purification_version=pur_summary["dataset_version"],
        last_sync_at=data_status["last_sync_at"],
        water_types=wq_summary["water_type_counts"],
        total_sources=wq_summary["total_unique_sources"],
        total_purification_standards=pur_summary["total_records"],
    )
