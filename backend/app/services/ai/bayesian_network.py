"""Algorithm 2: Bayesian Network probabilistic reasoning (pgmpy with pure-NumPy BDeu fallback)."""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager


class BayesianNetworkService:
    """Models probabilistic relationships among well-populated core hydrochemical parameters."""

    MODEL_VERSION = "bn-v1.0.0"

    BN_COLUMNS = {
        "Water_Type": "Water_Type",
        "Potential of Hydrogen (pH)": "pH_State",
        "Electric Conductivity (I 1/4 S/cm)": "EC_State",
        "Chloride (mg/L)": "Chloride_State",
        "Total Hardness (mgCaCO3/L)": "Hardness_State",
        "Total Alkalinity (mg/L as CaCO3)": "Alkalinity_State",
    }

    EDGES: List[Tuple[str, str]] = [
        ("Water_Type", "pH_State"),
        ("Water_Type", "EC_State"),
        ("Water_Type", "Alkalinity_State"),
        ("EC_State", "Chloride_State"),
        ("EC_State", "Hardness_State"),
        ("Alkalinity_State", "Hardness_State"),
    ]

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self._disc_df: Optional[pd.DataFrame] = None
        self._trained_rows: int = 0
        self._cache_gen: int = -1
        self._backend_used: str = "pure_numpy_bdeu"

    @staticmethod
    def _discretize_row(rec: Dict[str, Any]) -> Dict[str, str]:
        ev: Dict[str, str] = {}
        wt = rec.get("Water_Type")
        if wt in {"Groundwater", "Surface water"}:
            ev["Water_Type"] = str(wt)

        ph = rec.get("Potential of Hydrogen (pH)")
        if pd.notna(ph):
            ev["pH_State"] = "Normal" if 6.5 <= float(ph) <= 8.5 else ("Acidic" if float(ph) < 6.5 else "Alkaline")

        ec = rec.get("Electric Conductivity (I 1/4 S/cm)")
        if pd.notna(ec):
            v = float(ec)
            ev["EC_State"] = "Low" if v < 700 else ("Moderate" if v <= 2250 else "High")

        cl = rec.get("Chloride (mg/L)")
        if pd.notna(cl):
            v = float(cl)
            ev["Chloride_State"] = "Acceptable" if v <= 250 else ("Permissible" if v <= 1000 else "Exceeds")

        th = rec.get("Total Hardness (mgCaCO3/L)")
        if pd.notna(th):
            v = float(th)
            ev["Hardness_State"] = "Acceptable" if v <= 200 else ("Permissible" if v <= 600 else "Exceeds")

        alk = rec.get("Total Alkalinity (mg/L as CaCO3)")
        if pd.notna(alk):
            v = float(alk)
            ev["Alkalinity_State"] = "Acceptable" if v <= 200 else ("Permissible" if v <= 600 else "Exceeds")

        return ev

    def _ensure_fitted(self) -> None:
        status = self.data_manager.get_data_status()
        gen = status["cache_generation"]
        if self._disc_df is not None and self._cache_gen == gen:
            return

        df = self.data_manager._require_wq().dataframe
        cols = list(self.BN_COLUMNS.keys())
        sub = df[cols].dropna().copy()
        sub = sub.loc[sub["Water_Type"].isin(["Groundwater", "Surface water"])]

        discretized_rows = [self._discretize_row(r) for r in sub.to_dict(orient="records")]
        self._disc_df = pd.DataFrame(discretized_rows).dropna().reset_index(drop=True)
        self._trained_rows = int(len(self._disc_df))
        self._cache_gen = gen

    def _infer_with_pgmpy(self, observed_evidence: Dict[str, str]) -> Optional[Dict[str, Dict[str, float]]]:
        try:
            from pgmpy.estimators import BayesianEstimator
            from pgmpy.inference import VariableElimination
            from pgmpy.models import DiscreteBayesianNetwork

            model = DiscreteBayesianNetwork(self.EDGES)
            cpds = BayesianEstimator(model, self._disc_df).get_parameters(
                prior_type="BDeu", equivalent_sample_size=10
            )
            model.add_cpds(*cpds)
            inf = VariableElimination(model)
            out: Dict[str, Dict[str, float]] = {}
            for node in model.nodes():
                if node not in observed_evidence:
                    q = inf.query(variables=[node], evidence=observed_evidence, show_progress=False)
                    out[node] = {str(st): round(float(val), 4) for st, val in zip(q.state_names[node], q.values)}
            self._backend_used = "pgmpy_variable_elimination"
            return out
        except (ImportError, OSError):
            return None

    def _infer_pure_numpy(self, observed_evidence: Dict[str, str], ess: float = 10.0) -> Dict[str, Dict[str, float]]:
        """Exact empirical + BDeu smoothed posterior inference over complete-case data."""
        assert self._disc_df is not None
        df = self._disc_df
        mask = pd.Series(True, index=df.index)
        for k, v in observed_evidence.items():
            if k in df.columns:
                mask &= df[k] == v

        sub = df.loc[mask]
        out: Dict[str, Dict[str, float]] = {}
        for node in self.BN_COLUMNS.values():
            if node in observed_evidence:
                continue
            states = sorted(df[node].unique().tolist())
            k_states = max(1, len(states))
            alpha = ess / k_states
            n_match = len(sub)
            probs = {}
            for st in states:
                cnt = int((sub[node] == st).sum()) if n_match > 0 else 0
                probs[st] = round((cnt + alpha) / (n_match + ess), 4)
            out[node] = probs
        self._backend_used = "pure_numpy_bdeu_fallback"
        return out

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        custom_evidence: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        self._ensure_fitted()
        observed_evidence: Dict[str, str] = {}
        resolved_sid = source_id
        resolved_obs = observation_id

        if source_id is not None or observation_id is not None:
            engine = WaterQualityAssessmentEngine(self.data_manager)
            rec = engine._get_target_record(source_id=source_id, observation_id=observation_id)
            resolved_sid = rec["source_id"]
            resolved_obs = rec["row_index"]
            raw_for_disc = {"Water_Type": rec.get("water_type"), **rec["measurements"]}
            observed_evidence = self._discretize_row(raw_for_disc)

        valid_nodes = set(self.BN_COLUMNS.values())
        if custom_evidence:
            for k, v in custom_evidence.items():
                if k in valid_nodes:
                    observed_evidence[k] = v

        inferred_posteriors = self._infer_with_pgmpy(observed_evidence)
        if inferred_posteriors is None:
            inferred_posteriors = self._infer_pure_numpy(observed_evidence)

        return {
            "algorithm": "Bayesian Network",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": resolved_sid,
            "observation_id": resolved_obs,
            "result": {
                "inference_backend": self._backend_used,
                "complete_case_rows_used_for_cpt": self._trained_rows,
                "network_edges": self.EDGES,
                "observed_evidence": observed_evidence,
                "inferred_posterior_probabilities": inferred_posteriors,
            },
            "evidence_and_explanations": [
                f"Learned from {self._trained_rows} complete-case records with BDeu smoothing (ESS=10).",
                f"Observed states ({len(observed_evidence)} nodes) are held fixed; posteriors are inferred for {len(inferred_posteriors)} unobserved nodes.",
            ],
            "limitations_and_warnings": [
                "Sparse parameters (>85% missingness such as Fecal Coliform, Arsenic, Cadmium, Mercury, DO, BOD) are excluded to avoid fabricated probabilities.",
                "Inferred probabilities reflect statistical associations in Karnataka monitoring data, not causal or laboratory confirmation.",
            ],
        }
