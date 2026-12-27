"""Dynamic Schema Discovery and Categorical Distribution service for Analytics."""

from typing import Any, Dict, List, Optional
import pandas as pd

from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES
from app.services.data_manager import CentralDataManager
from app.utils.validators import extract_unit_from_column, format_parameter_display_name

IDENTIFIER_OR_COORDINATE_COLS = {
    "State",
    "State LGD Code",
    "District LGD Code",
    "Latitude",
    "Longitude",
}

KNOWN_REGULATED_COLUMNS = {r.dataset_column for r in VERIFIED_CRITERIA_RULES}


class SchemaDiscoveryService:
    """Dynamically inspects active dataset columns, types, eligibility, and categorical distributions."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def discover_schema(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        total_rows = int(len(df))
        raw_cols = [c for c in df.columns if not c.startswith("_")]

        columns_meta: List[Dict[str, Any]] = []
        numeric_cols: List[str] = []
        categorical_cols: List[str] = []
        empty_cols: List[str] = []
        id_coord_cols: List[str] = []
        total_missing_cells = 0

        dyn_units: Dict[str, str] = {}
        if getattr(self.data_manager, "store", None) is not None:
            for col_info in self.data_manager.store.list_dynamic_columns("water_quality"):
                if col_info.get("unit"):
                    dyn_units[str(col_info["column_name"])] = str(col_info["unit"])

        for col in raw_cols:
            s = df[col]
            miss_cnt = int(s.isna().sum())
            valid_cnt = total_rows - miss_cnt
            total_missing_cells += miss_cnt
            valid_pct = round((valid_cnt / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
            missing_pct = round((miss_cnt / total_rows) * 100.0, 2) if total_rows > 0 else 0.0

            if valid_cnt == 0 and col not in snap.parameter_columns:
                role = "empty"
                empty_cols.append(col)
            elif col in IDENTIFIER_OR_COORDINATE_COLS or str(col).strip().endswith("LGD Code"):
                role = "identifier_or_coordinate"
                id_coord_cols.append(col)
            elif col in snap.parameter_columns or pd.api.types.is_numeric_dtype(s):
                role = "numeric_parameter"
                numeric_cols.append(col)
            else:
                role = "categorical_metadata"
                categorical_cols.append(col)

            zero_cnt = 0
            neg_cnt = 0
            if role == "numeric_parameter" and valid_cnt > 0:
                num_s = pd.to_numeric(s, errors="coerce").dropna()
                zero_cnt = int((num_s == 0).sum())
                neg_cnt = int((num_s < 0).sum())

            unique_cnt = int(s.dropna().astype(str).str.strip().nunique()) if valid_cnt > 0 else 0

            columns_meta.append({
                "column": col,
                "display_name": format_parameter_display_name(col) if role == "numeric_parameter" else col,
                "role": role,
                "unit": (extract_unit_from_column(col) or dyn_units.get(col)) if role == "numeric_parameter" else None,
                "valid_count": valid_cnt,
                "missing_count": miss_cnt,
                "valid_pct": valid_pct,
                "missing_pct": missing_pct,
                "zero_count": zero_cnt,
                "negative_count": neg_cnt,
                "unique_count": unique_cnt,
                "eligible_for_statistics": role == "numeric_parameter" and valid_cnt >= 1,
                "eligible_for_correlation": role == "numeric_parameter" and valid_cnt >= 10,
                "has_configured_standard": col in KNOWN_REGULATED_COLUMNS,
            })

        return {
            "dataset_version": snap.version,
            "total_observations": total_rows,
            "total_columns": len(raw_cols),
            "numeric_columns_count": len(numeric_cols),
            "categorical_columns_count": len(categorical_cols),
            "empty_columns_count": len(empty_cols),
            "identifier_or_coordinate_count": len(id_coord_cols),
            "total_missing_cells": total_missing_cells,
            "numeric_columns": numeric_cols,
            "categorical_columns": categorical_cols,
            "empty_columns": empty_cols,
            "columns": columns_meta,
        }

    def get_categorical_distribution(self, column: str, top_n: int = 25) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        raw_cols = [c for c in df.columns if not c.startswith("_")]
        if column not in raw_cols:
            raise ValueError(f"Column '{column}' not found in active dataset.")

        total_rows = int(len(df))
        s = df[column].dropna().astype(str).str.strip()
        s = s[s != ""]
        valid_cnt = int(len(s))
        miss_cnt = total_rows - valid_cnt

        vc = s.value_counts().head(top_n)
        items = [
            {
                "category": str(k),
                "count": int(v),
                "share_pct": round((int(v) / valid_cnt) * 100.0, 2) if valid_cnt > 0 else 0.0,
            }
            for k, v in vc.items()
        ]
        return {
            "dataset_version": snap.version,
            "column": column,
            "total_observations": total_rows,
            "valid_count": valid_cnt,
            "missing_count": miss_cnt,
            "unique_categories": int(s.nunique()) if valid_cnt > 0 else 0,
            "items": items,
        }
