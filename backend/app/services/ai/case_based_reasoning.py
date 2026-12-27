"""Algorithm 3: Case-Based Reasoning (CBR) similarity retrieval engine."""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager
from app.utils.validators import extract_unit_from_column


class CaseBasedReasoningService:
    """Retrieves comparable historical water-source cases using weighted Gower similarity."""

    MODEL_VERSION = "cbr-gower-v1.1.0"

    COMPARABLE_FEATURES = [
        "Potential of Hydrogen (pH)",
        "Electric Conductivity (I 1/4 S/cm)",
        "Electric Conductivity (mS/cm)",
        "Turbidity (NTU)",
        "Temperature (oC)",
        "Dissolved oxygen (mg/L)",
        "Biochemical Oxygen Demand (mg/L)",
        "Chloride (mg/L)",
        "Total Hardness (mgCaCO3/L)",
        "Total Alkalinity (mg/L as CaCO3)",
        "Calcium (mg/L)",
        "Magnesium (mg/L)",
        "Sodium (mg/L)",
        "Sulphate (mg/L)",
        "Total Dissolved Solids (mg/L)",
        "Nitrate (mg/L)",
        "Total Coliform (MPN/100mL)",
    ]
    MIN_OVERLAPPING_FEATURES = 2

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        top_k: int = 5,
        same_water_type_only: bool = True,
    ) -> Dict[str, Any]:
        engine = WaterQualityAssessmentEngine(self.data_manager)
        query_rec = engine._get_target_record(source_id=source_id, observation_id=observation_id)
        query_wt = query_rec.get("water_type")

        df = self.data_manager._require_wq().dataframe
        # Exclude Suspended sediments from hydrochemical comparison unless queried directly
        if same_water_type_only and query_wt:
            cand_df = df.loc[df["Water_Type"] == query_wt]
        else:
            cand_df = df.loc[df["Water_Type"] != "Suspended sediments"]

        # Compute robust ranges (p95 - p05) for Gower normalization
        ranges: Dict[str, float] = {}
        for col in self.COMPARABLE_FEATURES:
            s = df[col].dropna()
            if len(s) >= 2:
                r = float(np.percentile(s, 95) - np.percentile(s, 5))
                ranges[col] = r if r > 1e-9 else float(s.max() - s.min() or 1.0)
            else:
                ranges[col] = 1.0

        query_vals = {col: query_rec["measurements"].get(col) for col in self.COMPARABLE_FEATURES}
        query_measured = {c for c, v in query_vals.items() if v is not None}

        if len(query_measured) < self.MIN_OVERLAPPING_FEATURES:
            return {
                "algorithm": "Case-Based Reasoning",
                "status": "limited",
                "model_version": self.MODEL_VERSION,
                "source_id": query_rec["source_id"],
                "observation_id": query_rec["row_index"],
                "result": {"similar_cases": [], "excluded_incomparable_count": int(len(cand_df))},
                "evidence_and_explanations": [
                    f"Query source has only {len(query_measured)} comparable core parameters; at least {self.MIN_OVERLAPPING_FEATURES} are required."
                ],
                "limitations_and_warnings": [
                    "Dataset lacks sampling dates; retrieved cases represent spatial/station-level analogies, not time-series history."
                ],
            }

        scored_cases: List[Dict[str, Any]] = []
        excluded_count = 0

        for _, row in cand_df.iterrows():
            if int(row["_row_index"]) == query_rec["row_index"]:
                continue
            overlap_diffs: List[float] = []
            matched_details: List[str] = []
            param_comparisons: List[Dict[str, Any]] = []
            for col in query_measured:
                cv = row.get(col)
                if pd.notna(cv):
                    qv = float(query_vals[col])
                    cfv = float(cv)
                    diff = abs(qv - cfv) / ranges[col]
                    sim_c = max(0.0, 1.0 - min(1.0, diff))
                    overlap_diffs.append(sim_c)
                    matched_details.append(f"{col}: {cfv:.2f} vs {qv:.2f} (sim={sim_c:.2f})")
                    param_comparisons.append({
                        "parameter": col,
                        "unit": extract_unit_from_column(col) or "",
                        "selected_value": round(qv, 4),
                        "case_value": round(cfv, 4),
                        "difference": round(abs(qv - cfv), 4),
                    })

            if len(overlap_diffs) < self.MIN_OVERLAPPING_FEATURES:
                excluded_count += 1
                continue

            overall_sim = float(np.mean(overlap_diffs))
            scored_cases.append({
                "source_id": str(row["_source_id"]),
                "observation_id": int(row["_row_index"]),
                "station": str(row["Station"]),
                "district": str(row["District"]),
                "water_type": str(row["Water_Type"]),
                "similarity_score": round(overall_sim, 4),
                "overlapping_parameters_count": len(overlap_diffs),
                "top_matching_features": matched_details[:4],
                "parameter_comparisons": param_comparisons[:6],
            })

        scored_cases.sort(key=lambda x: (-x["similarity_score"], -x["overlapping_parameters_count"]))
        top_cases = scored_cases[:top_k]

        return {
            "algorithm": "Case-Based Reasoning",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": query_rec["source_id"],
            "observation_id": query_rec["row_index"],
            "result": {
                "candidates_evaluated": len(scored_cases),
                "excluded_incomparable_count": excluded_count,
                "similar_cases": top_cases,
            },
            "evidence_and_explanations": [
                f"Ranked {len(scored_cases)} comparable cases using robust-range Gower similarity over ≥{self.MIN_OVERLAPPING_FEATURES} overlapping core parameters.",
                f"Excluded {excluded_count} incomparable cases lacking sufficient parameter overlap.",
            ],
            "limitations_and_warnings": [
                "Sampling dates are absent in the supplied dataset; retrieved cases do not represent temporal/time-series history.",
                "Sparse trace metals and microbial parameters are excluded from similarity scoring due to >85% missingness.",
            ],
        }
