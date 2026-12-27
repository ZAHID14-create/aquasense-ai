"""Administrator-only Audit Logs, Backups, and Dataset Restoration API routes."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import get_data_manager, get_sqlite_store, get_sync_coordinator, require_roles
from app.repositories.sqlite_store import SQLiteStateStore
from app.schemas.phase8 import CreateBackupRequest
from app.services.data_editing_service import DataEditingService
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator

router = APIRouter(prefix="/admin", tags=["Administrator Controls"])


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    dataset: Optional[str] = Query(default=None),
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    return store.list_audit_logs(limit=limit, dataset=dataset)


@router.get("/backups")
def list_backups(
    dataset_key: Optional[str] = Query(default=None),
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    return store.list_backups(dataset_key=dataset_key)


@router.post("/backups")
def create_backup(
    req: CreateBackupRequest,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    b = svc.create_backup_snapshot(req.dataset_key, created_by=admin["username"], notes=req.notes)
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="manual_backup",
        dataset=req.dataset_key,
        record_id=b["version_id"],
        result="success",
    )
    return b


@router.post("/restore/{version_id}")
async def restore_version(
    version_id: str,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    try:
        res = svc.restore_backup_version(version_id, user=admin)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    sync_res = await coordinator.on_dataset_committed(
        dataset_type=res["dataset_key"],
        operation="restore_dataset",
        affected_record_ids=[version_id],
        affected_fields=["*"],
        version_before=int(res["new_version"]) - 1,
        version_after=int(res["new_version"]),
        actor=admin,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}
