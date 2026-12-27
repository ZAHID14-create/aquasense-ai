"""Data management, versioning, validation report, SSE events, and transactional editing routes."""

import base64
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.deps import get_data_manager, get_sqlite_store, get_sync_coordinator, require_roles
from app.config.settings import get_settings
from app.middleware.rate_limit import rate_limit
from app.repositories.sqlite_store import SQLiteStateStore
from app.schemas.data_management import DataStatusResponse, DatasetVersionOut, ValidationReportOut
from app.schemas.phase8 import (
    AddColumnRequest,
    AddPurificationRecordRequest,
    AddWaterQualityRecordRequest,
    BatchCommitRequest,
    ImportCommitRequest,
    UpdatePurificationRecordRequest,
    UpdateWaterQualityRecordRequest,
)
from app.services.data_editing_service import ConcurrencyConflictError, DataEditingService
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator

router = APIRouter(prefix="/data", tags=["Data Management"])
mgmt_router = APIRouter(prefix="/data-management", tags=["Transactional Dataset Editing"])


@router.get("/status", response_model=DataStatusResponse)
def get_data_status(manager: CentralDataManager = Depends(get_data_manager)) -> DataStatusResponse:
    return DataStatusResponse(**manager.get_data_status())


@router.get("/versions", response_model=List[DatasetVersionOut])
def get_data_versions(manager: CentralDataManager = Depends(get_data_manager)) -> List[DatasetVersionOut]:
    return [DatasetVersionOut(**v) for v in manager.get_version_history()]


@router.get("/validation-report", response_model=ValidationReportOut)
def get_validation_report(manager: CentralDataManager = Depends(get_data_manager)) -> ValidationReportOut:
    return ValidationReportOut(**manager.get_validation_report())


@router.get("/events")
async def stream_data_events(manager: CentralDataManager = Depends(get_data_manager)) -> StreamingResponse:
    """Server-Sent Events stream notifying clients when validated data changes."""
    return StreamingResponse(
        manager.event_bus.subscribe(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Water-Quality Transactional Editing ---

@mgmt_router.post("/water-quality/records")
async def add_wq_record(
    req: AddWaterQualityRecordRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_wq().version
    try:
        res = svc.add_water_quality_record(req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="water_quality",
            operation="add_record",
            affected_record_ids=[],
            affected_fields=list(req.measurements.keys()),
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="water_quality",
        operation="add_record",
        affected_record_ids=[str(res.get("record_id", res.get("source_id", "")))],
        affected_fields=list(req.measurements.keys()) + list(req.extra_fields.keys()) + ["District", "Water_Type", "Source_Agency", "Station", "Latitude", "Longitude"],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.patch("/water-quality/records/{record_id}")
async def update_wq_record(
    record_id: int,
    req: UpdateWaterQualityRecordRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_wq().version
    try:
        res = svc.update_water_quality_record(record_id, req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="water_quality",
            operation="edit_record",
            affected_record_ids=[str(record_id)],
            affected_fields=list(req.measurements.keys()),
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="water_quality",
        operation="edit_record",
        affected_record_ids=[str(record_id)],
        affected_fields=list(req.measurements.keys()) + (["Sampling_Date"] if req.sampling_date else []),
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.delete("/water-quality/records/{record_id}")
async def delete_wq_record(
    record_id: int,
    expected_version: int = Query(..., ge=1),
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_wq().version
    try:
        res = svc.delete_water_quality_record(record_id, expected_version=expected_version, user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="water_quality",
        operation="delete_record",
        affected_record_ids=[str(record_id)],
        affected_fields=["*"],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.post("/water-quality/columns")
async def add_wq_column(
    req: AddColumnRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_wq().version
    try:
        res = svc.add_dynamic_column("water_quality", req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="water_quality",
            operation="add_column",
            affected_record_ids=[],
            affected_fields=[req.column_name],
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="water_quality",
        operation="add_column",
        affected_record_ids=[],
        affected_fields=[req.column_name],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
        dynamic_column_meta=res.get("column"),
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.get("/water-quality/export", dependencies=[Depends(rate_limit("export_wq", max_requests=20, window_seconds=60))])
def export_wq(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    district: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Response:
    content, media_type, filename = DataEditingService(manager, store).export_dataset_bytes(
        "water_quality",
        fmt=format,
        district=district,
        search=search,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Purification Knowledge Transactional Editing ---

@mgmt_router.post("/purification/records")
async def add_pur_record(
    req: AddPurificationRecordRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_pur().version
    try:
        res = svc.add_purification_record(req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="purification_knowledge",
            operation="add_record",
            affected_record_ids=[],
            affected_fields=[req.parameter],
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="purification_knowledge",
        operation="add_record",
        affected_record_ids=[str(res.get("record_id", ""))],
        affected_fields=["Parameter", "Purification_Methods", "Purification_Substances"],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.patch("/purification/records/{record_id}")
async def update_pur_record(
    record_id: int,
    req: UpdatePurificationRecordRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_pur().version
    try:
        res = svc.update_purification_record(record_id, req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="purification_knowledge",
            operation="edit_record",
            affected_record_ids=[str(record_id)],
            affected_fields=list(req.updates.keys()),
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="purification_knowledge",
        operation="edit_record",
        affected_record_ids=[str(record_id)],
        affected_fields=list(req.updates.keys()),
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.delete("/purification/records/{record_id}")
async def delete_pur_record(
    record_id: int,
    expected_version: int = Query(..., ge=1),
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_pur().version
    try:
        res = svc.delete_purification_record(record_id, expected_version=expected_version, user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="purification_knowledge",
        operation="delete_record",
        affected_record_ids=[str(record_id)],
        affected_fields=["*"],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.post("/purification/columns")
async def add_pur_column(
    req: AddColumnRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    svc = DataEditingService(manager, store)
    cur_ver = manager._require_pur().version
    try:
        res = svc.add_dynamic_column("purification_knowledge", req.model_dump(), user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type="purification_knowledge",
            operation="add_column",
            affected_record_ids=[],
            affected_fields=[req.column_name],
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sync_res = await coordinator.on_dataset_committed(
        dataset_type="purification_knowledge",
        operation="add_column",
        affected_record_ids=[],
        affected_fields=[req.column_name],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
        dynamic_column_meta=res.get("column"),
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.patch("/columns/{dataset_key}/{column_name}")
async def update_column_metadata(
    dataset_key: str,
    column_name: str,
    updates: Dict[str, Any],
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    updated = store.update_dynamic_column_metadata(dataset_key, column_name, updates)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Dynamic column '{column_name}' not found for '{dataset_key}'.")
    cur_ver = int(manager._require_wq().version if dataset_key == "water_quality" else manager._require_pur().version)
    sync_res = await coordinator.on_dataset_committed(
        dataset_type=dataset_key,
        operation="update_column_metadata",
        affected_record_ids=[],
        affected_fields=[column_name],
        version_before=cur_ver,
        version_after=cur_ver,
        actor=user,
        dynamic_column_meta=updated,
    )
    return {"column": updated, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.get("/purification/export", dependencies=[Depends(rate_limit("export_pur", max_requests=20, window_seconds=60))])
def export_purification(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Response:
    content, media_type, filename = DataEditingService(manager, store).export_dataset_bytes("purification_knowledge", fmt=format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@mgmt_router.post("/{dataset_key}/batch-commit")
async def batch_commit_dataset(
    dataset_key: str,
    req: BatchCommitRequest,
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    if dataset_key not in {"water_quality", "purification_knowledge"}:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'.")
    svc = DataEditingService(manager, store)
    cur_ver = int(manager._require_wq().version if dataset_key == "water_quality" else manager._require_pur().version)
    is_admin = user.get("role") == "administrator"
    try:
        res = svc.batch_commit(dataset_key, req.model_dump(), user=user, is_admin=is_admin)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type=dataset_key,
            operation="batch_edit",
            affected_record_ids=[str(e.row_index) for e in req.cell_edits],
            affected_fields=list({e.column for e in req.cell_edits}),
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sync_res = await coordinator.on_dataset_committed(
        dataset_type=dataset_key,
        operation=res["operation"],
        affected_record_ids=res.get("affected_record_ids", []),
        affected_fields=res.get("affected_fields", []),
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.get("/{dataset_key}/columns/{column_name}/impact")
def check_column_impact(
    dataset_key: str,
    column_name: str,
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    if dataset_key not in {"water_quality", "purification_knowledge"}:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'.")
    try:
        return DataEditingService(manager, store).check_column_impact(dataset_key, column_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@mgmt_router.delete("/{dataset_key}/columns/{column_name}")
async def delete_dataset_column(
    dataset_key: str,
    column_name: str,
    expected_version: int = Query(..., ge=1),
    confirm: bool = Query(default=False),
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    if dataset_key not in {"water_quality", "purification_knowledge"}:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'.")
    svc = DataEditingService(manager, store)
    cur_ver = int(manager._require_wq().version if dataset_key == "water_quality" else manager._require_pur().version)
    try:
        res = svc.delete_column(dataset_key, column_name, expected_version=expected_version, confirm=confirm, user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sync_res = await coordinator.on_dataset_committed(
        dataset_type=dataset_key,
        operation="delete_column",
        affected_record_ids=[],
        affected_fields=[column_name],
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.post("/{dataset_key}/import/preview")
async def preview_xlsx_import(
    dataset_key: str,
    request: Request,
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    if dataset_key not in {"water_quality", "purification_knowledge"}:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'.")
    max_bytes = get_settings().max_upload_bytes
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > int(max_bytes * 1.4):
        raise HTTPException(status_code=413, detail="Uploaded workbook exceeds maximum allowed size.")
    ct = (request.headers.get("content-type") or "").lower()
    if ct.startswith("application/json"):
        body = await request.json()
        raw_b64 = body.get("content_base64") or ""
        if len(raw_b64) > int(max_bytes * 1.4):
            raise HTTPException(status_code=413, detail="Uploaded workbook exceeds maximum allowed size.")
        try:
            file_bytes = base64.b64decode(raw_b64)
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Invalid base64 workbook payload.") from exc
    else:
        file_bytes = await request.body()

    if len(file_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Uploaded workbook exceeds {max_bytes // (1024 * 1024)} MB limit.")
    if not file_bytes:
        raise HTTPException(status_code=422, detail="Empty workbook upload.")
    if not file_bytes.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=422, detail="Invalid XLSX file signature.")
    try:
        return DataEditingService(manager, store).preview_xlsx_import(dataset_key, file_bytes, user=user)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@mgmt_router.post("/{dataset_key}/import/commit")
async def commit_xlsx_import(
    dataset_key: str,
    req: ImportCommitRequest,
    user: Dict[str, Any] = Depends(require_roles("administrator")),
    manager: CentralDataManager = Depends(get_data_manager),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    coordinator: SynchronizationCoordinator = Depends(get_sync_coordinator),
) -> Dict[str, Any]:
    if dataset_key not in {"water_quality", "purification_knowledge"}:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_key}'.")
    svc = DataEditingService(manager, store)
    cur_ver = int(manager._require_wq().version if dataset_key == "water_quality" else manager._require_pur().version)
    try:
        res = svc.commit_xlsx_import(dataset_key, req.preview_token, expected_version=req.expected_version, user=user)
    except ConcurrencyConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        await coordinator.record_validation_failure(
            dataset_type=dataset_key,
            operation="import_xlsx_workbook",
            affected_record_ids=[],
            affected_fields=["*"],
            current_version=cur_ver,
            actor=user,
            error_message=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sync_res = await coordinator.on_dataset_committed(
        dataset_type=dataset_key,
        operation="import_xlsx_workbook",
        affected_record_ids=[],
        affected_fields=res.get("affected_fields", ["*"]),
        version_before=cur_ver,
        version_after=int(res["version"]),
        actor=user,
    )
    return {**res, "sync_event_id": sync_res["event"]["event_id"]}


@mgmt_router.get("/dynamic-columns")
def list_dynamic_columns(
    dataset_key: Optional[str] = Query(default=None),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    return store.list_dynamic_columns(dataset_key=dataset_key)


@mgmt_router.get("/audit-history")
def list_editor_audit_history(
    dataset: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    scoped_user_id = None if user["role"] == "administrator" else user["id"]
    return store.list_audit_logs(limit=limit, dataset=dataset, user_id=scoped_user_id)
