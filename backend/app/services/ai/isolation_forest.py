"""Isolation Forest anomaly detection service (NumPy Liu et al. 2008 implementation, WDAC-safe)."""

import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from app.services.ai.data_integration import AIDataIntegrationService
from app.services.data_manager import CentralDataManager, to_clean_float


def _c_factor(n: int) -> float:
    """Average path length of unsuccessful search in BST (Liu et al., 2008)."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    h = math.log(n - 1) + 0.5772156649
    return 2.0 * h - (2.0 * (n - 1) / n)


def _build_itree(
    X: np.ndarray,
    rng: np.random.Generator,
    depth: int,
    max_depth: int,
) -> Tuple[Any, ...]:
    n = X.shape[0]
    if depth >= max_depth or n <= 1:
        return ("leaf", n)
    mins = X.min(axis=0)
    maxs = X.max(axis=0)
    valid_cols = np.where((maxs - mins) > 1e-12)[0]
    if len(valid_cols) == 0:
        return ("leaf", n)
    col = int(rng.choice(valid_cols))
    split = float(rng.uniform(mins[col], maxs[col]))
    left_mask = X[:, col] < split
    return (
        "node",
        col,
        split,
        _build_itree(X[left_mask], rng, depth + 1, max_depth),
        _build_itree(X[~left_mask], rng, depth + 1, max_depth),
    )


def _path_length(x: np.ndarray, tree: Tuple[Any, ...], depth: int = 0) -> float:
    if tree[0] == "leaf":
        return float(depth) + _c_factor(int(tree[1]))
    _, col, split, left, right = tree
    if x[col] < split:
        return _path_length(x, left, depth + 1)
    return _path_length(x, right, depth + 1)


class IsolationForestService:
    """Detects multivariate statistical anomalies across measured water-quality parameters."""

    MODEL_VERSION = "iforest-v1.0.0"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        contamination: float = 0.05,
    ) -> Dict[str, Any]:
        snap = self.data_manager._require_wq()
        df = snap.dataframe
        core_features = [
            col
            for col in snap.parameter_columns
            if df[col].notna().sum() >= int(len(df) * 0.5)
        ][:12]

        if len(core_features) < 3:
            return {
                "algorithm": "Isolation Forest",
                "status": "insufficient_data",
                "model_version": self.MODEL_VERSION,
                "source_id": source_id,
                "observation_id": observation_id,
                "result": {"anomaly_detected": False, "reason": "Fewer than 3 widely measured features."},
                "evidence_and_explanations": ["Insufficient shared numeric features for multivariate Isolation Forest."],
                "limitations_and_warnings": ["Statistical anomaly detection does not indicate water safety or potability."],
            }

        sub_df = df[core_features].apply(lambda s: s.map(to_clean_float)).dropna()
        if len(sub_df) < 50:
            return {
                "algorithm": "Isolation Forest",
                "status": "insufficient_data",
                "model_version": self.MODEL_VERSION,
                "source_id": source_id,
                "observation_id": observation_id,
                "result": {"anomaly_detected": False, "reason": "Insufficient complete-case rows."},
                "evidence_and_explanations": ["Fewer than 50 complete rows available for Isolation Forest."],
                "limitations_and_warnings": ["Statistical anomaly detection does not indicate water safety or potability."],
            }

        X = sub_df.to_numpy(dtype=float)
        ctx = AIDataIntegrationService(self.data_manager).build_source_context(
            source_id=source_id, observation_id=observation_id
        )
        avail = ctx["available_measurements"]
        present = [f for f in core_features if f in avail]

        if len(present) < 3:
            return {
                "algorithm": "Isolation Forest",
                "status": "insufficient_data",
                "model_version": self.MODEL_VERSION,
                "source_id": ctx["source_id"],
                "observation_id": ctx["observation_id"],
                "result": {
                    "station": ctx["station"],
                    "district": ctx["district"],
                    "available_features_count": len(present),
                    "required_features_count": 3,
                    "is_statistical_outlier": False,
                },
                "evidence_and_explanations": [
                    f"{ctx['station']} has {len(present)} of {len(core_features)} core features; at least 3 are needed."
                ],
                "limitations_and_warnings": ["Missing measurements are preserved and not imputed for anomaly scoring."],
            }

        rng = np.random.default_rng(42)
        sample_size = min(256, len(X))
        max_depth = int(math.ceil(math.log2(max(2, sample_size))))
        n_trees = 64
        trees = []
        for _ in range(n_trees):
            idx = rng.choice(len(X), size=sample_size, replace=False)
            trees.append(_build_itree(X[idx], rng, 0, max_depth))

        c_n = _c_factor(sample_size)
        medians = np.median(X, axis=0)
        iqrs = np.maximum(np.percentile(X, 75, axis=0) - np.percentile(X, 25, axis=0), 1e-6)
        vec = np.array([avail.get(f, medians[i]) for i, f in enumerate(core_features)], dtype=float)

        avg_path = float(np.mean([_path_length(vec, t) for t in trees]))
        anomaly_score = float(2.0 ** (-avg_path / max(c_n, 1e-9)))
        is_outlier = anomaly_score >= 0.6

        deviations: List[Dict[str, Any]] = []
        for i, f in enumerate(core_features):
            if f not in avail:
                continue
            z_iqr = abs(float(avail[f]) - float(medians[i])) / float(iqrs[i])
            deviations.append({
                "parameter": f,
                "measured_value": round(float(avail[f]), 3),
                "dataset_median": round(float(medians[i]), 3),
                "iqr_deviation": round(z_iqr, 2),
            })
        deviations.sort(key=lambda d: d["iqr_deviation"], reverse=True)

        return {
            "algorithm": "Isolation Forest",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": ctx["source_id"],
            "observation_id": ctx["observation_id"],
            "result": {
                "station": ctx["station"],
                "district": ctx["district"],
                "is_statistical_outlier": is_outlier,
                "anomaly_score": round(anomaly_score, 4),
                "features_evaluated": len(present),
                "top_deviating_parameters": deviations[:5],
            },
            "evidence_and_explanations": [
                f"Isolation Forest evaluated {len(present)} measured parameters on {ctx['station']}.",
                "Statistical outlier flag indicates unusual multivariate chemistry, not regulatory non-compliance or safety.",
            ],
            "limitations_and_warnings": [
                "Multivariate anomaly detection is exploratory and does not certify potability or pollution."
            ],
        }
