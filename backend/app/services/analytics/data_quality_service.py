"""Reusable data-quality assessment service (Stage 2 & 4)."""

from typing import Any, Dict, List

from app.services.data_manager import CentralDataManager


class DataQualityService:
    """Identifies missingness, duplicates, unit anomalies, empty/ambiguous columns, and leakage risks."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def get_report(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        rep = snap.validation_report

        raw_cols = [c for c in df.columns if not c.startswith("_")]
        empty_cols = [c for c in raw_cols if int(df[c].isna().sum()) == len(df)]
        high_missing_cols = rep["high_missingness_columns"]

        # Station name vs composite source ID
        unique_station_names = int(df["Station"].astype(str).str.strip().nunique())
        unique_composite_ids = int(df["_source_id"].nunique())
        repeated_stations = int(len(df) - unique_station_names)

        # Negative values across numeric parameter columns
        negative_cols: List[Dict[str, Any]] = []
        zero_summary: List[Dict[str, Any]] = []
        for col in snap.parameter_columns:
            s = df[col].dropna()
            if s.empty:
                continue
            neg_cnt = int((s < 0).sum())
            zero_cnt = int((s == 0).sum())
            if neg_cnt > 0:
                negative_cols.append({"column": col, "negative_count": neg_cnt, "min_value": round(float(s.min()), 6)})
            if zero_cnt > 0:
                zero_summary.append({"column": col, "zero_count": zero_cnt, "non_missing_count": int(len(s))})

        unit_inconsistencies = [
            {
                "column": "Electric Conductivity (mS/cm)",
                "issue": "Values up to 580,461 resemble µS/cm rather than mS/cm; requires verified conversion rule before merging.",
            },
            {
                "column": "Electric Conductivity (I 1/4 S/cm)",
                "issue": "Mojibake encoding 'I 1/4' in header for 'µS/cm'.",
            },
            {
                "column": "Sodium Adsorption Ratio (%)",
                "issue": "Header states '%' instead of dimensionless ratio.",
            },
            {
                "column": "Arsenic (mg/L) / Uranium(mg/L)",
                "issue": "Extreme maxima (Arsenic 30.845, Uranium 1215.715) suggest possible µg/L values mixed into mg/L.",
            },
        ]

        ambiguous_names = [
            "Nitrate (mg/L) vs Nitrate N (mgN/L) vs Nitrite N+Nitrate N (mgN/L)",
            "Amonia N (mgN/L) (misspelled 'Amonia')",
            "Agency vs Source_Agency (redundant identical columns)",
        ]

        return {
            "dataset_version": snap.version,
            "cache_generation": self.data_manager.get_data_status()["cache_generation"],
            "total_rows": rep["row_count"],
            "total_columns": rep["column_count"],
            "exact_duplicate_rows": rep["exact_duplicate_rows"],
            "unique_station_names": unique_station_names,
            "unique_composite_source_ids": unique_composite_ids,
            "repeated_station_name_rows": repeated_stations,
            "empty_columns": empty_cols,
            "high_missingness_columns_gt_90pct": high_missing_cols,
            "invalid_or_missing_coordinates": rep["invalid_or_missing_coordinates"],
            "negative_measurement_columns": negative_cols,
            "recorded_zero_counts": zero_summary,
            "unit_inconsistencies": unit_inconsistencies,
            "ambiguous_parameter_names": ambiguous_names,
            "potential_leakage_risks": [
                "Duplicate/repeated station names must not be split naively; use source_id grouping.",
                "Do not include Chloride or TDS as inputs when predicting Chloride exceedance.",
                "Do not derive composite rule-based safety labels and train ML models to predict them as independent claims.",
            ],
            "handling_policy": (
                "Missing values are preserved as null/NaN, distinct from recorded zeros. "
                "No automatic zero-filling or silent unit conversion is performed."
            ),
        }
