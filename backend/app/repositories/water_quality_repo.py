"""Repository for loading the Karnataka Water Quality XLSX dataset."""

import hashlib
from pathlib import Path
from typing import List, Optional, Tuple

import openpyxl
import pandas as pd

from app.utils.source_identity import build_composite_source_id
from app.utils.validators import METADATA_COLUMNS, detect_row_anomalies, is_missing_value, validate_coordinates


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest for change detection."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class WaterQualityRepository:
    """Reads only the configured primary sheet from the supplied XLSX workbook."""

    def discover_sheets(self, xlsx_path: Path) -> List[str]:
        """Discover sheet names without loading full workbook data."""
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()

    def load_primary_dataset(
        self,
        xlsx_path: Path,
        primary_sheet_name: str,
        lat_min: float = 11.5,
        lat_max: float = 18.6,
        lon_min: float = 74.0,
        lon_max: float = 78.6,
    ) -> Tuple[pd.DataFrame, List[str], List[str], List[str], str]:
        """Load primary sheet, preserve missing values, and attach source_id & flags."""
        if not xlsx_path.exists():
            raise FileNotFoundError(f"Water quality dataset not found: {xlsx_path.name}")

        available_sheets = self.discover_sheets(xlsx_path)
        if primary_sheet_name not in available_sheets:
            raise ValueError(
                f"Configured primary sheet '{primary_sheet_name}' not found in workbook sheets: {available_sheets}"
            )

        checksum = compute_file_sha256(xlsx_path)

        # Read only the primary sheet in read_only streaming mode so the 212k-row backup sheet is never parsed
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            ws = wb[primary_sheet_name]
            rows_iter = ws.iter_rows(values_only=True)
            raw_headers = list(next(rows_iter))
            headers = [str(h).strip() if h is not None else f"UNNAMED_COL_{i}" for i, h in enumerate(raw_headers)]
            ncols = len(headers)
            data_rows = []
            for row in rows_iter:
                r = list(row[:ncols]) + [None] * max(0, ncols - len(row))
                if any(not is_missing_value(x) for x in r):
                    data_rows.append(r)
        finally:
            wb.close()

        df = pd.DataFrame(data_rows, columns=headers).reset_index(drop=True)
        df, metadata_cols, parameter_cols = self._prepare_dataframe(df, lat_min, lat_max, lon_min, lon_max)
        return df, available_sheets, metadata_cols, parameter_cols, checksum

    def load_working_csv_dataset(
        self,
        csv_path: Path,
        xlsx_path: Path,
        primary_sheet_name: str,
        lat_min: float = 11.5,
        lat_max: float = 18.6,
        lon_min: float = 74.0,
        lon_max: float = 78.6,
        extra_metadata_cols: Optional[List[str]] = None,
    ) -> Tuple[pd.DataFrame, List[str], List[str], List[str], str]:
        """Load validated working CSV while retaining workbook sheet discovery metadata."""
        if not csv_path.exists():
            raise FileNotFoundError(f"Working dataset not found: {csv_path}")
        available_sheets = self.discover_sheets(xlsx_path) if xlsx_path.exists() else [primary_sheet_name]
        checksum = compute_file_sha256(csv_path)
        df = pd.read_csv(csv_path, encoding="utf-8-sig", keep_default_na=True).reset_index(drop=True)
        df.columns = [str(c).strip() for c in df.columns]
        df, metadata_cols, parameter_cols = self._prepare_dataframe(
            df, lat_min, lat_max, lon_min, lon_max, extra_metadata_cols=extra_metadata_cols
        )
        return df, available_sheets, metadata_cols, parameter_cols, checksum

    @staticmethod
    def _prepare_dataframe(
        df: pd.DataFrame,
        lat_min: float,
        lat_max: float,
        lon_min: float,
        lon_max: float,
        extra_metadata_cols: Optional[List[str]] = None,
    ) -> Tuple[pd.DataFrame, List[str], List[str]]:
        """Identify metadata/parameter columns, coerce numeric readings, and enrich composite IDs."""
        meta_set = set(METADATA_COLUMNS) | set(extra_metadata_cols or [])
        metadata_cols = [c for c in df.columns if c in meta_set]
        parameter_cols = [
            c for c in df.columns
            if c not in meta_set and not c.startswith("Unnamed:") and not c.startswith("UNNAMED_")
        ]

        for col in parameter_cols:
            df[col] = pd.to_numeric(df[col], errors="coerce")

        source_ids: List[str] = []
        coord_valid_list: List[bool] = []
        coord_issue_list: List[Optional[str]] = []
        measured_counts: List[int] = []
        anomaly_lists: List[list] = []

        for rec in df.to_dict(orient="records"):
            source_ids.append(
                build_composite_source_id(
                    district_lgd_code=rec.get("District LGD Code"),
                    district=rec.get("District"),
                    water_type=rec.get("Water_Type"),
                    source_agency=rec.get("Source_Agency"),
                    station=rec.get("Station"),
                    latitude=rec.get("Latitude"),
                    longitude=rec.get("Longitude"),
                )
            )
            c_ok, c_err = validate_coordinates(
                rec.get("Latitude"),
                rec.get("Longitude"),
                lat_min=lat_min,
                lat_max=lat_max,
                lon_min=lon_min,
                lon_max=lon_max,
            )
            coord_valid_list.append(c_ok)
            coord_issue_list.append(c_err)
            measured_counts.append(sum(1 for p in parameter_cols if not is_missing_value(rec.get(p))))
            anomaly_lists.append(detect_row_anomalies(rec))

        df["_row_index"] = df.index.astype(int)
        df["_source_id"] = source_ids
        df["_coord_valid"] = coord_valid_list
        df["_coord_issue"] = coord_issue_list
        df["_measured_param_count"] = measured_counts
        df["_anomaly_flags"] = anomaly_lists
        return df, metadata_cols, parameter_cols
