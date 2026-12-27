"""Synchronization status, history, dependency registry, job retry, and version API routes (Phase 9)."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import get_current_user, get_data_manager, get_sqlite_store, get_sync_coordinator, require_roles
from app.config.settings import get_settings
from app.repositories.sqlite_store import SQLiteStateStore
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator
from app.services.sync.dependency_registry import DEPENDENCY_REGISTRY

router = APIRouter(prefix="/sync", tags=["Synchronization"])


def require_staff_in_production(
    request: Request,
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Optional[Dict[str, Any]]:
    """Restrict internal sync telemetry to editors/admins in production while preserving local dev/tests."""
    if not get_settings().is_production:
        return None
    from app.api.deps import get_auth_service

    auth_svc = get_auth_service(request, store)
    user = get_current_user(
        request=request,
        authorization=request.headers.get("Authorization"),
        aquasense_access=request.cookies.get("aquasense_access"),
        aquasense_csrf=request.cookies.get("aquasense_csrf"),
        x_csrf_token=request.headers.get("X-CSRF-Token"),
        auth_svc=auth_svc,
    )
    if str(user.get("role") or "").strip().lower() not in {"authorized_editor", "administrator"}:
        raise HTTPException(status_code=403, detail="Forbidden: requires authorized_editor or administrator role.")
    return user


@router.get("/status")
def get_sync_status(
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    """Return read-only synchronization status, dataset versions, and component freshness."""
    return coordinator.get_status()


@router.get("/history", dependencies=[Depends(require_staff_in_production)])
def get_sync_history(
    limit: int = Query(default=50, ge=1, le=200),
    dataset_type: Optional[str] = Query(default=None),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    """Return synchronization event history."""
    return store.list_sync_events(limit=limit, dataset_type=dataset_type)


@router.get("/dependencies")
def get_sync_dependencies() -> Dict[str, Any]:
    """Return the dataset-to-component dependency registry."""
    return DEPENDENCY_REGISTRY


@router.get("/jobs", dependencies=[Depends(require_staff_in_production)])
def list_sync_jobs(
    limit: int = Query(default=100, ge=1, le=500),
    status: Optional[str] = Query(default=None),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    return store.list_sync_jobs(limit=limit, status=status)


@router.get("/jobs/{job_id}", dependencies=[Depends(require_staff_in_production)])
def get_sync_job(
    job_id: str,
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    job = store.get_sync_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Sync job '{job_id}' not found.")
    return job


@router.get("/dataset-versions")
def get_dataset_versions(
    manager: CentralDataManager = Depends(get_data_manager),
) -> Dict[str, Any]:
    status = manager.get_data_status()
    ds_map = {d["dataset_key"]: d for d in status.get("datasets", [])}
    return {
        "water_quality": ds_map.get("water_quality"),
        "purification_knowledge": ds_map.get("purification_knowledge"),
        "history": manager.get_version_history(),
    }


@router.get("/component-versions", dependencies=[Depends(require_staff_in_production)])
def get_component_versions(
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    states = store.list_component_sync_states()
    freshness = {c["component"]: coordinator.get_component_freshness(c["component"]) for c in states}
    return {
        "components": states,
        "freshness": freshness,
        "models": store.list_model_registry(),
    }


@router.get("/failures")
def list_sync_failures(
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    failed_jobs = store.list_sync_jobs(limit=100, status="failed")
    failed_events = [e for e in store.list_sync_events(limit=100) if e["sync_status"] in ("failed", "partial_failure")]
    return {"failed_jobs": failed_jobs, "failed_events": failed_events}


@router.post("/jobs/{job_id}/retry")
async def retry_sync_job(
    job_id: str,
    _admin: Dict[str, Any] = Depends(require_roles("administrator")),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    try:
        return await coordinator.retry_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/recompute/{component}")
async def recompute_component(
    component: str,
    _admin: Dict[str, Any] = Depends(require_roles("administrator")),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    try:
        return await coordinator.recompute_component(component)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
