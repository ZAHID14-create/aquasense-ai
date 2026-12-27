"""Transactional dataset editing, validation, optimistic concurrency, XLSX import/export, and backup restoration."""

import hashlib
import io
import os
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
import pandas as pd

from app.models.domain import DatasetVersionRecord, PurificationSnapshot, WaterQualitySnapshot
from app.repositories.sqlite_store import SQLiteStateStore
from app.services.ai.bayesian_network import BayesianNetworkService
from app.services.ai.case_based_reasoning import CaseBasedReasoningService
from app.services.ai.ml_common import CORE_PHYSICOCHEMICAL_FEATURES
from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES
from app.services.data_manager import CentralDataManager
from app.utils.logging_config import get_logger
from app.utils.source_identity import build_composite_source_id
from app.utils.validators import (
    METADATA_COLUMNS,
    REQUIRED_PUR_COLUMNS,
    REQUIRED_WQ_COLUMNS,
    detect_row_anomalies,
    has_formula_injection,
    is_missing_value,
    sanitize_spreadsheet_export_value,
    to_clean_float,
    validate_coordinates,
    validate_date_value,
    validate_pur_cell_value,
    validate_wq_cell_value,
)


class ConcurrencyConflictError(Exception):
    """Raised when expected_version does not match active dataset version."""


logger = get_logger("data_editing")


_PREVIEW_LOCK = threading.RLock()
_IMPORT_PREVIEWS: Dict[str, Dict[str, Any]] = {}
_PREVIEW_TTL_SECONDS = 900.0
_PREVIEW_MAX_ENTRIES = 5
_MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024


def _prune_import_previews_unlocked() -> None:
    now = time.monotonic()
    expired = [k for k, v in _IMPORT_PREVIEWS.items() if now - float(v.get("_created_at", 0.0)) > _PREVIEW_TTL_SECONDS]
    for k in expired:
        _IMPORT_PREVIEWS.pop(k, None)
    while len(_IMPORT_PREVIEWS) >= _PREVIEW_MAX_ENTRIES:
        oldest = next(iter(_IMPORT_PREVIEWS))
        _IMPORT_PREVIEWS.pop(oldest, None)


def _validate_xlsx_zip_safety(file_bytes: bytes) -> None:
    if not file_bytes.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid XLSX archive signature.")
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > _MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ValueError("XLSX archive expands beyond safe memory limits.")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Corrupted XLSX archive: {exc}") from exc


def _protect_core_wq_columns() -> set[str]:
    return set(REQUIRED_WQ_COLUMNS) | {"State", "State LGD Code", "District LGD Code"}


def _protect_core_pur_columns() -> set[str]:
    return set(REQUIRED_PUR_COLUMNS)


class DataEditingService:
    """Provides ACID-like transactional editing without modifying original supplied datasets."""

    def __init__(self, data_manager: CentralDataManager, store: SQLiteStateStore) -> None:
        self.data_manager = data_manager
        self.store = store
        self.backup_dir = data_manager.settings.backup_dir_path
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.working_dir = data_manager.settings.working_dir_path
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.file_storage = getattr(data_manager, "file_storage", None)
        if self.file_storage is None:
            from app.repositories.file_storage import create_file_storage

            self.file_storage = create_file_storage(data_manager.settings)

    @staticmethod
    def _df_to_csv_bytes(df: pd.DataFrame) -> bytes:
        return df.to_csv(index=False).encode("utf-8-sig")

    @staticmethod
    def _bytes_sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def _prune_old_backups(self, dataset_key: str) -> None:
        max_keep = max(0, int(getattr(self.data_manager.settings, "backup_retention_max", 20)))
        if max_keep == 0:
            return
        backups = self.store.list_backups(dataset_key=dataset_key)
        for old in backups[max_keep:]:
            try:
                # Only remove DB metadata after Storage delete succeeds or confirms object missing (404 -> False).
                self.file_storage.delete_backup_file(dataset_key, old["file_name"])
            except Exception as exc:
                logger.warning(
                    "Backup pruning deferred for '%s' (%s): storage deletion failed: %s",
                    old["version_id"],
                    old["file_name"],
                    exc,
                )
                continue
            if hasattr(self.store, "delete_backup_record"):
                self.store.delete_backup_record(old["version_id"])

    def _read_existing_working_bytes(self, file_name: str) -> Optional[bytes]:
        try:
            existing_path = self.file_storage.ensure_working_file(file_name)
            if existing_path is not None and existing_path.exists():
                return existing_path.read_bytes()
        except Exception as exc:
            logger.warning("Could not snapshot existing working file '%s' before overwrite: %s", file_name, exc)
        return None

    def _compensate_working_file(self, file_name: str, previous_bytes: Optional[bytes]) -> None:
        try:
            if previous_bytes is not None:
                self.file_storage.save_working_bytes(file_name, previous_bytes)
            elif hasattr(self.file_storage, "delete_working_file"):
                self.file_storage.delete_working_file(file_name)
        except Exception as comp_exc:
            logger.error(
                "Compensating rollback failed for working file '%s': %s",
                file_name,
                comp_exc,
            )

    @staticmethod
    def _file_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def _atomic_write_csv(df: pd.DataFrame, target_path: Path) -> None:
        tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
        df.to_csv(tmp_path, index=False, encoding="utf-8-sig")
        os.replace(tmp_path, target_path)

    def _wq_bounds(self) -> Dict[str, float]:
        s = self.data_manager.settings
        return {
            "lat_min": s.karnataka_lat_min,
            "lat_max": s.karnataka_lat_max,
            "lon_min": s.karnataka_lon_min,
            "lon_max": s.karnataka_lon_max,
        }

    def _dynamic_col_lookup(self, dataset_key: str) -> Dict[str, Dict[str, Any]]:
        return {str(c["column_name"]): c for c in self.store.list_dynamic_columns(dataset_key)}

    def create_backup_snapshot(self, dataset_key: str, created_by: str, notes: str = "") -> Dict[str, Any]:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        uid = uuid.uuid4().hex[:6]
        if dataset_key == "water_quality":
            snap = self.data_manager._require_wq()
            raw_cols = [c for c in snap.dataframe.columns if not c.startswith("_")]
            raw_df = snap.dataframe[raw_cols]
            fname = f"wq_v{snap.version}_{ts}_{uid}.csv"
            csv_bytes = self._df_to_csv_bytes(raw_df)
            self.file_storage.save_backup_bytes("water_quality", fname, csv_bytes)
            ver_id = f"WQ-v{snap.version}-{ts}-{uid}"
            try:
                rec = self.store.record_backup(
                    version_id=ver_id,
                    dataset_key="water_quality",
                    version_number=snap.version,
                    file_name=fname,
                    checksum_sha256=self._bytes_sha256(csv_bytes),
                    row_count=int(len(raw_df)),
                    column_count=int(len(raw_cols)),
                    created_by=created_by,
                    notes=notes,
                )
            except Exception:
                try:
                    self.file_storage.delete_backup_file("water_quality", fname)
                except Exception as comp_exc:
                    logger.error("Failed cleaning up orphaned backup '%s': %s", fname, comp_exc)
                raise
            self._prune_old_backups("water_quality")
            return rec
        elif dataset_key == "purification_knowledge":
            snap = self.data_manager._require_pur()
            fname = f"pur_v{snap.version}_{ts}_{uid}.csv"
            csv_bytes = self._df_to_csv_bytes(snap.dataframe)
            self.file_storage.save_backup_bytes("purification_knowledge", fname, csv_bytes)
            ver_id = f"PUR-v{snap.version}-{ts}-{uid}"
            try:
                rec = self.store.record_backup(
                    version_id=ver_id,
                    dataset_key="purification_knowledge",
                    version_number=snap.version,
                    file_name=fname,
                    checksum_sha256=self._bytes_sha256(csv_bytes),
                    row_count=int(len(snap.dataframe)),
                    column_count=int(len(snap.dataframe.columns)),
                    created_by=created_by,
                    notes=notes,
                )
            except Exception:
                try:
                    self.file_storage.delete_backup_file("purification_knowledge", fname)
                except Exception as comp_exc:
                    logger.error("Failed cleaning up orphaned backup '%s': %s", fname, comp_exc)
                raise
            self._prune_old_backups("purification_knowledge")
            return rec
        raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

    def _publish_wq_dataframe(
        self,
        new_raw_df: pd.DataFrame,
        param_cols: List[str],
        meta_cols: List[str],
        user: Dict[str, Any],
        operation: str,
        record_id: str,
        changed_fields: List[str],
        prev_vals: Dict[str, Any],
        new_vals: Dict[str, Any],
    ) -> int:
        snap = self.data_manager._require_wq()
        old_ver = snap.version
        df = new_raw_df.copy().reset_index(drop=True)
        for col in param_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        sids, c_ok_list, c_err_list, m_cnts, anom_lists = [], [], [], [], []
        bounds = self._wq_bounds()
        for rec in df.to_dict(orient="records"):
            sids.append(
                build_composite_source_id(
                    rec.get("District LGD Code"),
                    rec.get("District"),
                    rec.get("Water_Type"),
                    rec.get("Source_Agency"),
                    rec.get("Station"),
                    rec.get("Latitude"),
                    rec.get("Longitude"),
                )
            )
            ok, err = validate_coordinates(rec.get("Latitude"), rec.get("Longitude"), **bounds)
            c_ok_list.append(ok)
            c_err_list.append(err)
            m_cnts.append(sum(1 for p in param_cols if p in df.columns and not is_missing_value(rec.get(p))))
            anom_lists.append(detect_row_anomalies(rec))

        df["_row_index"] = df.index.astype(int)
        df["_source_id"] = sids
        df["_coord_valid"] = c_ok_list
        df["_coord_issue"] = c_err_list
        df["_measured_param_count"] = m_cnts
        df["_anomaly_flags"] = anom_lists

        report = self.data_manager._validator.validate_water_quality(
            df=df,
            available_sheets=snap.available_sheets,
            selected_sheet=snap.selected_sheet,
            parameter_cols=param_cols,
        )
        if not report["passed"]:
            raise ValueError("Validation failed for modified water-quality dataset; changes rolled back.")

        self.create_backup_snapshot("water_quality", created_by=user["username"], notes=f"Pre-{operation} backup")

        raw_only_df = df[[c for c in df.columns if not str(c).startswith("_")]]
        wq_bytes = self._df_to_csv_bytes(raw_only_df)
        working_name = "water_quality_working.csv"
        prev_working_bytes = self._read_existing_working_bytes(working_name)
        prev_state = self.store.get_dataset_state("water_quality")
        self.file_storage.save_working_bytes(working_name, wq_bytes)
        checksum = self._bytes_sha256(wq_bytes)
        next_ver = old_ver + 1
        now = datetime.now(timezone.utc)
        source_checksum = (
            str(prev_state["source_checksum_sha256"])
            if prev_state and prev_state.get("source_checksum_sha256")
            else (
                self._file_sha256(self.data_manager.settings.water_quality_path)
                if self.data_manager.settings.water_quality_path.exists()
                else checksum
            )
        )

        # Persist DB state & audit log BEFORE mutating in-memory snapshots; compensate Storage on failure.
        try:
            self.store.upsert_dataset_state(
                dataset_key="water_quality",
                version=next_ver,
                checksum_sha256=checksum,
                source_checksum_sha256=source_checksum,
                working_file_name=working_name,
                row_count=report["row_count"],
                column_count=report["column_count"],
                notes=f"{operation} by {user['username']}",
            )
            self.store.append_audit_log(
                user_id=user["id"],
                username=user["username"],
                user_role=user["role"],
                operation=operation,
                dataset="water_quality",
                record_id=record_id,
                changed_fields=changed_fields,
                previous_values=prev_vals,
                new_values=new_vals,
                version_before=old_ver,
                version_after=next_ver,
                result="success",
            )
        except Exception:
            self._compensate_working_file(working_name, prev_working_bytes)
            if prev_state is not None:
                try:
                    self.store.upsert_dataset_state(
                        dataset_key="water_quality",
                        version=int(prev_state["version"]),
                        checksum_sha256=str(prev_state["checksum_sha256"]),
                        source_checksum_sha256=str(prev_state["source_checksum_sha256"]),
                        working_file_name=prev_state.get("working_file_name"),
                        row_count=int(prev_state["row_count"]),
                        column_count=int(prev_state["column_count"]),
                        notes=str(prev_state.get("notes") or ""),
                    )
                except Exception as db_comp_exc:
                    logger.error("Failed restoring previous dataset_state for water_quality: %s", db_comp_exc)
            raise

        for rec in self.data_manager._version_history:
            if rec.dataset_key == "water_quality" and rec.status == "active":
                rec.status = "superseded"

        self.data_manager._wq_snapshot = WaterQualitySnapshot(
            dataframe=df,
            available_sheets=snap.available_sheets,
            selected_sheet=snap.selected_sheet,
            checksum_sha256=checksum,
            version=next_ver,
            loaded_at=now,
            parameter_columns=param_cols,
            metadata_columns=meta_cols,
            validation_report=report,
        )
        self.data_manager._version_history.append(
            DatasetVersionRecord(
                dataset_key="water_quality",
                version=next_ver,
                checksum_sha256=checksum,
                row_count=report["row_count"],
                column_count=report["column_count"],
                loaded_at=now,
                status="active",
                notes=f"{operation} by {user['username']}",
            )
        )
        self.data_manager._last_sync_at = now
        self.data_manager.invalidate_caches()
        return next_ver

    def _publish_pur_dataframe(
        self,
        new_df: pd.DataFrame,
        user: Dict[str, Any],
        operation: str,
        record_id: str,
        changed_fields: List[str],
        prev_vals: Dict[str, Any],
        new_vals: Dict[str, Any],
    ) -> int:
        snap = self.data_manager._require_pur()
        old_ver = snap.version
        clean_df = new_df.reset_index(drop=True)
        report = self.data_manager._validator.validate_purification(clean_df)
        if not report["passed"]:
            raise ValueError("Validation failed for purification dataset; changes rolled back.")

        self.create_backup_snapshot("purification_knowledge", created_by=user["username"], notes=f"Pre-{operation} backup")
        pur_bytes = self._df_to_csv_bytes(clean_df)
        working_name = "purification_working.csv"
        prev_working_bytes = self._read_existing_working_bytes(working_name)
        prev_state = self.store.get_dataset_state("purification_knowledge")
        self.file_storage.save_working_bytes(working_name, pur_bytes)
        checksum = self._bytes_sha256(pur_bytes)
        next_ver = old_ver + 1
        now = datetime.now(timezone.utc)
        source_checksum = (
            str(prev_state["source_checksum_sha256"])
            if prev_state and prev_state.get("source_checksum_sha256")
            else (
                self._file_sha256(self.data_manager.settings.purification_path)
                if self.data_manager.settings.purification_path.exists()
                else checksum
            )
        )

        # Persist DB state & audit log BEFORE mutating in-memory snapshots; compensate Storage on failure.
        try:
            self.store.upsert_dataset_state(
                dataset_key="purification_knowledge",
                version=next_ver,
                checksum_sha256=checksum,
                source_checksum_sha256=source_checksum,
                working_file_name=working_name,
                row_count=report["row_count"],
                column_count=report["column_count"],
                notes=f"{operation} by {user['username']}",
            )
            self.store.append_audit_log(
                user_id=user["id"],
                username=user["username"],
                user_role=user["role"],
                operation=operation,
                dataset="purification_knowledge",
                record_id=record_id,
                changed_fields=changed_fields,
                previous_values=prev_vals,
                new_values=new_vals,
                version_before=old_ver,
                version_after=next_ver,
                result="success",
            )
        except Exception:
            self._compensate_working_file(working_name, prev_working_bytes)
            if prev_state is not None:
                try:
                    self.store.upsert_dataset_state(
                        dataset_key="purification_knowledge",
                        version=int(prev_state["version"]),
                        checksum_sha256=str(prev_state["checksum_sha256"]),
                        source_checksum_sha256=str(prev_state["source_checksum_sha256"]),
                        working_file_name=prev_state.get("working_file_name"),
                        row_count=int(prev_state["row_count"]),
                        column_count=int(prev_state["column_count"]),
                        notes=str(prev_state.get("notes") or ""),
                    )
                except Exception as db_comp_exc:
                    logger.error("Failed restoring previous dataset_state for purification_knowledge: %s", db_comp_exc)
            raise

        for rec in self.data_manager._version_history:
            if rec.dataset_key == "purification_knowledge" and rec.status == "active":
                rec.status = "superseded"

        self.data_manager._pur_snapshot = PurificationSnapshot(
            dataframe=clean_df,
            checksum_sha256=checksum,
            version=next_ver,
            loaded_at=now,
            validation_report=report,
        )
        self.data_manager._version_history.append(
            DatasetVersionRecord(
                dataset_key="purification_knowledge",
                version=next_ver,
                checksum_sha256=checksum,
                row_count=report["row_count"],
                column_count=report["column_count"],
                loaded_at=now,
                status="active",
                notes=f"{operation} by {user['username']}",
            )
        )
        self.data_manager._last_sync_at = now
        self.data_manager.invalidate_caches()
        return next_ver

    # --- Water Quality Single-Row Operations ---

    def add_water_quality_record(self, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_wq()
            if payload["expected_version"] != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                )

            bounds = self._wq_bounds()
            ok_coord, err_coord = validate_coordinates(payload["latitude"], payload["longitude"], **bounds)
            if not ok_coord:
                raise ValueError(f"Invalid coordinates: {err_coord}")

            if payload.get("sampling_date"):
                ok_d, iso_d, err_d = validate_date_value(payload["sampling_date"])
                if not ok_d:
                    raise ValueError(f"Invalid sampling_date: {err_d}")
                payload["sampling_date"] = iso_d

            raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            dyn_cols = self._dynamic_col_lookup("water_quality")
            new_row: Dict[str, Any] = {c: None for c in raw_cols}
            new_row["State"] = "Karnataka"
            new_row["State LGD Code"] = 29
            new_row["District"] = str(payload["district"]).strip()
            new_row["District LGD Code"] = payload.get("district_lgd_code")
            new_row["Water_Type"] = payload["water_type"]
            new_row["Source_Agency"] = payload["source_agency"]
            new_row["Agency"] = payload["source_agency"]
            new_row["Station"] = str(payload["station"]).strip()
            new_row["River"] = payload.get("river")
            new_row["Local River"] = payload.get("local_river")
            new_row["Latitude"] = float(payload["latitude"])
            new_row["Longitude"] = float(payload["longitude"])

            if has_formula_injection(new_row["Station"]) or has_formula_injection(new_row["District"]):
                raise ValueError("Formula-injection prefix rejected in source fields.")

            for k, v in payload.get("extra_fields", {}).items():
                if k not in raw_cols:
                    raise ValueError(f"Unknown column '{k}'.")
                ok, clean_v, err_v = validate_wq_cell_value(
                    k, v, snap.parameter_columns, dyn_cols.get(k), **bounds
                )
                if not ok:
                    raise ValueError(err_v or f"Invalid value for '{k}'.")
                new_row[k] = clean_v

            for k, v in payload.get("measurements", {}).items():
                if k not in snap.parameter_columns:
                    raise ValueError(f"Unknown parameter column '{k}'.")
                ok, clean_v, err_v = validate_wq_cell_value(
                    k, v, snap.parameter_columns, dyn_cols.get(k), **bounds
                )
                if not ok:
                    raise ValueError(err_v or f"Invalid value for '{k}'.")
                new_row[k] = clean_v

            cand_sid = build_composite_source_id(
                new_row.get("District LGD Code"),
                new_row.get("District"),
                new_row.get("Water_Type"),
                new_row.get("Source_Agency"),
                new_row.get("Station"),
                new_row.get("Latitude"),
                new_row.get("Longitude"),
            )
            if cand_sid in set(snap.dataframe["_source_id"].astype(str)):
                raise ValueError(f"Duplicate water source detected: '{new_row['Station']}' in {new_row['District']} ({cand_sid}) already exists.")

            raw_df = pd.concat([snap.dataframe[raw_cols], pd.DataFrame([new_row])], ignore_index=True)
            new_ver = self._publish_wq_dataframe(
                new_raw_df=raw_df,
                param_cols=snap.parameter_columns,
                meta_cols=snap.metadata_columns,
                user=user,
                operation="add_water_quality_record",
                record_id=str(len(raw_df) - 1),
                changed_fields=list(new_row.keys()),
                prev_vals={},
                new_vals={"station": new_row["Station"], "district": new_row["District"]},
            )
            return {"version": new_ver, "row_index": len(raw_df) - 1, "source_id": cand_sid}

    def update_water_quality_record(self, record_id: int, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_wq()
            if payload["expected_version"] != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                )
            raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            raw_df = snap.dataframe[raw_cols].copy()
            if record_id < 0 or record_id >= len(raw_df):
                raise KeyError(f"Record ID {record_id} not found.")

            bounds = self._wq_bounds()
            dyn_cols = self._dynamic_col_lookup("water_quality")
            prev_vals: Dict[str, Any] = {}
            new_vals: Dict[str, Any] = {}
            changed: List[str] = []

            for k, v in payload.get("measurements", {}).items():
                if k not in raw_cols:
                    raise ValueError(f"Unknown column '{k}'.")
                ok, clean_v, err_v = validate_wq_cell_value(
                    k, v, snap.parameter_columns, dyn_cols.get(k), **bounds
                )
                if not ok:
                    raise ValueError(err_v or f"Invalid value for '{k}'.")
                prev_vals[k] = None if pd.isna(raw_df.at[record_id, k]) else raw_df.at[record_id, k]
                raw_df.at[record_id, k] = clean_v
                new_vals[k] = clean_v
                changed.append(k)

            new_ver = self._publish_wq_dataframe(
                new_raw_df=raw_df,
                param_cols=snap.parameter_columns,
                meta_cols=snap.metadata_columns,
                user=user,
                operation="edit_water_quality_record",
                record_id=str(record_id),
                changed_fields=changed,
                prev_vals=prev_vals,
                new_vals=new_vals,
            )
            return {"version": new_ver, "row_index": record_id}

    def delete_water_quality_record(self, record_id: int, expected_version: int, user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_wq()
            if expected_version != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{expected_version}, active is v{snap.version}."
                )
            raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            raw_df = snap.dataframe[raw_cols].copy()
            if record_id < 0 or record_id >= len(raw_df):
                raise KeyError(f"Record ID {record_id} not found.")

            prev = {"station": str(raw_df.at[record_id, "Station"]), "district": str(raw_df.at[record_id, "District"])}
            raw_df = raw_df.drop(index=record_id).reset_index(drop=True)
            new_ver = self._publish_wq_dataframe(
                new_raw_df=raw_df,
                param_cols=snap.parameter_columns,
                meta_cols=snap.metadata_columns,
                user=user,
                operation="delete_water_quality_record",
                record_id=str(record_id),
                changed_fields=["deleted_row"],
                prev_vals=prev,
                new_vals={},
            )
            return {"version": new_ver, "deleted_row_index": record_id}

    # --- Dynamic Column Management (Add, Impact Check, Delete) ---

    def add_dynamic_column(self, dataset_key: str, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            col_name = payload["column_name"].strip()
            if col_name.startswith("_") or has_formula_injection(col_name):
                raise ValueError(f"Invalid column name '{col_name}'.")
            if dataset_key == "water_quality":
                snap = self.data_manager._require_wq()
                if payload["expected_version"] != snap.version:
                    raise ConcurrencyConflictError(
                        f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                    )
                raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
                if col_name in raw_cols:
                    raise ValueError(f"Column '{col_name}' already exists.")
                raw_df = snap.dataframe[raw_cols].copy()
                raw_df[col_name] = None

                col_meta = self.store.register_dynamic_column(
                    dataset_key="water_quality",
                    column_name=col_name,
                    description=payload["description"],
                    data_type=payload["data_type"],
                    unit=payload.get("unit"),
                    parameter_category=payload["parameter_category"],
                    validation_rules=payload.get("validation_rules"),
                    created_by=user["username"],
                )
                is_numeric_param = (
                    payload["data_type"] in {"float", "int"}
                    and payload.get("parameter_category", "metadata") != "metadata"
                )
                new_param_cols = snap.parameter_columns + ([col_name] if is_numeric_param else [])
                new_meta_cols = snap.metadata_columns + ([] if is_numeric_param else [col_name])
                new_ver = self._publish_wq_dataframe(
                    new_raw_df=raw_df,
                    param_cols=new_param_cols,
                    meta_cols=new_meta_cols,
                    user=user,
                    operation="add_water_quality_column",
                    record_id=col_name,
                    changed_fields=[col_name],
                    prev_vals={},
                    new_vals=col_meta,
                )
                return {"version": new_ver, "column": col_meta}
            elif dataset_key == "purification_knowledge":
                snap = self.data_manager._require_pur()
                if payload["expected_version"] != snap.version:
                    raise ConcurrencyConflictError(
                        f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                    )
                if col_name in snap.dataframe.columns:
                    raise ValueError(f"Column '{col_name}' already exists.")
                new_df = snap.dataframe.copy()
                new_df[col_name] = ""
                col_meta = self.store.register_dynamic_column(
                    dataset_key="purification_knowledge",
                    column_name=col_name,
                    description=payload["description"],
                    data_type=payload["data_type"],
                    unit=payload.get("unit"),
                    parameter_category=payload["parameter_category"],
                    validation_rules=payload.get("validation_rules"),
                    created_by=user["username"],
                )
                new_ver = self._publish_pur_dataframe(
                    new_df=new_df,
                    user=user,
                    operation="add_purification_column",
                    record_id=col_name,
                    changed_fields=[col_name],
                    prev_vals={},
                    new_vals=col_meta,
                )
                return {"version": new_ver, "column": col_meta}
            raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

    def check_column_impact(self, dataset_key: str, column_name: str) -> Dict[str, Any]:
        """Inspect assessment, recommendation, report, analytics, and AI dependencies before deleting a column."""
        col = column_name.strip()
        if dataset_key == "water_quality":
            snap = self.data_manager._require_wq()
            raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            if col not in raw_cols:
                raise KeyError(f"Column '{col}' not found in water_quality dataset.")
            is_protected = col in _protect_core_wq_columns()
            non_null = int(snap.dataframe[col].notna().sum())

            dependents: List[str] = []
            consequences: List[str] = []
            if is_protected:
                dependents.append("Core Source Identity & Coordinates")
                consequences.append("Protected core column: required for source identification, map coordinates, and dataset validation; cannot be deleted.")
            if any(r.dataset_column == col for r in VERIFIED_CRITERIA_RULES):
                cats = [r.csv_parameter for r in VERIFIED_CRITERIA_RULES if r.dataset_column == col]
                dependents.append("Water-Use Assessments & Forward Chaining")
                consequences.append(f"Linked to configured regulatory standard '{cats[0]}' (Drinking/Irrigation/Aquatic/Domestic assessments & purification triggers will lose measured values).")
            if col in snap.parameter_columns:
                dependents.extend(["PDF Reports (Section B: Water Parameters)", "Analytics Schema & Parameter Statistics"])
                consequences.append("Recorded measurements will be removed from source detail panels, PDF reports, and analytics statistics.")
            if col in CORE_PHYSICOCHEMICAL_FEATURES or col == "Chloride (mg/L)":
                dependents.extend(["ML Pipelines (Random Forest, XGBoost, K-Means)", "Correlation & PCA"])
                consequences.append("Deleting a core hydrochemical feature invalidates ML training/prediction matrices and PCA inputs.")
            if col in BayesianNetworkService.BN_COLUMNS:
                dependents.append("Bayesian Network Probabilistic Model")
            if col in CaseBasedReasoningService.COMPARABLE_FEATURES:
                dependents.append("Case-Based Reasoning")
            if non_null > 0 and not is_protected:
                consequences.append(f"{non_null} existing observation(s) contain non-empty values in '{col}' that will be deleted (preserved only in pre-delete backup).")

            return {
                "dataset_key": dataset_key,
                "column_name": col,
                "can_delete": not is_protected,
                "is_protected_core": is_protected,
                "non_null_count": non_null,
                "dependent_modules": list(dict.fromkeys(dependents)),
                "consequences": consequences or [f"No active regulatory rule depends on '{col}'; removing it updates dataset schema and history."],
            }

        if dataset_key == "purification_knowledge":
            snap = self.data_manager._require_pur()
            if col not in snap.dataframe.columns:
                raise KeyError(f"Column '{col}' not found in purification_knowledge dataset.")
            is_protected = col in _protect_core_pur_columns()
            non_null = int(snap.dataframe[col].notna().sum())
            dependents = []
            consequences = []
            if is_protected:
                dependents.append("Purification Recommendation & RAG Indexing Schema")
                consequences.append("Protected schema column required by assessments, recommendations, PDF reports, and RAG indexer; cannot be deleted.")
            else:
                dependents.append("Purification Catalog Export")
                if non_null > 0:
                    consequences.append(f"{non_null} record(s) hold values in '{col}' (preserved in automatic pre-delete backup).")
            return {
                "dataset_key": dataset_key,
                "column_name": col,
                "can_delete": not is_protected,
                "is_protected_core": is_protected,
                "non_null_count": non_null,
                "dependent_modules": dependents,
                "consequences": consequences or [f"Custom column '{col}' will be removed from the purification table and exports."],
            }
        raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

    def delete_column(
        self,
        dataset_key: str,
        column_name: str,
        expected_version: int,
        confirm: bool,
        user: Dict[str, Any],
    ) -> Dict[str, Any]:
        impact = self.check_column_impact(dataset_key, column_name)
        if not impact["can_delete"]:
            raise ValueError(f"Column '{column_name}' is a protected core column and cannot be deleted.")
        if (impact["dependent_modules"] or impact["non_null_count"] > 0) and not confirm:
            raise ValueError("Column deletion requires explicit confirmation after reviewing dependency consequences.")

        with self.data_manager._lock:
            col = column_name.strip()
            if dataset_key == "water_quality":
                snap = self.data_manager._require_wq()
                if expected_version != snap.version:
                    raise ConcurrencyConflictError(f"Version conflict: expected v{expected_version}, active is v{snap.version}.")
                raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_") and c != col]
                raw_df = snap.dataframe[raw_cols].copy()
                new_param_cols = [c for c in snap.parameter_columns if c != col]
                new_meta_cols = [c for c in snap.metadata_columns if c != col]
                self.store.delete_dynamic_column("water_quality", col)
                new_ver = self._publish_wq_dataframe(
                    new_raw_df=raw_df,
                    param_cols=new_param_cols,
                    meta_cols=new_meta_cols,
                    user=user,
                    operation="delete_water_quality_column",
                    record_id=col,
                    changed_fields=[col],
                    prev_vals={"column": col, "impact": impact},
                    new_vals={},
                )
                return {"version": new_ver, "deleted_column": col, "impact": impact}

            snap = self.data_manager._require_pur()
            if expected_version != snap.version:
                raise ConcurrencyConflictError(f"Version conflict: expected v{expected_version}, active is v{snap.version}.")
            new_df = snap.dataframe[[c for c in snap.dataframe.columns if c != col]].copy()
            self.store.delete_dynamic_column("purification_knowledge", col)
            new_ver = self._publish_pur_dataframe(
                new_df=new_df,
                user=user,
                operation="delete_purification_column",
                record_id=col,
                changed_fields=[col],
                prev_vals={"column": col, "impact": impact},
                new_vals={},
            )
            return {"version": new_ver, "deleted_column": col, "impact": impact}

    # --- Purification Single-Row Operations ---

    def add_purification_record(self, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_pur()
            if payload["expected_version"] != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                )
            param = payload["parameter"].strip()
            if has_formula_injection(param):
                raise ValueError("Formula-injection prefix rejected in Parameter.")
            if param.lower() in set(snap.dataframe["Parameter"].astype(str).str.strip().str.lower()):
                raise ValueError(f"Parameter '{param}' already exists in purification dataset.")

            row = {
                "Parameter": param,
                "Unit_or_Reporting_Basis": payload["unit_or_reporting_basis"],
                "Parameter_Role": payload["parameter_role"],
                "Drinking_Water_Limit": payload["drinking_water_limit"],
                "Domestic_Use_Limit": payload["domestic_use_limit"],
                "Irrigation_Limit_or_Guidance": payload["irrigation_limit_or_guidance"],
                "Aquatic_Life_Limit_or_Guidance": payload["aquatic_life_limit_or_guidance"],
                "Purification_Substances": payload["purification_substances"],
                "Purification_Methods": payload["purification_methods"],
                "Treatment_Conditions": payload["treatment_conditions"],
                "Treatment_Notes_and_Limitations": payload["treatment_notes_and_limitations"],
                "Reference_Standard": payload["reference_standard"],
                "Validation_Status": payload["validation_status"],
                "Applicable_Sampling_Point": payload["applicable_sampling_point"],
            }
            for k, v in list(row.items()):
                ok, clean_v, err_v = validate_pur_cell_value(k, v)
                if not ok:
                    raise ValueError(err_v or f"Invalid field '{k}'.")
                row[k] = clean_v

            for col in snap.dataframe.columns:
                if col not in row:
                    row[col] = (
                        "Admin-added entry (not certified)"
                        if col in {"Domestic_Use_Criteria_Source", "Regulatory_Use_Status", "Master_Audit_Status"}
                        else "Not specified"
                    )

            new_df = pd.concat([snap.dataframe, pd.DataFrame([row])], ignore_index=True)
            new_ver = self._publish_pur_dataframe(
                new_df=new_df,
                user=user,
                operation="add_purification_record",
                record_id=param,
                changed_fields=list(row.keys()),
                prev_vals={},
                new_vals={"Parameter": param, "Purification_Methods": row["Purification_Methods"]},
            )
            return {"version": new_ver, "parameter": param, "record_id": int(len(new_df) - 1)}

    def update_purification_record(self, record_id: int, payload: Dict[str, Any], user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_pur()
            if payload["expected_version"] != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}."
                )
            df = snap.dataframe.copy()
            if record_id < 0 or record_id >= len(df):
                raise KeyError(f"Purification record ID {record_id} not found.")

            prev_vals: Dict[str, Any] = {}
            new_vals: Dict[str, Any] = {}
            changed: List[str] = []
            for k, v in payload["updates"].items():
                if k not in df.columns:
                    raise ValueError(f"Unknown column '{k}'.")
                ok, clean_v, err_v = validate_pur_cell_value(k, v)
                if not ok:
                    raise ValueError(err_v or f"Invalid value for '{k}'.")
                if k == "Parameter":
                    dup = df.drop(index=record_id)["Parameter"].astype(str).str.strip().str.lower()
                    if clean_v.lower() in set(dup):
                        raise ValueError(f"Duplicate Parameter '{clean_v}'.")
                prev_vals[k] = str(df.at[record_id, k])
                df.at[record_id, k] = clean_v
                new_vals[k] = clean_v
                changed.append(k)

            new_ver = self._publish_pur_dataframe(
                new_df=df,
                user=user,
                operation="edit_purification_record",
                record_id=str(df.at[record_id, "Parameter"]),
                changed_fields=changed,
                prev_vals=prev_vals,
                new_vals=new_vals,
            )
            return {"version": new_ver, "record_id": record_id}

    def delete_purification_record(self, record_id: int, expected_version: int, user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            snap = self.data_manager._require_pur()
            if expected_version != snap.version:
                raise ConcurrencyConflictError(
                    f"Version conflict: expected v{expected_version}, active is v{snap.version}."
                )
            df = snap.dataframe.copy()
            if record_id < 0 or record_id >= len(df):
                raise KeyError(f"Purification record ID {record_id} not found.")
            param = str(df.at[record_id, "Parameter"])
            df = df.drop(index=record_id).reset_index(drop=True)
            new_ver = self._publish_pur_dataframe(
                new_df=df,
                user=user,
                operation="delete_purification_record",
                record_id=param,
                changed_fields=["deleted_row"],
                prev_vals={"Parameter": param},
                new_vals={},
            )
            return {"version": new_ver, "deleted_parameter": param}

    # --- Spreadsheet Batch Commit (Multi-cell, Multi-row, Column Reorder) ---

    def batch_commit(
        self,
        dataset_key: str,
        payload: Dict[str, Any],
        user: Dict[str, Any],
        is_admin: bool,
    ) -> Dict[str, Any]:
        deleted_indices = list(dict.fromkeys(int(i) for i in payload.get("deleted_row_indices", [])))
        if deleted_indices and not is_admin:
            raise PermissionError("Deleting records requires Administrator permissions.")

        cell_edits = payload.get("cell_edits", [])
        added_rows = payload.get("added_rows", [])
        column_order = payload.get("column_order")
        if column_order is not None and not is_admin:
            raise PermissionError("Reordering dataset columns requires Administrator permissions.")

        with self.data_manager._lock:
            if dataset_key == "water_quality":
                snap = self.data_manager._require_wq()
                if payload["expected_version"] != snap.version:
                    raise ConcurrencyConflictError(f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}.")

                raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
                raw_df = snap.dataframe[raw_cols].copy()
                bounds = self._wq_bounds()
                dyn_cols = self._dynamic_col_lookup("water_quality")

                changed_fields: set[str] = set()
                affected_ids: set[str] = set()
                prev_summary: Dict[str, Any] = {}
                new_summary: Dict[str, Any] = {}

                for edit in cell_edits:
                    r_idx = int(edit["row_index"])
                    col = str(edit["column"])
                    if r_idx < 0 or r_idx >= len(raw_df):
                        raise KeyError(f"Row index {r_idx} out of bounds.")
                    if col not in raw_cols:
                        raise ValueError(f"Unknown column '{col}'.")
                    ok, clean_v, err_v = validate_wq_cell_value(col, edit.get("value"), snap.parameter_columns, dyn_cols.get(col), **bounds)
                    if not ok:
                        raise ValueError(f"Row #{r_idx + 1}: {err_v}")
                    prev_summary[f"row_{r_idx}.{col}"] = None if pd.isna(raw_df.at[r_idx, col]) else raw_df.at[r_idx, col]
                    raw_df.at[r_idx, col] = clean_v
                    new_summary[f"row_{r_idx}.{col}"] = clean_v
                    changed_fields.add(col)
                    affected_ids.add(str(r_idx))

                appended: List[Dict[str, Any]] = []
                for idx_new, row_in in enumerate(added_rows):
                    row_out: Dict[str, Any] = {c: None for c in raw_cols}
                    row_out["State"] = row_in.get("State") or "Karnataka"
                    if row_out.get("State LGD Code") is None and "State LGD Code" in row_out:
                        row_out["State LGD Code"] = row_in.get("State LGD Code") or 29
                    for c in raw_cols:
                        if c in row_in:
                            ok, clean_v, err_v = validate_wq_cell_value(c, row_in[c], snap.parameter_columns, dyn_cols.get(c), **bounds)
                            if not ok:
                                raise ValueError(f"Added row #{idx_new + 1}: {err_v}")
                            row_out[c] = clean_v
                        elif c in REQUIRED_WQ_COLUMNS and is_missing_value(row_out.get(c)):
                            raise ValueError(f"Added row #{idx_new + 1}: required field '{c}' missing.")
                    appended.append(row_out)
                    changed_fields.update(k for k, v in row_out.items() if v is not None)

                if appended:
                    raw_df = pd.concat([raw_df, pd.DataFrame(appended)], ignore_index=True)

                for r_idx in deleted_indices:
                    if r_idx < 0 or r_idx >= len(raw_df):
                        raise KeyError(f"Delete row index {r_idx} out of bounds.")
                    affected_ids.add(str(r_idx))
                    changed_fields.add("deleted_row")

                if deleted_indices:
                    raw_df = raw_df.drop(index=deleted_indices).reset_index(drop=True)

                # Verify no newly introduced duplicate composite sources
                if appended or any(f in changed_fields for f in {"District LGD Code", "District", "Water_Type", "Source_Agency", "Station", "Latitude", "Longitude"}):
                    seen_sids: set[str] = set()
                    for idx_r, rec in enumerate(raw_df.to_dict(orient="records")):
                        sid = build_composite_source_id(
                            rec.get("District LGD Code"), rec.get("District"), rec.get("Water_Type"),
                            rec.get("Source_Agency"), rec.get("Station"), rec.get("Latitude"), rec.get("Longitude"),
                        )
                        if idx_r >= (len(raw_df) - len(appended)) and sid in seen_sids:
                            raise ValueError(f"Duplicate water source detected: '{rec.get('Station')}' in {rec.get('District')}.")
                        seen_sids.add(sid)

                if column_order is not None:
                    if set(column_order) != set(raw_cols) or len(column_order) != len(raw_cols):
                        raise ValueError("column_order must contain exact set of dataset columns without adding or dropping columns.")
                    raw_df = raw_df[column_order]
                    changed_fields.add("column_order")

                op_name = "batch_edit" if not added_rows and not deleted_indices else "batch_spreadsheet_commit"
                new_ver = self._publish_wq_dataframe(
                    new_raw_df=raw_df,
                    param_cols=snap.parameter_columns,
                    meta_cols=snap.metadata_columns,
                    user=user,
                    operation=op_name,
                    record_id=f"batch({len(cell_edits)}e,{len(appended)}a,{len(deleted_indices)}d)",
                    changed_fields=sorted(changed_fields) or ["batch_commit"],
                    prev_vals=prev_summary,
                    new_vals=new_summary,
                )
                return {
                    "dataset_key": dataset_key,
                    "version": new_ver,
                    "operation": op_name,
                    "edited_cells": len(cell_edits),
                    "added_rows": len(appended),
                    "deleted_rows": len(deleted_indices),
                    "affected_fields": sorted(changed_fields),
                    "affected_record_ids": sorted(affected_ids),
                }

            if dataset_key == "purification_knowledge":
                snap = self.data_manager._require_pur()
                if payload["expected_version"] != snap.version:
                    raise ConcurrencyConflictError(f"Version conflict: expected v{payload['expected_version']}, active is v{snap.version}.")
                df = snap.dataframe.copy()
                cols = list(df.columns)
                changed_fields = set()
                affected_ids = set()
                prev_summary = {}
                new_summary = {}

                for edit in cell_edits:
                    r_idx = int(edit["row_index"])
                    col = str(edit["column"])
                    if r_idx < 0 or r_idx >= len(df):
                        raise KeyError(f"Row index {r_idx} out of bounds.")
                    if col not in cols:
                        raise ValueError(f"Unknown column '{col}'.")
                    ok, clean_v, err_v = validate_pur_cell_value(col, edit.get("value"))
                    if not ok:
                        raise ValueError(f"Row #{r_idx + 1}: {err_v}")
                    prev_summary[f"row_{r_idx}.{col}"] = str(df.at[r_idx, col])
                    df.at[r_idx, col] = clean_v
                    new_summary[f"row_{r_idx}.{col}"] = clean_v
                    changed_fields.add(col)
                    affected_ids.add(str(r_idx))

                appended_pur: List[Dict[str, Any]] = []
                for idx_new, row_in in enumerate(added_rows):
                    row_out: Dict[str, str] = {}
                    for c in cols:
                        ok, clean_v, err_v = validate_pur_cell_value(c, row_in.get(c))
                        if not ok:
                            raise ValueError(f"Added row #{idx_new + 1}: {err_v}")
                        row_out[c] = clean_v
                    appended_pur.append(row_out)
                    changed_fields.update(row_out.keys())

                if appended_pur:
                    df = pd.concat([df, pd.DataFrame(appended_pur)], ignore_index=True)

                for r_idx in deleted_indices:
                    if r_idx < 0 or r_idx >= len(df):
                        raise KeyError(f"Delete row index {r_idx} out of bounds.")
                    affected_ids.add(str(r_idx))
                    changed_fields.add("deleted_row")
                if deleted_indices:
                    df = df.drop(index=deleted_indices).reset_index(drop=True)

                params_lower = [str(p).strip().lower() for p in df["Parameter"].tolist()]
                if len(params_lower) != len(set(params_lower)):
                    raise ValueError("Duplicate Parameter values detected in purification dataset.")

                if column_order is not None:
                    if set(column_order) != set(cols) or len(column_order) != len(cols):
                        raise ValueError("column_order must preserve exact purification schema columns.")
                    df = df[column_order]
                    changed_fields.add("column_order")

                new_ver = self._publish_pur_dataframe(
                    new_df=df,
                    user=user,
                    operation="batch_spreadsheet_commit",
                    record_id=f"batch({len(cell_edits)}e,{len(appended_pur)}a,{len(deleted_indices)}d)",
                    changed_fields=sorted(changed_fields) or ["batch_commit"],
                    prev_vals=prev_summary,
                    new_vals=new_summary,
                )
                return {
                    "dataset_key": dataset_key,
                    "version": new_ver,
                    "operation": "batch_spreadsheet_commit",
                    "edited_cells": len(cell_edits),
                    "added_rows": len(appended_pur),
                    "deleted_rows": len(deleted_indices),
                    "affected_fields": sorted(changed_fields),
                    "affected_record_ids": sorted(affected_ids),
                }

            raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

    # --- XLSX Import Preview & Atomic Commit ---

    def preview_xlsx_import(self, dataset_key: str, file_bytes: bytes, user: Dict[str, Any]) -> Dict[str, Any]:
        """Parse an uploaded XLSX workbook, validate all rows/columns, and compute diff without mutating active state."""
        _validate_xlsx_zip_safety(file_bytes)
        try:
            imp_df = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")
        except Exception as exc:
            raise ValueError(f"Unable to read XLSX workbook: {exc}") from exc

        imp_df.columns = [str(c).strip() for c in imp_df.columns]
        if imp_df.empty:
            raise ValueError("Uploaded XLSX workbook contains no data rows.")

        validation_errors: List[str] = []
        warnings: List[str] = []

        if dataset_key == "water_quality":
            snap = self.data_manager._require_wq()
            cur_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            imp_cols = list(imp_df.columns)

            missing_req = [c for c in REQUIRED_WQ_COLUMNS if c not in imp_cols]
            if missing_req:
                validation_errors.append(f"Missing mandatory columns: {', '.join(sorted(missing_req))}")

            added_cols = [c for c in imp_cols if c not in cur_cols and not c.startswith("Unnamed:") and not c.startswith("_")]
            removed_cols = [c for c in cur_cols if c not in imp_cols]
            for rc in removed_cols:
                if rc in _protect_core_wq_columns():
                    validation_errors.append(f"Cannot remove protected core column '{rc}'.")
                elif any(r.dataset_column == rc for r in VERIFIED_CRITERIA_RULES):
                    warnings.append(f"Removed regulated column '{rc}' will disable its threshold checks if committed.")

            bounds = self._wq_bounds()
            dyn_cols = self._dynamic_col_lookup("water_quality")
            param_set = set(snap.parameter_columns)
            for ac in added_cols:
                non_null = imp_df[ac].dropna()
                if len(non_null) > 0 and pd.to_numeric(non_null, errors="coerce").notna().all():
                    param_set.add(ac)
                    warnings.append(f"New numeric column '{ac}' detected; no regulatory threshold will be invented.")
                else:
                    warnings.append(f"New metadata/text column '{ac}' detected.")

            def _norm_cmp(v: Any) -> Any:
                if is_missing_value(v):
                    return None
                f = to_clean_float(v)
                return round(f, 6) if f is not None else str(v).strip()

            old_by_sid: Dict[str, Dict[str, Any]] = {
                str(r.get("_source_id", "")): r for r in snap.dataframe.to_dict(orient="records")
            }

            cleaned_rows: List[Dict[str, Any]] = []
            seen_sids: Dict[str, int] = {}
            for r_i, rec in enumerate(imp_df.to_dict(orient="records")):
                old_rec = None
                if not missing_req:
                    sid_probe = build_composite_source_id(
                        rec.get("District LGD Code"), rec.get("District"), rec.get("Water_Type"),
                        rec.get("Source_Agency"), rec.get("Station"), rec.get("Latitude"), rec.get("Longitude"),
                    )
                    old_rec = old_by_sid.get(sid_probe)

                cleaned_row: Dict[str, Any] = {}
                for c in imp_cols:
                    if c.startswith("Unnamed:") or c.startswith("_"):
                        continue
                    raw_cell = rec.get(c)
                    if (
                        old_rec is not None
                        and c in old_rec
                        and not has_formula_injection(raw_cell)
                        and _norm_cmp(old_rec.get(c)) == _norm_cmp(raw_cell)
                    ):
                        old_v = old_rec.get(c)
                        cleaned_row[c] = None if is_missing_value(old_v) else old_v
                        continue
                    ok, cv, err = validate_wq_cell_value(c, raw_cell, list(param_set), dyn_cols.get(c), **bounds)
                    if not ok and len(validation_errors) < 50:
                        validation_errors.append(f"Row {r_i + 2}, col '{c}': {err}")
                    cleaned_row[c] = cv
                if not missing_req:
                    sid = build_composite_source_id(
                        cleaned_row.get("District LGD Code"), cleaned_row.get("District"), cleaned_row.get("Water_Type"),
                        cleaned_row.get("Source_Agency"), cleaned_row.get("Station"), cleaned_row.get("Latitude"), cleaned_row.get("Longitude"),
                    )
                    if sid in seen_sids and len(validation_errors) < 50:
                        validation_errors.append(f"Row {r_i + 2}: Duplicate water source '{cleaned_row.get('Station')}' (matches row {seen_sids[sid] + 2}).")
                    seen_sids[sid] = r_i
                cleaned_rows.append(cleaned_row)

            clean_df = pd.DataFrame(cleaned_rows)
            diff = self._compute_row_diff(
                old_df=snap.dataframe[cur_cols],
                new_df=clean_df,
                key_fn=lambda r: build_composite_source_id(
                    r.get("District LGD Code"), r.get("District"), r.get("Water_Type"),
                    r.get("Source_Agency"), r.get("Station"), r.get("Latitude"), r.get("Longitude"),
                ),
                compare_cols=[c for c in clean_df.columns if c in cur_cols],
            )
            new_param_cols = [c for c in clean_df.columns if c in param_set]
            new_meta_cols = [c for c in clean_df.columns if c not in param_set]

        elif dataset_key == "purification_knowledge":
            snap = self.data_manager._require_pur()
            cur_cols = list(snap.dataframe.columns)
            imp_cols = list(imp_df.columns)
            missing_req = [c for c in REQUIRED_PUR_COLUMNS if c not in imp_cols]
            if missing_req:
                validation_errors.append(f"Missing mandatory purification columns: {', '.join(sorted(missing_req))}")

            added_cols = [c for c in imp_cols if c not in cur_cols and not c.startswith("Unnamed:") and not c.startswith("_")]
            removed_cols = [c for c in cur_cols if c not in imp_cols]
            cleaned_rows = []
            seen_params: set[str] = set()
            for r_i, rec in enumerate(imp_df.to_dict(orient="records")):
                cleaned_row = {}
                for c in imp_cols:
                    if c.startswith("Unnamed:") or c.startswith("_"):
                        continue
                    ok, cv, err = validate_pur_cell_value(c, rec.get(c))
                    if not ok and len(validation_errors) < 50:
                        validation_errors.append(f"Row {r_i + 2}, col '{c}': {err}")
                    cleaned_row[c] = cv
                p_low = str(cleaned_row.get("Parameter", "")).strip().lower()
                if p_low in seen_params and len(validation_errors) < 50:
                    validation_errors.append(f"Row {r_i + 2}: Duplicate Parameter '{cleaned_row.get('Parameter')}'.")
                seen_params.add(p_low)
                cleaned_rows.append(cleaned_row)

            clean_df = pd.DataFrame(cleaned_rows)
            diff = self._compute_row_diff(
                old_df=snap.dataframe,
                new_df=clean_df,
                key_fn=lambda r: str(r.get("Parameter", "")).strip().lower(),
                compare_cols=[c for c in clean_df.columns if c in cur_cols],
            )
            new_param_cols, new_meta_cols = [], []
        else:
            raise ValueError(f"Unknown dataset_key '{dataset_key}'.")

        preview_token = f"IMP-{uuid.uuid4().hex[:16].upper()}"
        checksum_preview = hashlib.sha256(file_bytes).hexdigest()
        can_commit = len(validation_errors) == 0
        with _PREVIEW_LOCK:
            _prune_import_previews_unlocked()
            _IMPORT_PREVIEWS[preview_token] = {
                "_created_at": time.monotonic(),
                "dataset_key": dataset_key,
                "user_id": user["id"],
                "expected_version": snap.version,
                "dataframe": clean_df,
                "param_cols": new_param_cols,
                "meta_cols": new_meta_cols,
                "added_cols": added_cols,
                "removed_cols": removed_cols,
                "can_commit": can_commit,
                "diff": diff,
            }

        return {
            "preview_token": preview_token,
            "dataset_key": dataset_key,
            "expected_version": snap.version,
            "checksum_sha256": checksum_preview,
            "row_count": int(len(clean_df)),
            "column_count": int(len(clean_df.columns)),
            "added_columns": added_cols,
            "removed_columns": removed_cols,
            **diff,
            "validation_errors": validation_errors,
            "warnings": warnings,
            "can_commit": can_commit,
        }

    @staticmethod
    def _compute_row_diff(
        old_df: pd.DataFrame,
        new_df: pd.DataFrame,
        key_fn: Any,
        compare_cols: List[str],
    ) -> Dict[str, Any]:
        old_map: Dict[str, Dict[str, Any]] = {key_fn(r): r for r in old_df.to_dict(orient="records")}
        new_map: Dict[str, Dict[str, Any]] = {key_fn(r): r for r in new_df.to_dict(orient="records")}

        added_keys = [k for k in new_map if k not in old_map]
        deleted_keys = [k for k in old_map if k not in new_map]
        common_keys = [k for k in new_map if k in old_map]

        modified_diffs: List[Dict[str, Any]] = []
        unchanged_count = 0

        def _norm(val: Any) -> Any:
            if is_missing_value(val):
                return None
            f = to_clean_float(val)
            return round(f, 6) if f is not None else str(val).strip()

        for k in common_keys:
            orow, nrow = old_map[k], new_map[k]
            changes: List[Dict[str, Any]] = []
            for c in compare_cols:
                ov, nv = _norm(orow.get(c)), _norm(nrow.get(c))
                if ov != nv:
                    changes.append({"column": c, "old": ov, "new": nv})
            if changes:
                if len(modified_diffs) < 100:
                    modified_diffs.append({"key": k, "label": str(nrow.get("Station") or nrow.get("Parameter") or k), "changes": changes})
            else:
                unchanged_count += 1

        return {
            "added_rows_count": len(added_keys),
            "deleted_rows_count": len(deleted_keys),
            "modified_rows_count": len(common_keys) - unchanged_count,
            "unchanged_rows_count": unchanged_count,
            "sample_modified": modified_diffs[:50],
            "sample_added": [str(new_map[k].get("Station") or new_map[k].get("Parameter") or k) for k in added_keys[:25]],
            "sample_deleted": [str(old_map[k].get("Station") or old_map[k].get("Parameter") or k) for k in deleted_keys[:25]],
        }

    def commit_xlsx_import(
        self,
        dataset_key: str,
        preview_token: str,
        expected_version: int,
        user: Dict[str, Any],
    ) -> Dict[str, Any]:
        with _PREVIEW_LOCK:
            entry = _IMPORT_PREVIEWS.get(preview_token)
            if entry is None:
                raise KeyError("Import preview session not found or expired.")
            if entry["dataset_key"] != dataset_key or entry["user_id"] != user["id"]:
                raise PermissionError("Import preview token does not match current dataset or user.")
            if not entry["can_commit"]:
                raise ValueError("Cannot commit import while validation errors remain.")
            _IMPORT_PREVIEWS.pop(preview_token, None)

        with self.data_manager._lock:
            if dataset_key == "water_quality":
                snap = self.data_manager._require_wq()
                if expected_version != snap.version:
                    raise ConcurrencyConflictError(f"Version conflict: expected v{expected_version}, active is v{snap.version}.")
                new_ver = self._publish_wq_dataframe(
                    new_raw_df=entry["dataframe"],
                    param_cols=entry["param_cols"],
                    meta_cols=entry["meta_cols"],
                    user=user,
                    operation="import_xlsx_workbook",
                    record_id=preview_token,
                    changed_fields=list(entry["dataframe"].columns),
                    prev_vals={"version": snap.version, "rows": len(snap.dataframe)},
                    new_vals={"rows": len(entry["dataframe"]), "diff": entry["diff"]},
                )
                return {"dataset_key": dataset_key, "version": new_ver, "diff": entry["diff"], "affected_fields": list(entry["dataframe"].columns)}

            snap = self.data_manager._require_pur()
            if expected_version != snap.version:
                raise ConcurrencyConflictError(f"Version conflict: expected v{expected_version}, active is v{snap.version}.")
            new_ver = self._publish_pur_dataframe(
                new_df=entry["dataframe"],
                user=user,
                operation="import_xlsx_workbook",
                record_id=preview_token,
                changed_fields=list(entry["dataframe"].columns),
                prev_vals={"version": snap.version, "rows": len(snap.dataframe)},
                new_vals={"rows": len(entry["dataframe"]), "diff": entry["diff"]},
            )
            return {"dataset_key": dataset_key, "version": new_ver, "diff": entry["diff"], "affected_fields": list(entry["dataframe"].columns)}

    # --- Restoration & Safe CSV / XLSX Export ---

    def restore_backup_version(self, version_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
        with self.data_manager._lock:
            b = self.store.get_backup(version_id)
            if b is None:
                raise KeyError(f"Backup version '{version_id}' not found.")
            b_path = self.file_storage.ensure_backup_file(b["dataset_key"], b["file_name"]) or (
                self.backup_dir / b["file_name"]
            )
            if not b_path.exists():
                raise FileNotFoundError(f"Backup file '{b['file_name']}' is missing.")

            expected_checksum = str(b.get("checksum_sha256") or "").strip().lower()
            actual_checksum = self._file_sha256(b_path).lower()
            if expected_checksum and actual_checksum != expected_checksum:
                raise ValueError(
                    f"Backup checksum verification failed for '{version_id}' "
                    f"(expected {expected_checksum[:12]}…, got {actual_checksum[:12]}…)."
                )

            df = pd.read_csv(b_path, encoding="utf-8-sig", keep_default_na=True)
            if b["dataset_key"] == "water_quality":
                snap = self.data_manager._require_wq()
                param_cols = [c for c in snap.parameter_columns if c in df.columns]
                meta_cols = [c for c in df.columns if c not in param_cols and not str(c).startswith("_")]
                new_ver = self._publish_wq_dataframe(
                    new_raw_df=df,
                    param_cols=param_cols,
                    meta_cols=meta_cols,
                    user=user,
                    operation="restore_backup",
                    record_id=version_id,
                    changed_fields=["restored_snapshot"],
                    prev_vals={"version": snap.version},
                    new_vals={"restored_from": version_id},
                )
                return {"dataset_key": "water_quality", "restored_from": version_id, "new_version": new_ver}
            else:
                new_ver = self._publish_pur_dataframe(
                    new_df=df,
                    user=user,
                    operation="restore_backup",
                    record_id=version_id,
                    changed_fields=["restored_snapshot"],
                    prev_vals={},
                    new_vals={"restored_from": version_id},
                )
                return {"dataset_key": "purification_knowledge", "restored_from": version_id, "new_version": new_ver}

    @staticmethod
    def _export_xlsx_bytes(df: pd.DataFrame, sheet_name: str) -> bytes:
        safe_df = df.copy()
        for col in safe_df.columns:
            if safe_df[col].dtype == object:
                safe_df[col] = safe_df[col].map(sanitize_spreadsheet_export_value)
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            safe_df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
            ws = writer.sheets[sheet_name[:31]]
            ws.freeze_panes = "A2"
        return buf.getvalue()

    def export_dataset_bytes(
        self,
        dataset_key: str,
        fmt: str = "csv",
        district: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Tuple[bytes, str, str]:
        if dataset_key == "water_quality":
            snap = self.data_manager._require_wq()
            df_filtered = snap.dataframe
            if district:
                df_filtered = df_filtered[
                    df_filtered["District"].astype(str).str.strip().str.lower() == district.strip().lower()
                ]
            if search:
                q = search.strip().lower()
                mask = (
                    df_filtered["Station"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                    | df_filtered["District"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                    | df_filtered["_source_id"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                )
                df_filtered = df_filtered[mask]
            raw_cols = [c for c in df_filtered.columns if not str(c).startswith("_")]
            df = df_filtered[raw_cols].copy()
            suffix = ""
            if district:
                slug = "".join(ch if ch.isalnum() else "_" for ch in district.strip().lower()).strip("_")
                suffix = f"_{slug}"
            if fmt == "xlsx":
                return (
                    self._export_xlsx_bytes(df, snap.selected_sheet),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    f"water_quality{suffix}_v{snap.version}.xlsx",
                )
            for col in df.columns:
                if df[col].dtype == object:
                    df[col] = df[col].map(sanitize_spreadsheet_export_value)
            return df.to_csv(index=False).encode("utf-8-sig"), "text/csv", f"water_quality{suffix}_v{snap.version}.csv"

        elif dataset_key == "purification_knowledge":
            snap = self.data_manager._require_pur()
            raw_cols = [c for c in snap.dataframe.columns if not str(c).startswith("_")]
            df = snap.dataframe[raw_cols].copy()
            if fmt == "xlsx":
                return (
                    self._export_xlsx_bytes(df, "Purification_Knowledge"),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    f"purification_standards_v{snap.version}.xlsx",
                )
            for col in df.columns:
                if df[col].dtype == object:
                    df[col] = df[col].map(sanitize_spreadsheet_export_value)
            return df.to_csv(index=False).encode("utf-8-sig"), "text/csv", f"purification_standards_v{snap.version}.csv"

        raise ValueError(f"Unknown dataset_key '{dataset_key}'.")
