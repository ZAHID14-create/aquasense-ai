"""Correlation Analysis, Feature Engineering, and PCA service (Stages 7, 8 & 9)."""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.ai.ml_common import CORE_PHYSICOCHEMICAL_FEATURES
from app.services.data_manager import CentralDataManager


FEATURE_DICTIONARY: List[Dict[str, Any]] = [
    {
        "feature_name": "valid_parameter_count",
        "description": "Number of non-missing water-quality measurements per record.",
        "source_columns": ["41 parameter columns"],
        "units": "count",
        "transformation": "row-wise count of non-null numeric measurements",
        "missing_value_handling": "NaN excluded from count",
        "validation_rules": "integer in [0, 41]",
    },
    {
        "feature_name": "missingness_ratio",
        "description": "Fraction of the 41 parameter columns missing for a record.",
        "source_columns": ["41 parameter columns"],
        "units": "ratio [0, 1]",
        "transformation": "1 - (valid_parameter_count / 41)",
        "missing_value_handling": "exact missingness indicator",
        "validation_rules": "float in [0.0, 1.0]",
    },
    {
        "feature_name": "ca_mg_ratio",
        "description": "Calcium-to-Magnesium mass ratio indicating carbonate vs. silicate/dolomitic weathering.",
        "source_columns": ["Calcium (mg/L)", "Magnesium (mg/L)"],
        "units": "dimensionless (mg/L ratio)",
        "transformation": "Calcium / Magnesium when Magnesium > 0",
        "missing_value_handling": "returns null if either ion is missing or Magnesium == 0",
        "validation_rules": "finite >= 0",
    },
    {
        "feature_name": "hardness_alkalinity_ratio",
        "description": "Ratio of Total Hardness to Total Alkalinity (both in mg/L as CaCO3) distinguishing carbonate vs. non-carbonate hardness.",
        "source_columns": ["Total Hardness (mgCaCO3/L)", "Total Alkalinity (mg/L as CaCO3)"],
        "units": "dimensionless",
        "transformation": "Total Hardness / Total Alkalinity when Total Alkalinity > 0",
        "missing_value_handling": "returns null if either value is missing or Alkalinity == 0",
        "validation_rules": "finite >= 0",
    },
    {
        "feature_name": "computed_sar",
        "description": "Sodium Adsorption Ratio computed from Na, Ca, Mg in meq/L.",
        "source_columns": ["Sodium (mg/L)", "Calcium (mg/L)", "Magnesium (mg/L)"],
        "units": "dimensionless (meq/L)^0.5",
        "transformation": "(Na/22.99) / sqrt(((Ca/20.04) + (Mg/12.15)) / 2)",
        "missing_value_handling": "returns null if Na, Ca, or Mg is missing or Ca+Mg == 0",
        "validation_rules": "finite >= 0",
    },
]


class CorrelationPCAService:
    """Computes Pearson/Spearman correlations, engineered features, and exploratory PCA."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def get_correlation(
        self,
        method: str = "spearman",
        water_type: Optional[str] = None,
        district: Optional[str] = None,
    ) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        if water_type:
            df = df.loc[df["Water_Type"].astype(str).str.lower() == water_type.strip().lower()]
        if district:
            df = df.loc[df["District"].astype(str).str.lower() == district.strip().lower()]

        preferred = [c for c in (CORE_PHYSICOCHEMICAL_FEATURES + ["Chloride (mg/L)", "Total Dissolved Solids (mg/L)"]) if c in df.columns]
        # Dynamically include any newly added or other eligible numeric parameter columns (>=10 valid values)
        extra_dynamic = [
            c for c in snap.parameter_columns
            if c not in preferred and c in df.columns and int(df[c].notna().sum()) >= 10
        ]
        features = preferred + extra_dynamic
        if len(features) < 2:
            return {
                "dataset_version": snap.version,
                "method": method,
                "filters": {"water_type": water_type or "All", "district": district or "All"},
                "observation_count": int(len(df)),
                "features": features,
                "heatmap_pairs": [],
                "warnings": ["Insufficient numeric columns for correlation analysis."],
            }
        sub = df[features]

        corr_df = sub.corr(method=method, min_periods=10)
        heatmap_pairs: List[Dict[str, Any]] = []
        for i, f1 in enumerate(features):
            for j, f2 in enumerate(features):
                if j >= i:
                    pair_n = int((sub[f1].notna() & sub[f2].notna()).sum())
                    val = corr_df.loc[f1, f2]
                    heatmap_pairs.append({
                        "x": f1,
                        "y": f2,
                        "correlation": round(float(val), 4) if pd.notna(val) else None,
                        "sample_count": pair_n,
                    })

        return {
            "dataset_version": snap.version,
            "method": method,
            "filters": {"water_type": water_type or "All", "district": district or "All"},
            "observation_count": int(len(df)),
            "features": features,
            "heatmap_pairs": heatmap_pairs,
            "warnings": [
                "Correlation does not imply causation.",
                "Mixed water types (Groundwater vs Surface water) or geographic differences can induce confounding correlations.",
            ],
        }

    def get_feature_engineering_summary(self) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe

        ca_mg = df["Calcium (mg/L)"] / df["Magnesium (mg/L)"].replace(0, np.nan)
        ha_ratio = df["Total Hardness (mgCaCO3/L)"] / df["Total Alkalinity (mg/L as CaCO3)"].replace(0, np.nan)
        na_meq = df["Sodium (mg/L)"] / 22.99
        ca_meq = df["Calcium (mg/L)"] / 20.04
        mg_meq = df["Magnesium (mg/L)"] / 12.15
        denom = np.sqrt(((ca_meq + mg_meq) / 2.0).replace(0, np.nan))
        computed_sar = na_meq / denom

        summary_stats = {
            "valid_parameter_count": {
                "min": int(df["_measured_param_count"].min()),
                "median": round(float(df["_measured_param_count"].median()), 2),
                "max": int(df["_measured_param_count"].max()),
            },
            "ca_mg_ratio": {
                "valid_count": int(ca_mg.notna().sum()),
                "median": round(float(ca_mg.median()), 2) if ca_mg.notna().any() else None,
            },
            "hardness_alkalinity_ratio": {
                "valid_count": int(ha_ratio.notna().sum()),
                "median": round(float(ha_ratio.median()), 2) if ha_ratio.notna().any() else None,
            },
            "computed_sar": {
                "valid_count": int(computed_sar.notna().sum()),
                "median": round(float(computed_sar.median()), 2) if computed_sar.notna().any() else None,
            },
        }

        return {
            "dataset_version": snap.version,
            "feature_dictionary": FEATURE_DICTIONARY,
            "computed_summary": summary_stats,
        }

    def get_pca(self, water_type: Optional[str] = "Groundwater") -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        if water_type and water_type.lower() != "all":
            df = df.loc[df["Water_Type"].astype(str).str.lower() == water_type.strip().lower()]

        features = [c for c in (CORE_PHYSICOCHEMICAL_FEATURES + ["Chloride (mg/L)"]) if c in df.columns]
        if len(features) < 3:
            return {
                "dataset_version": snap.version,
                "water_type": water_type or "All",
                "complete_case_rows": 0,
                "status": "insufficient_data",
                "explained_variance_ratio": [],
                "loadings": [],
                "scores_sample": [],
            }
        complete = df.dropna(subset=features)
        n_complete = int(len(complete))
        if n_complete < 10:
            return {
                "dataset_version": snap.version,
                "water_type": water_type or "All",
                "status": "insufficient_complete_cases",
                "complete_case_rows": n_complete,
                "features_selected": features,
            }

        X = complete[features].to_numpy(dtype=float)
        # Standardize (mean 0, std 1)
        means = X.mean(axis=0)
        stds = np.where(X.std(axis=0, ddof=1) > 1e-9, X.std(axis=0, ddof=1), 1.0)
        Xz = (X - means) / stds

        _, s, vt = np.linalg.svd(Xz, full_matrices=False)
        var = (s ** 2) / max(1, (n_complete - 1))
        tot_var = float(np.sum(var)) or 1.0
        ev_ratio = [round(float(v / tot_var), 4) for v in var]
        cum_ev = [round(float(sum(ev_ratio[: i + 1])), 4) for i in range(len(ev_ratio))]

        scores = Xz @ vt[:3].T
        loadings = {
            f"PC{i+1}": {features[j]: round(float(vt[i, j]), 4) for j in range(len(features))}
            for i in range(min(3, len(features)))
        }
        points = [
            {
                "source_id": str(complete.iloc[i]["_source_id"]),
                "district": str(complete.iloc[i]["District"]),
                "water_type": str(complete.iloc[i]["Water_Type"]),
                "pc1": round(float(scores[i, 0]), 4),
                "pc2": round(float(scores[i, 1]), 4),
                "pc3": round(float(scores[i, 2]), 4) if scores.shape[1] >= 3 else 0.0,
            }
            for i in range(min(300, n_complete))
        ]

        return {
            "dataset_version": snap.version,
            "status": "completed",
            "water_type": water_type or "All",
            "complete_case_rows": n_complete,
            "features_selected": features,
            "explained_variance_ratio": ev_ratio,
            "cumulative_explained_variance": cum_ev,
            "loadings": loadings,
            "scores_sample": points,
            "note": "PCA is an exploratory statistical dimensionality-reduction technique, not a 9th selected AI algorithm or safety classifier.",
        }
