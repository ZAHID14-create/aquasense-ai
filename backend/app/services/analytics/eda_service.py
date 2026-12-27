"""Exploratory Data Analysis (EDA) and Descriptive Statistics service (Stages 5 & 6)."""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.data_manager import KARNATAKA_DISTRICTS, CentralDataManager
from app.utils.validators import extract_unit_from_column, format_parameter_display_name

KARNATAKA_EXPECTED_DISTRICTS_COUNT = 31
KNOWN_ABSENT_DISTRICTS = ["Chikkaballapura", "Vijayanagara"]


def _round2(val: float) -> float:
    return round(float(val), 2)


class EDAService:
    """Computes geographic EDA, descriptive statistics, and distribution histograms."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def _filter_df(
        self,
        district: Optional[str] = None,
        water_type: Optional[str] = None,
        agency: Optional[str] = None,
        source_id: Optional[str] = None,
    ) -> tuple[pd.DataFrame, int, List[str]]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        mask = pd.Series(True, index=df.index)
        if district:
            mask &= df["District"].astype(str).str.strip().str.lower() == district.strip().lower()
        if water_type:
            mask &= df["Water_Type"].astype(str).str.strip().str.lower() == water_type.strip().lower()
        if agency:
            mask &= df["Source_Agency"].astype(str).str.strip().str.lower() == agency.strip().lower()
        if source_id:
            mask &= df["_source_id"].astype(str).str.strip() == source_id.strip()
        return df.loc[mask], snap.version, snap.parameter_columns

    def get_district_distribution(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        items: List[Dict[str, Any]] = []
        for dist, grp in df.groupby("District", sort=True):
            lgd_vals = grp["District LGD Code"].dropna()
            lgd_code = int(lgd_vals.iloc[0]) if not lgd_vals.empty else None
            items.append({
                "district": str(dist).strip(),
                "district_lgd_code": lgd_code,
                "observation_count": int(len(grp)),
                "unique_station_names": int(grp["Station"].astype(str).str.strip().nunique()),
                "unique_composite_sources": int(grp["_source_id"].nunique()),
                "water_types": grp["Water_Type"].value_counts().to_dict(),
                "agencies": grp["Source_Agency"].value_counts().to_dict(),
            })
        by_name = {item["district"]: item for item in items}
        all_31 = [
            by_name.get(
                d,
                {
                    "district": d,
                    "district_lgd_code": None,
                    "observation_count": 0,
                    "unique_station_names": 0,
                    "unique_composite_sources": 0,
                    "water_types": {},
                    "agencies": {},
                },
            )
            for d in sorted(set(KARNATAKA_DISTRICTS) | set(by_name.keys()))
        ]
        all_31.sort(key=lambda x: (-x["observation_count"], x["district"].lower()))

        return {
            "dataset_version": snap.version,
            "represented_districts_count": len(items),
            "expected_karnataka_districts_count": KARNATAKA_EXPECTED_DISTRICTS_COUNT,
            "absent_districts": KNOWN_ABSENT_DISTRICTS,
            "districts": items,
            "all_31_districts": all_31,
        }

    def get_water_type_distribution(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        items = []
        for wt, grp in df.groupby("Water_Type", sort=True):
            items.append({
                "water_type": str(wt),
                "observation_count": int(len(grp)),
                "unique_composite_sources": int(grp["_source_id"].nunique()),
                "share_pct": round(len(grp) / len(df) * 100.0, 2),
                "agencies": grp["Source_Agency"].value_counts().to_dict(),
            })
        return {"dataset_version": snap.version, "total_observations": int(len(df)), "items": items}

    def get_agency_distribution(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        items = []
        for ag, grp in df.groupby("Source_Agency", sort=True):
            items.append({
                "agency": str(ag),
                "observation_count": int(len(grp)),
                "unique_composite_sources": int(grp["_source_id"].nunique()),
                "share_pct": round(len(grp) / len(df) * 100.0, 2),
                "water_types": grp["Water_Type"].value_counts().to_dict(),
            })
        return {"dataset_version": snap.version, "total_observations": int(len(df)), "items": items}

    def get_parameter_statistics(
        self,
        district: Optional[str] = None,
        water_type: Optional[str] = None,
        agency: Optional[str] = None,
        source_id: Optional[str] = None,
        parameter: Optional[str] = None,
    ) -> Dict[str, Any]:
        df, ver, param_cols = self._filter_df(district=district, water_type=water_type, agency=agency, source_id=source_id)
        if parameter:
            if parameter not in param_cols:
                raise ValueError(f"Parameter '{parameter}' not found in active dataset.")
            target_cols = [parameter]
        else:
            target_cols = param_cols

        n_rows = int(len(df))
        stats_list: List[Dict[str, Any]] = []
        for col in target_cols:
            s = df[col].dropna()
            valid_cnt = int(len(s))
            miss_cnt = n_rows - valid_cnt
            valid_pct = round((valid_cnt / n_rows) * 100.0, 2) if n_rows > 0 else 0.0
            missing_pct = round((miss_cnt / n_rows) * 100.0, 2) if n_rows > 0 else 0.0
            if valid_cnt == 0:
                stats_list.append({
                    "parameter": col,
                    "display_name": format_parameter_display_name(col),
                    "unit": extract_unit_from_column(col),
                    "valid_count": 0,
                    "missing_count": miss_cnt,
                    "valid_pct": valid_pct,
                    "missing_pct": missing_pct,
                    "zero_count": 0,
                    "negative_count": 0,
                    "status": "unavailable",
                    "mean": "-",
                    "median": "-",
                    "std": "-",
                    "min": "-",
                    "max": "-",
                    "q1": "-",
                    "q3": "-",
                    "p99": "-",
                    "iqr": "-",
                    "extreme_skew": False,
                    "data_quality_note": None,
                })
                continue

            q1 = float(s.quantile(0.25))
            q3 = float(s.quantile(0.75))
            p99 = float(s.quantile(0.99))
            mean_val = float(s.mean())
            med_val = float(s.median())
            max_val = float(s.max())
            min_val = float(s.min())
            neg_cnt = int((s < 0).sum())
            std_val = float(s.std(ddof=1)) if valid_cnt > 1 else 0.0
            iqr_val = q3 - q1

            notes: List[str] = []
            if col == "Electric Conductivity (I 1/4 S/cm)":
                notes.append("Source header contains character-encoding artifact 'I 1/4 S/cm'; displayed as µS/cm without modifying values.")
            elif col == "Electric Conductivity (mS/cm)":
                notes.append(
                    f"UNIT REVIEW REQUIRED: Header states mS/cm, but observed values (median {_round2(med_val)}, max {_round2(max_val)}) "
                    "resemble µS/cm and are not merged or converted into Electric Conductivity (µS/cm) without verified unit provenance."
                )
            elif col in ("Arsenic (mg/L)", "Uranium(mg/L)") and max_val > 1.0:
                notes.append(f"Extreme maximum ({_round2(max_val)} mg/L) may reflect mixed µg/L entries in source records; retained transparently.")
            if neg_cnt > 0:
                notes.append(f"Contains {neg_cnt} negative source value(s) preserved without alteration.")

            extreme_skew = bool(
                (med_val > 0 and mean_val > 2.5 * med_val)
                or (iqr_val > 0 and max_val > q3 + 10.0 * iqr_val)
                or (med_val == 0 and max_val > p99 and max_val > 0)
            )
            if extreme_skew and not any("retained" in n.lower() for n in notes):
                notes.append(
                    f"Right-skewed distribution: median is {_round2(med_val)} while maximum reaches {_round2(max_val)}; extreme readings are retained rather than removed."
                )

            stats_list.append({
                "parameter": col,
                "display_name": format_parameter_display_name(col),
                "unit": extract_unit_from_column(col),
                "valid_count": valid_cnt,
                "missing_count": miss_cnt,
                "valid_pct": valid_pct,
                "missing_pct": missing_pct,
                "zero_count": int((s == 0).sum()),
                "negative_count": neg_cnt,
                "status": "available",
                "mean": _round2(mean_val),
                "median": _round2(med_val),
                "std": _round2(std_val),
                "min": _round2(min_val),
                "max": _round2(max_val),
                "q1": _round2(q1),
                "q3": _round2(q3),
                "p99": _round2(p99),
                "iqr": _round2(iqr_val),
                "extreme_skew": extreme_skew,
                "data_quality_note": " ".join(notes) if notes else None,
            })

        return {
            "dataset_version": ver,
            "filters": {"district": district, "water_type": water_type, "agency": agency, "source_id": source_id},
            "filtered_observation_count": n_rows,
            "parameters": stats_list,
        }

    def get_district_statistics(self, parameter: str = "Potential of Hydrogen (pH)") -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        if parameter not in snap.parameter_columns:
            raise ValueError(f"Parameter '{parameter}' not found in active dataset.")

        rows: List[Dict[str, Any]] = []
        for dist, grp in df.groupby("District", sort=True):
            s = grp[parameter].dropna()
            if s.empty:
                rows.append({"district": str(dist), "valid_count": 0, "missing_count": int(len(grp)), "mean": "-", "median": "-", "min": "-", "max": "-"})
            else:
                rows.append({
                    "district": str(dist),
                    "valid_count": int(len(s)),
                    "missing_count": int(len(grp) - len(s)),
                    "mean": _round2(float(s.mean())),
                    "median": _round2(float(s.median())),
                    "min": _round2(float(s.min())),
                    "max": _round2(float(s.max())),
                })
        return {"dataset_version": snap.version, "parameter": parameter, "unit": extract_unit_from_column(parameter), "districts": rows}

    def get_source_statistics(self, source_id: str) -> Dict[str, Any]:
        detail = self.data_manager.get_source_detail(source_id)
        if detail is None:
            raise KeyError(f"Source ID '{source_id}' not found.")
        return {
            "dataset_version": self.data_manager._require_wq().version,
            "source": detail["source"],
            "statistics": self.get_parameter_statistics(source_id=source_id)["parameters"],
        }

    def get_distributions(
        self,
        parameter: str = "Potential of Hydrogen (pH)",
        water_type: Optional[str] = None,
        bins: int = 12,
    ) -> Dict[str, Any]:
        df, ver, param_cols = self._filter_df(water_type=water_type)
        if parameter not in param_cols:
            raise ValueError(f"Parameter '{parameter}' not found in active dataset.")

        s = df[parameter].dropna()
        if s.empty:
            return {
                "dataset_version": ver,
                "parameter": parameter,
                "water_type": water_type or "All",
                "valid_count": 0,
                "histogram": [],
                "boxplot": None,
            }

        vals = s.to_numpy(dtype=float)
        counts, edges = np.histogram(vals, bins=bins)
        hist = [
            {
                "bin_start": round(float(edges[i]), 3),
                "bin_end": round(float(edges[i + 1]), 3),
                "label": f"{edges[i]:.1f}–{edges[i+1]:.1f}",
                "count": int(counts[i]),
            }
            for i in range(len(counts))
        ]
        q1 = float(np.percentile(vals, 25))
        med = float(np.percentile(vals, 50))
        q3 = float(np.percentile(vals, 75))
        iqr = q3 - q1
        lower_fence = q1 - 1.5 * iqr
        upper_fence = q3 + 1.5 * iqr
        outlier_count = int(np.sum((vals < lower_fence) | (vals > upper_fence)))

        return {
            "dataset_version": ver,
            "parameter": parameter,
            "display_name": format_parameter_display_name(parameter),
            "unit": extract_unit_from_column(parameter),
            "water_type": water_type or "All",
            "valid_count": int(len(vals)),
            "histogram": hist,
            "boxplot": {
                "min": _round2(float(vals.min())),
                "q1": _round2(q1),
                "median": _round2(med),
                "q3": _round2(q3),
                "max": _round2(float(vals.max())),
                "iqr": _round2(iqr),
                "iqr_outlier_count": outlier_count,
            },
        }
