"""Dataset validation service for Water Quality and Purification datasets."""

from typing import Any, Dict, List
import pandas as pd

from app.utils.validators import VALID_AGENCIES, VALID_WATER_TYPES


class ValidationService:
    """Builds comprehensive validation reports without modifying source data."""

    def validate_water_quality(
        self,
        df: pd.DataFrame,
        available_sheets: List[str],
        selected_sheet: str,
        parameter_cols: List[str],
    ) -> Dict[str, Any]:
        # Exclude internal helper columns starting with '_'
        raw_cols = [c for c in df.columns if not c.startswith("_")]
        total_rows = int(len(df))
        total_cols = int(len(raw_cols))

        # Exact duplicate check on raw columns only
        raw_df = df[raw_cols]
        exact_dup_count = int(raw_df.duplicated().sum())

        # Missingness per column
        missing_by_col: Dict[str, Dict[str, Any]] = {}
        for col in raw_cols:
            miss = int(raw_df[col].isna().sum())
            missing_by_col[col] = {
                "missing_count": miss,
                "missing_pct": round((miss / total_rows * 100.0), 2) if total_rows else 0.0,
            }

        # District & Water Type & Agency checks
        districts = sorted(df["District"].dropna().astype(str).str.strip().unique().tolist()) if "District" in df.columns else []
        water_types_found = set(df["Water_Type"].dropna().astype(str).str.strip().unique().tolist()) if "Water_Type" in df.columns else set()
        unexpected_water_types = sorted(water_types_found - VALID_WATER_TYPES)

        agencies_found = set(df["Source_Agency"].dropna().astype(str).str.strip().unique().tolist()) if "Source_Agency" in df.columns else set()
        unexpected_agencies = sorted(agencies_found - VALID_AGENCIES)

        # Coordinates
        valid_coords = int(df["_coord_valid"].sum()) if "_coord_valid" in df.columns else 0
        invalid_coords = total_rows - valid_coords

        # Anomalies
        flagged_rows = int(df["_anomaly_flags"].apply(lambda x: len(x) > 0).sum()) if "_anomaly_flags" in df.columns else 0

        # Sampling date presence check
        date_cols = [c for c in raw_cols if "date" in c.lower()]

        # Composite source_id uniqueness
        unique_sources = int(df["_source_id"].nunique()) if "_source_id" in df.columns else 0

        return {
            "passed": total_rows > 0 and not unexpected_water_types,
            "selected_sheet": selected_sheet,
            "available_sheets": available_sheets,
            "row_count": total_rows,
            "column_count": total_cols,
            "exact_duplicate_rows": exact_dup_count,
            "unique_composite_sources": unique_sources,
            "district_count": len(districts),
            "unexpected_water_types": unexpected_water_types,
            "unexpected_agencies": unexpected_agencies,
            "valid_coordinates": valid_coords,
            "invalid_or_missing_coordinates": invalid_coords,
            "flagged_anomaly_rows": flagged_rows,
            "has_sampling_date_column": len(date_cols) > 0,
            "parameter_count": len(parameter_cols),
            "high_missingness_columns": [
                c for c, info in missing_by_col.items() if info["missing_pct"] > 90.0
            ],
            "missing_by_column": missing_by_col,
        }

    def validate_purification(self, df: pd.DataFrame) -> Dict[str, Any]:
        total_rows = int(len(df))
        total_cols = int(len(df.columns))
        exact_dup_count = int(df.duplicated().sum())
        missing_cells = int(df.isna().sum().sum())

        required_cols = {
            "Parameter",
            "Unit_or_Reporting_Basis",
            "Parameter_Role",
            "Drinking_Water_Limit",
            "Domestic_Use_Limit",
            "Irrigation_Limit_or_Guidance",
            "Aquatic_Life_Limit_or_Guidance",
            "Purification_Substances",
            "Purification_Methods",
            "Treatment_Conditions",
            "Treatment_Notes_and_Limitations",
            "Reference_Standard",
            "Validation_Status",
            "Applicable_Sampling_Point",
            "Audited_File_Drinking_Water_Limit",
            "Audited_File_Domestic_Use_Limit",
            "Audited_File_Purification_Substances",
            "Audited_File_Purification_Methods",
            "Audited_File_Treatment_Notes_and_Limitations",
            "Audited_File_Reference_Standard",
            "Audited_File_Validation_Status",
            "Domestic_Cooking_Food_Preparation_Criterion",
            "Domestic_Bathing_Personal_Hygiene_Criterion",
            "Domestic_Laundry_Criterion",
            "Domestic_Household_Cleaning_Criterion",
            "Domestic_Use_Assessment_Status",
            "Domestic_Use_Provenance_Note",
            "Source_Version_Difference_Flag",
            "Source_Version_Difference_Fields",
            "Drinking_Threshold_Conflict_Status",
            "Master_Data_Source",
            "Master_Audit_Status",
            "Regulatory_Use_Status",
            "Official_Reference_URLs_Checked",
            "Domestic_Use_Criteria_Source",
        }
        missing_required_cols = sorted(required_cols - set(df.columns))

        return {
            "passed": total_rows >= 90 and total_cols >= 35 and len(missing_required_cols) == 0,
            "row_count": total_rows,
            "column_count": total_cols,
            "exact_duplicate_rows": exact_dup_count,
            "missing_cells": missing_cells,
            "missing_required_columns": missing_required_cols,
        }
