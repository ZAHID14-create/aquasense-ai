"""Centralized data management service: single source of truth for both datasets."""

import math
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.config.settings import Settings
from app.models.domain import DatasetVersionRecord, PurificationSnapshot, WaterQualitySnapshot
from app.repositories.backup_repo import BackupRepository
from app.repositories.file_storage import FileStorageBackend, create_file_storage
from app.repositories.purification_repo import PurificationRepository
from app.repositories.water_quality_repo import WaterQualityRepository, compute_file_sha256
from app.services.event_bus import DataEventBus
from app.services.validation_service import ValidationService
from app.utils.logging_config import get_logger
from app.utils.validators import extract_unit_from_column, is_missing_value, to_clean_float

logger = get_logger("data_manager")

# Canonical master list of all 31 Karnataka districts (29 represented in dataset + Chikkaballapura & Vijayanagara)
KARNATAKA_DISTRICTS: Tuple[str, ...] = (
    "Bagalkote",
    "Bangalore Rural",
    "Bangalore Urban",
    "Belgaum",
    "Bellary",
    "Bidar",
    "Bijapur",
    "Chamarajanagara",
    "Chikkaballapura",
    "Chikkamagaluru",
    "Chitradurga",
    "Dakshin Kannada",
    "Davanagere",
    "Dharwad",
    "Gadag",
    "Hassan",
    "Haveri",
    "Kalaburagi",
    "Kodagu",
    "Kolar",
    "Koppal",
    "Mandya",
    "Mysore",
    "Raichur",
    "Ramanagar",
    "Shivamogga",
    "Tumkur",
    "Udupi",
    "Uttara Kannada",
    "Vijayanagara",
    "Yadgir",
)


def _clean_str(val: Any) -> Optional[str]:
    if is_missing_value(val):
        return None
    return str(val).strip()


def _clean_int(val: Any) -> Optional[int]:
    f = to_clean_float(val)
    return int(f) if f is not None else None


class CentralDataManager:
    """Thread-safe centralized manager for dataset loading, validation, versioning, and querying."""

    def __init__(
        self,
        settings: Settings,
        event_bus: Optional[DataEventBus] = None,
        store: Optional[Any] = None,
        file_storage: Optional[FileStorageBackend] = None,
    ) -> None:
        self.settings = settings
        self.event_bus = event_bus or DataEventBus()
        self.store = store
        self.file_storage = file_storage or create_file_storage(settings)
        self._lock = threading.RLock()

        self._wq_repo = WaterQualityRepository()
        self._pur_repo = PurificationRepository()
        self._backup_repo = BackupRepository(settings.backup_dir_path)
        self._validator = ValidationService()

        self._wq_snapshot: Optional[WaterQualitySnapshot] = None
        self._pur_snapshot: Optional[PurificationSnapshot] = None
        self._version_history: List[DatasetVersionRecord] = []
        self._last_sync_at: Optional[datetime] = None
        self._cache_generation: int = 0
        self._query_cache: Dict[str, Any] = {}
        self._wq_source_checksum: Optional[str] = None
        self._pur_source_checksum: Optional[str] = None

    def invalidate_caches(self) -> None:
        """Invalidate derived query caches and bump cache generation."""
        with self._lock:
            self._query_cache.clear()
            self._cache_generation += 1

    def initialize(self) -> None:
        """Load and validate both datasets on startup, preserving last-known-good on failure."""
        self.sync_water_quality(force=True)
        self.sync_purification(force=True)

    def detect_changes(self) -> Dict[str, bool]:
        """Detect whether underlying dataset files changed since last validated load."""
        wq_changed = False
        pur_changed = False
        if self._wq_snapshot is not None and self.settings.water_quality_path.exists():
            expected_wq = self._wq_source_checksum or self._wq_snapshot.checksum_sha256
            wq_changed = compute_file_sha256(self.settings.water_quality_path) != expected_wq
        elif self._wq_snapshot is None:
            wq_changed = True

        if self._pur_snapshot is not None and self.settings.purification_path.exists():
            expected_pur = self._pur_source_checksum or self._pur_snapshot.checksum_sha256
            pur_changed = compute_file_sha256(self.settings.purification_path) != expected_pur
        elif self._pur_snapshot is None:
            pur_changed = True

        return {"water_quality_changed": wq_changed, "purification_changed": pur_changed}

    def sync_water_quality(self, force: bool = False) -> bool:
        """Validate and publish water-quality dataset if changed or forced."""
        with self._lock:
            source_checksum = (
                compute_file_sha256(self.settings.water_quality_path)
                if self.settings.water_quality_path.exists()
                else ""
            )
            if not force and self._wq_snapshot is not None:
                if source_checksum == self._wq_source_checksum:
                    return False

            persisted = self.store.get_dataset_state("water_quality") if self.store is not None else None
            working_file_used: Optional[str] = None
            df = None
            sheets: List[str] = []
            meta_cols: List[str] = []
            param_cols: List[str] = []
            checksum = source_checksum

            persisted_source_checksum = str(persisted.get("source_checksum_sha256") or "") if persisted else ""
            effective_source_checksum = source_checksum
            if (
                self._wq_snapshot is None
                and persisted is not None
                and persisted.get("working_file_name")
            ):
                baseline_mismatch = bool(persisted_source_checksum and persisted_source_checksum != source_checksum)
                if baseline_mismatch and self.settings.allow_baseline_reset:
                    logger.warning(
                        "ALLOW_BASELINE_RESET=true: replacing persisted water-quality working copy '%s' with updated baseline dataset.",
                        persisted["working_file_name"],
                    )
                else:
                    if baseline_mismatch:
                        logger.warning(
                            "Baseline water-quality checksum mismatch detected (persisted=%s…, current=%s…). "
                            "Preserving existing working copy '%s'. Set ALLOW_BASELINE_RESET=true explicitly to discard it.",
                            persisted_source_checksum[:12],
                            source_checksum[:12],
                            persisted["working_file_name"],
                        )
                        effective_source_checksum = persisted_source_checksum
                    working_name = str(persisted["working_file_name"])
                    working_path = self.file_storage.ensure_working_file(working_name) or (
                        self.settings.working_dir_path / working_name
                    )
                    if working_path.exists():
                        try:
                            extra_meta: List[str] = []
                            if self.store is not None:
                                for dyn in self.store.list_dynamic_columns("water_quality"):
                                    if dyn.get("parameter_category") == "metadata" or dyn.get("data_type") in {"string", "date"}:
                                        extra_meta.append(str(dyn["column_name"]))
                            df, sheets, meta_cols, param_cols, checksum = self._wq_repo.load_working_csv_dataset(
                                csv_path=working_path,
                                xlsx_path=self.settings.water_quality_path,
                                primary_sheet_name=self.settings.water_quality_sheet_name,
                                lat_min=self.settings.karnataka_lat_min,
                                lat_max=self.settings.karnataka_lat_max,
                                lon_min=self.settings.karnataka_lon_min,
                                lon_max=self.settings.karnataka_lon_max,
                                extra_metadata_cols=extra_meta,
                            )
                            working_file_used = working_name
                        except Exception as exc:
                            logger.error("Failed loading working water-quality CSV; falling back to source: %s", exc)
                            df = None
                            effective_source_checksum = source_checksum

            if df is None:
                df, sheets, meta_cols, param_cols, checksum = self._wq_repo.load_primary_dataset(
                    xlsx_path=self.settings.water_quality_path,
                    primary_sheet_name=self.settings.water_quality_sheet_name,
                    lat_min=self.settings.karnataka_lat_min,
                    lat_max=self.settings.karnataka_lat_max,
                    lon_min=self.settings.karnataka_lon_min,
                    lon_max=self.settings.karnataka_lon_max,
                )

            report = self._validator.validate_water_quality(
                df=df,
                available_sheets=sheets,
                selected_sheet=self.settings.water_quality_sheet_name,
                parameter_cols=param_cols,
            )

            if self._wq_snapshot is not None:
                next_ver = self._wq_snapshot.version + 1
            elif persisted is not None:
                source_changed = persisted.get("source_checksum_sha256") != source_checksum
                next_ver = int(persisted["version"]) + (1 if source_changed else 0)
            else:
                next_ver = 1
            now = datetime.now(timezone.utc)

            if not report["passed"]:
                self._version_history.append(
                    DatasetVersionRecord(
                        dataset_key="water_quality",
                        version=next_ver,
                        checksum_sha256=checksum,
                        row_count=report["row_count"],
                        column_count=report["column_count"],
                        loaded_at=now,
                        status="validation_failed",
                        notes="Validation failed; last-known-good snapshot preserved.",
                    )
                )
                logger.error("Water quality dataset validation failed; keeping previous snapshot.")
                return False

            for rec in self._version_history:
                if rec.dataset_key == "water_quality" and rec.status == "active":
                    rec.status = "superseded"

            self._wq_source_checksum = source_checksum
            self._wq_snapshot = WaterQualitySnapshot(
                dataframe=df,
                available_sheets=sheets,
                selected_sheet=self.settings.water_quality_sheet_name,
                checksum_sha256=checksum,
                version=next_ver,
                loaded_at=now,
                parameter_columns=param_cols,
                metadata_columns=meta_cols,
                validation_report=report,
            )
            note_text = (
                f"Loaded validated working file '{working_file_used}'"
                if working_file_used
                else f"Loaded sheet '{self.settings.water_quality_sheet_name}'"
            )
            self._version_history.append(
                DatasetVersionRecord(
                    dataset_key="water_quality",
                    version=next_ver,
                    checksum_sha256=checksum,
                    row_count=report["row_count"],
                    column_count=report["column_count"],
                    loaded_at=now,
                    status="active",
                    notes=note_text,
                )
            )
            if self.store is not None:
                self.store.upsert_dataset_state(
                    dataset_key="water_quality",
                    version=next_ver,
                    checksum_sha256=checksum,
                    source_checksum_sha256=effective_source_checksum,
                    working_file_name=working_file_used,
                    row_count=report["row_count"],
                    column_count=report["column_count"],
                    notes=note_text,
                )
            self._last_sync_at = now
            self.invalidate_caches()
            logger.info(
                "Water quality dataset published",
                extra={"extra_data": {"version": next_ver, "rows": report["row_count"], "cols": report["column_count"]}},
            )
            return True

    def sync_purification(self, force: bool = False) -> bool:
        """Validate and publish purification knowledge CSV if changed or forced."""
        with self._lock:
            source_checksum = (
                compute_file_sha256(self.settings.purification_path)
                if self.settings.purification_path.exists()
                else ""
            )
            if not force and self._pur_snapshot is not None:
                if source_checksum == self._pur_source_checksum:
                    return False

            persisted = self.store.get_dataset_state("purification_knowledge") if self.store is not None else None
            working_file_used: Optional[str] = None
            df = None
            checksum = source_checksum

            persisted_source_checksum = str(persisted.get("source_checksum_sha256") or "") if persisted else ""
            effective_pur_source_checksum = source_checksum
            if (
                self._pur_snapshot is None
                and persisted is not None
                and persisted.get("working_file_name")
            ):
                baseline_mismatch = bool(persisted_source_checksum and persisted_source_checksum != source_checksum)
                if baseline_mismatch and self.settings.allow_baseline_reset:
                    logger.warning(
                        "ALLOW_BASELINE_RESET=true: replacing persisted purification working copy '%s' with updated baseline CSV.",
                        persisted["working_file_name"],
                    )
                else:
                    if baseline_mismatch:
                        logger.warning(
                            "Baseline purification checksum mismatch detected (persisted=%s…, current=%s…). "
                            "Preserving existing working copy '%s'. Set ALLOW_BASELINE_RESET=true explicitly to discard it.",
                            persisted_source_checksum[:12],
                            source_checksum[:12],
                            persisted["working_file_name"],
                        )
                        effective_pur_source_checksum = persisted_source_checksum
                    working_name = str(persisted["working_file_name"])
                    working_path = self.file_storage.ensure_working_file(working_name) or (
                        self.settings.working_dir_path / working_name
                    )
                    if working_path.exists():
                        try:
                            df, checksum = self._pur_repo.load_purification_dataset(working_path)
                            working_file_used = working_name
                        except Exception as exc:
                            logger.error("Failed loading working purification CSV; falling back to source: %s", exc)
                            df = None
                            effective_pur_source_checksum = source_checksum

            if df is None:
                df, checksum = self._pur_repo.load_purification_dataset(self.settings.purification_path)

            report = self._validator.validate_purification(df)
            if self._pur_snapshot is not None:
                next_ver = self._pur_snapshot.version + 1
            elif persisted is not None:
                source_changed = persisted.get("source_checksum_sha256") != source_checksum
                next_ver = int(persisted["version"]) + (1 if source_changed else 0)
            else:
                next_ver = 1
            now = datetime.now(timezone.utc)

            if not report["passed"]:
                self._version_history.append(
                    DatasetVersionRecord(
                        dataset_key="purification_knowledge",
                        version=next_ver,
                        checksum_sha256=checksum,
                        row_count=report["row_count"],
                        column_count=report["column_count"],
                        loaded_at=now,
                        status="validation_failed",
                        notes="Validation failed; last-known-good snapshot preserved.",
                    )
                )
                logger.error("Purification dataset validation failed; keeping previous snapshot.")
                return False

            for rec in self._version_history:
                if rec.dataset_key == "purification_knowledge" and rec.status == "active":
                    rec.status = "superseded"

            self._pur_source_checksum = source_checksum
            self._pur_snapshot = PurificationSnapshot(
                dataframe=df,
                checksum_sha256=checksum,
                version=next_ver,
                loaded_at=now,
                validation_report=report,
            )
            note_text = (
                f"Loaded validated working file '{working_file_used}'"
                if working_file_used
                else "Loaded AquaSense AI Master Purification Knowledge CSV"
            )
            self._version_history.append(
                DatasetVersionRecord(
                    dataset_key="purification_knowledge",
                    version=next_ver,
                    checksum_sha256=checksum,
                    row_count=report["row_count"],
                    column_count=report["column_count"],
                    loaded_at=now,
                    status="active",
                    notes=note_text,
                )
            )
            if self.store is not None:
                self.store.upsert_dataset_state(
                    dataset_key="purification_knowledge",
                    version=next_ver,
                    checksum_sha256=checksum,
                    source_checksum_sha256=effective_pur_source_checksum,
                    working_file_name=working_file_used,
                    row_count=report["row_count"],
                    column_count=report["column_count"],
                    notes=note_text,
                )
            self._last_sync_at = now
            self.invalidate_caches()
            logger.info(
                "Purification dataset published",
                extra={"extra_data": {"version": next_ver, "rows": report["row_count"], "cols": report["column_count"]}},
            )
            return True

    @property
    def is_ready(self) -> bool:
        return self._wq_snapshot is not None and self._pur_snapshot is not None

    def _require_wq(self) -> WaterQualitySnapshot:
        if self._wq_snapshot is None:
            raise RuntimeError("Water quality dataset is not loaded.")
        return self._wq_snapshot

    def _require_pur(self) -> PurificationSnapshot:
        if self._pur_snapshot is None:
            raise RuntimeError("Purification knowledge dataset is not loaded.")
        return self._pur_snapshot

    def _row_to_record_dict(self, row: pd.Series, param_cols: List[str]) -> Dict[str, Any]:
        measurements = {p: to_clean_float(row.get(p)) for p in param_cols}
        raw_cols = [str(c) for c in row.index if not str(c).startswith("_")]
        raw_values: Dict[str, Any] = {}
        for c in raw_cols:
            val = row.get(c)
            if is_missing_value(val):
                raw_values[c] = None
            elif c in param_cols:
                raw_values[c] = to_clean_float(val)
            elif c in {"District LGD Code", "State LGD Code"}:
                raw_values[c] = _clean_int(val)
            elif c in {"Latitude", "Longitude"}:
                raw_values[c] = to_clean_float(val)
            else:
                f = to_clean_float(val)
                if f is not None and not isinstance(val, str):
                    raw_values[c] = int(f) if f.is_integer() else f
                else:
                    raw_values[c] = str(val).strip()

        return {
            "row_index": int(row["_row_index"]),
            "source_id": str(row["_source_id"]),
            "state": _clean_str(row.get("State")),
            "district": _clean_str(row.get("District")),
            "district_lgd_code": _clean_int(row.get("District LGD Code")),
            "water_type": _clean_str(row.get("Water_Type")),
            "source_agency": _clean_str(row.get("Source_Agency")),
            "station": _clean_str(row.get("Station")),
            "river": _clean_str(row.get("River")),
            "local_river": _clean_str(row.get("Local River")),
            "tehsil": _clean_str(row.get("Tehsil")),
            "block": _clean_str(row.get("Block")),
            "village": _clean_str(row.get("Village")),
            "latitude": to_clean_float(row.get("Latitude")),
            "longitude": to_clean_float(row.get("Longitude")),
            "measured_parameters_count": int(row["_measured_param_count"]),
            "measurements": measurements,
            "raw_values": raw_values,
            "anomaly_flags": list(row["_anomaly_flags"]),
        }

    # --- Water Quality Queries ---

    def get_water_quality_summary(self) -> Dict[str, Any]:
        snap = self._require_wq()
        df = snap.dataframe
        rep = snap.validation_report
        return {
            "selected_sheet": snap.selected_sheet,
            "available_sheets": snap.available_sheets,
            "total_rows": rep["row_count"],
            "total_columns": rep["column_count"],
            "total_unique_sources": rep["unique_composite_sources"],
            "district_count": rep["district_count"],
            "water_type_counts": df["Water_Type"].value_counts().to_dict(),
            "agency_counts": df["Source_Agency"].value_counts().to_dict(),
            "valid_coordinates_count": rep["valid_coordinates"],
            "missing_coordinates_count": rep["invalid_or_missing_coordinates"],
            "has_sampling_date_column": rep["has_sampling_date_column"],
            "flagged_anomaly_rows": rep["flagged_anomaly_rows"],
            "dataset_version": snap.version,
        }

    def query_water_quality_records(
        self,
        page: int = 1,
        page_size: int = 25,
        district: Optional[str] = None,
        water_type: Optional[str] = None,
        agency: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "row_index",
        sort_order: str = "asc",
    ) -> Tuple[List[Dict[str, Any]], int]:
        snap = self._require_wq()
        df = snap.dataframe

        mask = pd.Series(True, index=df.index)
        if district:
            mask &= df["District"].astype(str).str.strip().str.lower() == district.strip().lower()
        if water_type:
            mask &= df["Water_Type"].astype(str).str.strip().str.lower() == water_type.strip().lower()
        if agency:
            mask &= df["Source_Agency"].astype(str).str.strip().str.lower() == agency.strip().lower()
        if search:
            q = search.strip().lower()
            mask &= (
                df["Station"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                | df["District"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                | df["_source_id"].astype(str).str.lower().str.contains(q, na=False, regex=False)
            )

        filtered = df.loc[mask]
        sort_map = {
            "row_index": "_row_index",
            "district": "District",
            "station": "Station",
            "water_type": "Water_Type",
            "measured_parameters_count": "_measured_param_count",
        }
        sort_col = sort_map.get(sort_by, "_row_index")
        ascending = sort_order.lower() != "desc"
        filtered = filtered.sort_values(by=sort_col, ascending=ascending, kind="mergesort")

        total_items = int(len(filtered))
        start = (page - 1) * page_size
        end = start + page_size
        page_df = filtered.iloc[start:end]

        items = [self._row_to_record_dict(row, snap.parameter_columns) for _, row in page_df.iterrows()]
        return items, total_items

    def query_water_sources(
        self,
        page: int = 1,
        page_size: int = 25,
        district: Optional[str] = None,
        water_type: Optional[str] = None,
        agency: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "station",
        sort_order: str = "asc",
    ) -> Tuple[List[Dict[str, Any]], int]:
        snap = self._require_wq()
        df = snap.dataframe

        mask = pd.Series(True, index=df.index)
        if district:
            mask &= df["District"].astype(str).str.strip().str.lower() == district.strip().lower()
        if water_type:
            mask &= df["Water_Type"].astype(str).str.strip().str.lower() == water_type.strip().lower()
        if agency:
            mask &= df["Source_Agency"].astype(str).str.strip().str.lower() == agency.strip().lower()
        if search:
            q = search.strip().lower()
            mask &= (
                df["Station"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                | df["District"].astype(str).str.lower().str.contains(q, na=False, regex=False)
                | df["_source_id"].astype(str).str.lower().str.contains(q, na=False, regex=False)
            )

        filtered = df.loc[mask]
        grouped = filtered.groupby("_source_id", sort=False)

        sources: List[Dict[str, Any]] = []
        for sid, grp in grouped:
            first = grp.iloc[0]
            sources.append({
                "source_id": str(sid),
                "station": _clean_str(first.get("Station")) or "",
                "district": _clean_str(first.get("District")) or "",
                "district_lgd_code": _clean_int(first.get("District LGD Code")),
                "water_type": _clean_str(first.get("Water_Type")) or "",
                "source_agency": _clean_str(first.get("Source_Agency")) or "",
                "river": _clean_str(first.get("River")),
                "local_river": _clean_str(first.get("Local River")),
                "latitude": to_clean_float(first.get("Latitude")),
                "longitude": to_clean_float(first.get("Longitude")),
                "coordinate_valid": bool(first["_coord_valid"]),
                "observation_count": int(len(grp)),
                "measured_parameters_count": int(grp["_measured_param_count"].max()),
            })

        reverse = sort_order.lower() == "desc"
        if sort_by in {"station", "district", "water_type", "source_id"}:
            sources.sort(key=lambda x: str(x.get(sort_by) or "").lower(), reverse=reverse)
        elif sort_by in {"observation_count", "measured_parameters_count"}:
            sources.sort(key=lambda x: int(x.get(sort_by) or 0), reverse=reverse)

        total_items = len(sources)
        start = (page - 1) * page_size
        return sources[start : start + page_size], total_items

    def get_source_detail(self, source_id: str) -> Optional[Dict[str, Any]]:
        snap = self._require_wq()
        df = snap.dataframe
        sub = df.loc[df["_source_id"] == source_id]
        if sub.empty:
            return None
        first = sub.iloc[0]
        source_info = {
            "source_id": source_id,
            "station": _clean_str(first.get("Station")) or "",
            "state": _clean_str(first.get("State")),
            "district": _clean_str(first.get("District")) or "",
            "district_lgd_code": _clean_int(first.get("District LGD Code")),
            "tehsil": _clean_str(first.get("Tehsil")),
            "block": _clean_str(first.get("Block")),
            "village": _clean_str(first.get("Village")),
            "water_type": _clean_str(first.get("Water_Type")) or "",
            "source_agency": _clean_str(first.get("Source_Agency")) or "",
            "river": _clean_str(first.get("River")),
            "local_river": _clean_str(first.get("Local River")),
            "latitude": to_clean_float(first.get("Latitude")),
            "longitude": to_clean_float(first.get("Longitude")),
            "coordinate_valid": bool(first["_coord_valid"]),
            "observation_count": int(len(sub)),
            "measured_parameters_count": int(sub["_measured_param_count"].max()),
        }
        observations = [self._row_to_record_dict(r, snap.parameter_columns) for _, r in sub.iterrows()]
        return {
            "source": source_info,
            "observations": observations,
            "sampling_date_available": snap.validation_report["has_sampling_date_column"],
        }

    def get_districts_summary(self) -> List[Dict[str, Any]]:
        snap = self._require_wq()
        df = snap.dataframe
        by_district: Dict[str, Dict[str, Any]] = {}
        for dist, grp in df.groupby("District", sort=True):
            name = str(dist).strip()
            lgd = _clean_int(grp.iloc[0].get("District LGD Code"))
            by_district[name] = {
                "district": name,
                "district_lgd_code": lgd,
                "total_records": int(len(grp)),
                "water_type_counts": grp["Water_Type"].value_counts().to_dict(),
                "agency_counts": grp["Source_Agency"].value_counts().to_dict(),
            }

        all_names = sorted(set(KARNATAKA_DISTRICTS) | set(by_district.keys()), key=lambda s: s.lower())
        return [
            by_district.get(
                name,
                {
                    "district": name,
                    "district_lgd_code": None,
                    "total_records": 0,
                    "water_type_counts": {},
                    "agency_counts": {},
                },
            )
            for name in all_names
        ]

    def get_water_quality_parameters(self) -> List[Dict[str, Any]]:
        snap = self._require_wq()
        df = snap.dataframe
        total_rows = len(df)
        items: List[Dict[str, Any]] = []
        for col in snap.parameter_columns:
            series = df[col].dropna()
            non_missing = int(len(series))
            missing = total_rows - non_missing
            items.append({
                "name": col,
                "unit": extract_unit_from_column(col),
                "non_missing_count": non_missing,
                "missing_count": missing,
                "missing_pct": round((missing / total_rows * 100.0), 2) if total_rows else 0.0,
                "min_value": float(series.min()) if non_missing else None,
                "median_value": float(series.median()) if non_missing else None,
                "max_value": float(series.max()) if non_missing else None,
                "zero_count": int((series == 0).sum()) if non_missing else 0,
                "negative_count": int((series < 0).sum()) if non_missing else 0,
            })
        return items

    # --- Purification Knowledge Queries ---

    def query_purification_records(
        self,
        page: int = 1,
        page_size: int = 25,
        search: Optional[str] = None,
        role: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        snap = self._require_pur()
        df = snap.dataframe

        mask = pd.Series(True, index=df.index)
        if role:
            mask &= df["Parameter_Role"].astype(str).str.lower().str.contains(role.strip().lower(), na=False, regex=False)
        if search:
            q = search.strip().lower()
            search_cols = [
                c
                for c in (
                    "Parameter",
                    "Parameter_Role",
                    "Purification_Methods",
                    "Purification_Substances",
                    "Master_Audit_Status",
                    "Domestic_Use_Criteria_Source",
                )
                if c in df.columns
            ]
            s_mask = pd.Series(False, index=df.index)
            for sc in search_cols:
                s_mask |= df[sc].astype(str).str.lower().str.contains(q, na=False, regex=False)
            mask &= s_mask

        filtered = df.loc[mask]
        total_items = int(len(filtered))
        start = (page - 1) * page_size
        page_df = filtered.iloc[start : start + page_size]

        items: List[Dict[str, Any]] = []
        raw_cols = [str(c) for c in df.columns if not str(c).startswith("_")]
        for idx, r in page_df.iterrows():
            raw_vals = {c: (None if is_missing_value(r.get(c)) else str(r.get(c))) for c in raw_cols}
            items.append({
                "row_index": int(idx),
                "parameter": _clean_str(r.get("Parameter")) or "",
                "unit_or_reporting_basis": _clean_str(r.get("Unit_or_Reporting_Basis")) or "",
                "parameter_role": _clean_str(r.get("Parameter_Role")) or "",
                "drinking_water_limit": _clean_str(r.get("Drinking_Water_Limit")) or "Not specified",
                "domestic_use_limit": _clean_str(r.get("Domestic_Use_Limit")) or "NOT CONFIGURED",
                "irrigation_limit_or_guidance": _clean_str(r.get("Irrigation_Limit_or_Guidance")) or "Not specified",
                "aquatic_life_limit_or_guidance": _clean_str(r.get("Aquatic_Life_Limit_or_Guidance")) or "Not specified",
                "purification_substances": _clean_str(r.get("Purification_Substances")) or "Not specified",
                "purification_methods": _clean_str(r.get("Purification_Methods")) or "Not specified",
                "treatment_conditions": _clean_str(r.get("Treatment_Conditions")) or "Not specified",
                "treatment_notes_and_limitations": _clean_str(r.get("Treatment_Notes_and_Limitations")) or "Not specified",
                "reference_standard": _clean_str(r.get("Reference_Standard")) or "Not specified",
                "validation_status": _clean_str(r.get("Validation_Status")) or "Not configured",
                "applicable_sampling_point": _clean_str(r.get("Applicable_Sampling_Point")) or "Not specified",
                "raw_values": raw_vals,
            })
        return items, total_items

    def get_purification_parameters(self) -> List[Dict[str, Any]]:
        snap = self._require_pur()
        df = snap.dataframe
        items: List[Dict[str, Any]] = []
        for _, r in df.iterrows():
            dw = _clean_str(r.get("Drinking_Water_Limit")) or ""
            dom = _clean_str(r.get("Domestic_Use_Limit")) or ""
            dom_src = _clean_str(r.get("Domestic_Use_Criteria_Source")) or ""
            irr = _clean_str(r.get("Irrigation_Limit_or_Guidance")) or ""
            aq = _clean_str(r.get("Aquatic_Life_Limit_or_Guidance")) or ""
            dw_missing = not dw or dw.startswith(("Not specified", "No numerical", "No parameter-specific"))
            irr_missing = not irr or irr.startswith(("No numeric", "No universal", "Not an irrigation", "No direct", "No crop"))
            dom_missing = (
                "NOT CONFIGURED" in dom.upper()
                or not dom
                or dom.startswith(("No numeric", "No universal", "Not an irrigation", "No direct", "No crop", "No validated"))
                or not dom_src
            )
            aq_missing = not aq or aq.startswith(("No numeric", "No CPCB", "Not a", "No standalone", "No universal")) or "does not specify" in aq.lower()
            items.append({
                "parameter": _clean_str(r.get("Parameter")) or "",
                "unit_or_reporting_basis": _clean_str(r.get("Unit_or_Reporting_Basis")) or "",
                "parameter_role": _clean_str(r.get("Parameter_Role")) or "",
                "has_drinking_limit": not dw_missing,
                "has_domestic_limit": not dom_missing,
                "has_irrigation_guidance": not irr_missing,
                "has_aquatic_life_guidance": not aq_missing,
                "validation_status": _clean_str(r.get("Validation_Status")) or "",
            })
        return items

    def get_purification_summary(self) -> Dict[str, Any]:
        snap = self._require_pur()
        df = snap.dataframe
        rep = snap.validation_report
        params = self.get_purification_parameters()
        dom_cnt = sum(1 for p in params if p["has_domestic_limit"])
        dom_policy = (
            "Project-configured irrigation proxy (not an official domestic standard)"
            if "Domestic_Use_Criteria_Source" in df.columns and dom_cnt > 0
            else "Criteria not configured"
        )
        return {
            "total_records": rep["row_count"],
            "total_columns": rep["column_count"],
            "missing_cells": rep["missing_cells"],
            "exact_duplicate_rows": rep["exact_duplicate_rows"],
            "drinking_criteria_count": sum(1 for p in params if p["has_drinking_limit"]),
            "domestic_criteria_count": dom_cnt,
            "domestic_display_policy": dom_policy,
            "irrigation_guidance_count": sum(1 for p in params if p["has_irrigation_guidance"]),
            "aquatic_life_criteria_count": sum(1 for p in params if p["has_aquatic_life_guidance"]),
            "parameter_roles": df["Parameter_Role"].value_counts().to_dict(),
            "dataset_version": snap.version,
        }

    # --- Data Management Status, Versions, Validation ---

    def get_data_status(self) -> Dict[str, Any]:
        datasets = []
        if self._wq_snapshot is not None:
            s = self._wq_snapshot
            datasets.append({
                "dataset_key": "water_quality",
                "dataset_name": self.settings.water_quality_path.name,
                "loaded": True,
                "version": s.version,
                "checksum_sha256": s.checksum_sha256,
                "row_count": s.validation_report["row_count"],
                "column_count": s.validation_report["column_count"],
                "selected_sheet": s.selected_sheet,
                "available_sheets": s.available_sheets,
                "last_loaded_at": s.loaded_at.isoformat(),
            })
        if self._pur_snapshot is not None:
            p = self._pur_snapshot
            datasets.append({
                "dataset_key": "purification_knowledge",
                "dataset_name": self.settings.purification_path.name,
                "loaded": True,
                "version": p.version,
                "checksum_sha256": p.checksum_sha256,
                "row_count": p.validation_report["row_count"],
                "column_count": p.validation_report["column_count"],
                "selected_sheet": None,
                "available_sheets": None,
                "last_loaded_at": p.loaded_at.isoformat(),
            })
        return {
            "last_sync_at": self._last_sync_at.isoformat() if self._last_sync_at else None,
            "datasets": datasets,
            "cache_generation": self._cache_generation,
        }

    def get_version_history(self) -> List[Dict[str, Any]]:
        return [
            {
                "dataset_key": v.dataset_key,
                "version": v.version,
                "checksum_sha256": v.checksum_sha256,
                "row_count": v.row_count,
                "column_count": v.column_count,
                "loaded_at": v.loaded_at.isoformat(),
                "status": v.status,
                "notes": v.notes,
            }
            for v in reversed(self._version_history)
        ]

    def get_validation_report(self) -> Dict[str, Any]:
        wq = self._require_wq()
        pur = self._require_pur()
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "water_quality_report": wq.validation_report,
            "purification_report": pur.validation_report,
        }
