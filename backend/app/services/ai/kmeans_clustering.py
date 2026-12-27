"""Algorithm 7: K-Means exploratory clustering (pure NumPy + SVD PCA)."""

from typing import Any, Dict, List, Optional

import numpy as np

from app.services.ai.data_integration import AIDataIntegrationService
from app.services.ai.ml_common import CORE_PHYSICOCHEMICAL_FEATURES, save_model_metadata
from app.services.data_manager import CentralDataManager
from app.utils.validators import extract_unit_from_column


def _robust_scale(X: np.ndarray) -> np.ndarray:
    med = np.median(X, axis=0)
    q75 = np.percentile(X, 75, axis=0)
    q25 = np.percentile(X, 25, axis=0)
    iqr = np.where((q75 - q25) > 1e-9, (q75 - q25), 1.0)
    return (X - med) / iqr


def _kmeans_lloyd(X: np.ndarray, k: int, n_init: int = 5, max_iter: int = 100, seed: int = 42) -> np.ndarray:
    rng = np.random.RandomState(seed)
    n = X.shape[0]
    best_labels = np.zeros(n, dtype=int)
    best_inertia = np.inf

    for _ in range(n_init):
        init_idx = rng.choice(n, size=k, replace=False)
        centroids = X[init_idx].copy()
        labels = np.zeros(n, dtype=int)
        for _it in range(max_iter):
            dists = np.linalg.norm(X[:, None, :] - centroids[None, :, :], axis=2)
            new_labels = np.argmin(dists, axis=1)
            if np.array_equal(new_labels, labels):
                break
            labels = new_labels
            for c in range(k):
                pts = X[labels == c]
                if len(pts) > 0:
                    centroids[c] = pts.mean(axis=0)
        inertia = float(np.sum((X - centroids[labels]) ** 2))
        if inertia < best_inertia:
            best_inertia = inertia
            best_labels = labels.copy()
    return best_labels


def _silhouette_and_dbi(X: np.ndarray, labels: np.ndarray, k: int) -> tuple[float, float]:
    # Subsample up to 600 points for fast O(N^2) silhouette computation
    if len(X) > 600:
        rng = np.random.RandomState(42)
        idx = rng.choice(len(X), size=600, replace=False)
        Xs, ls = X[idx], labels[idx]
    else:
        Xs, ls = X, labels

    dists = np.linalg.norm(Xs[:, None, :] - Xs[None, :, :], axis=2)
    sil_vals = []
    for i in range(len(Xs)):
        ci = ls[i]
        same = ls == ci
        a = float(np.mean(dists[i, same & (np.arange(len(Xs)) != i)])) if np.sum(same) > 1 else 0.0
        b_vals = [float(np.mean(dists[i, ls == c])) for c in range(k) if c != ci and np.any(ls == c)]
        b = min(b_vals) if b_vals else 0.0
        denom = max(a, b)
        sil_vals.append((b - a) / denom if denom > 0 else 0.0)
    sil = float(np.mean(sil_vals)) if sil_vals else 0.0

    # Davies-Bouldin Index on full X
    centroids = np.array([X[labels == c].mean(axis=0) for c in range(k)])
    scatters = np.array([
        float(np.mean(np.linalg.norm(X[labels == c] - centroids[c], axis=1))) if np.any(labels == c) else 0.0
        for c in range(k)
    ])
    dbi_list = []
    for i in range(k):
        ratios = []
        for j in range(k):
            if i != j:
                d_ij = float(np.linalg.norm(centroids[i] - centroids[j]))
                ratios.append((scatters[i] + scatters[j]) / d_ij if d_ij > 1e-9 else 0.0)
        if ratios:
            dbi_list.append(max(ratios))
    dbi = float(np.mean(dbi_list)) if dbi_list else 0.0
    return sil, dbi


def _pca_2d(X: np.ndarray) -> tuple[np.ndarray, List[float]]:
    Xc = X - X.mean(axis=0)
    _, s, vt = np.linalg.svd(Xc, full_matrices=False)
    coords = Xc @ vt[:2].T
    var = (s ** 2) / max(1, (len(X) - 1))
    tot = float(np.sum(var)) or 1.0
    return coords, [round(float(var[0] / tot), 4), round(float(var[1] / tot), 4)]


class KMeansClusteringService:
    """Exploratory K-Means clustering on standardized core parameters with PCA projection."""

    MODEL_VERSION = "kmeans-v1.0.0"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def run(
        self,
        water_type_filter: Optional[str] = "Groundwater",
        k_min: int = 2,
        k_max: int = 6,
        selected_k: Optional[int] = None,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        df = self.data_manager._require_wq().dataframe.copy()
        if water_type_filter:
            df = df.loc[df["Water_Type"] == water_type_filter].copy()

        features = CORE_PHYSICOCHEMICAL_FEATURES + ["Chloride (mg/L)"]
        complete_df = df.dropna(subset=features).copy()

        if len(complete_df) < max(20, k_max + 2):
            return {
                "algorithm": "K-Means",
                "status": "unavailable",
                "model_version": self.MODEL_VERSION,
                "source_id": None,
                "observation_id": None,
                "result": {"complete_case_rows": int(len(complete_df))},
                "evidence_and_explanations": ["Insufficient complete-case rows for reliable K-Means clustering."],
                "limitations_and_warnings": ["No synthetic imputation applied for clustering."],
            }

        X_raw = complete_df[features].to_numpy(dtype=float)
        X_scaled = _robust_scale(X_raw)

        k_eval: List[Dict[str, Any]] = []
        best_k = k_min
        best_sil = -1.0
        best_labels = None

        for k in range(k_min, min(k_max, len(complete_df) - 1) + 1):
            labels = _kmeans_lloyd(X_scaled, k=k)
            sil, dbi = _silhouette_and_dbi(X_scaled, labels, k=k)
            k_eval.append({"k": k, "silhouette_score": round(sil, 4), "davies_bouldin_index": round(dbi, 4)})
            if sil > best_sil:
                best_sil = sil
                best_k = k
                best_labels = labels

        final_k = selected_k if selected_k is not None else best_k
        final_labels = best_labels if (selected_k is None and best_labels is not None) else _kmeans_lloyd(X_scaled, k=final_k)
        coords_2d, ev_ratio = _pca_2d(X_scaled)

        cluster_profiles: List[Dict[str, Any]] = []
        for cid in range(final_k):
            mask = final_labels == cid
            sub_raw = complete_df.loc[mask, features]
            cluster_profiles.append({
                "cluster_id": cid,
                "size": int(mask.sum()),
                "median_values": {f: round(float(sub_raw[f].median()), 3) for f in features},
            })

        points = [
            {
                "source_id": str(complete_df.iloc[i]["_source_id"]),
                "district": str(complete_df.iloc[i]["District"]),
                "cluster_id": int(final_labels[i]),
                "pc1": round(float(coords_2d[i, 0]), 4),
                "pc2": round(float(coords_2d[i, 1]), 4),
            }
            for i in range(min(300, len(complete_df)))
        ]

        source_cluster_assignment: Optional[Dict[str, Any]] = None
        resolved_sid: Optional[str] = None
        resolved_obs: Optional[int] = None
        if source_id is not None or observation_id is not None:
            ctx = AIDataIntegrationService(self.data_manager).build_source_context(
                source_id=source_id, observation_id=observation_id
            )
            resolved_sid = ctx["source_id"]
            resolved_obs = ctx["observation_id"]
            avail = ctx["available_measurements"]
            present_feats = [f for f in features if f in avail]
            if len(present_feats) < 4:
                source_cluster_assignment = {
                    "assignment_status": "insufficient_data",
                    "station": ctx["station"],
                    "district": ctx["district"],
                    "water_type": ctx["water_type"],
                    "available_features_count": len(present_feats),
                    "required_features_count": 4,
                    "message": (
                        f"{ctx['station']} has only {len(present_feats)} of {len(features)} core clustering parameters; "
                        "at least 4 are required for reliable cluster assignment."
                    ),
                }
            else:
                med = np.median(X_raw, axis=0)
                q75 = np.percentile(X_raw, 75, axis=0)
                q25 = np.percentile(X_raw, 25, axis=0)
                iqr = np.where((q75 - q25) > 1e-9, (q75 - q25), 1.0)
                src_vec_raw = np.array([avail.get(f, med[i]) for i, f in enumerate(features)], dtype=float)
                src_vec_scaled = (src_vec_raw - med) / iqr
                centroids_scaled = np.array([X_scaled[final_labels == c].mean(axis=0) for c in range(final_k)])
                assigned_cid = int(np.argmin(np.linalg.norm(centroids_scaled - src_vec_scaled, axis=1)))
                cluster_prof = next((cp for cp in cluster_profiles if cp["cluster_id"] == assigned_cid), None)
                cluster_medians = cluster_prof["median_values"] if cluster_prof else {}
                param_comparisons = []
                for f in present_feats:
                    s_val = round(float(avail[f]), 3)
                    c_med = cluster_medians.get(f)
                    rel = "Equal"
                    if c_med is not None:
                        if s_val > c_med * 1.05:
                            rel = "Higher than cluster median"
                        elif s_val < c_med * 0.95:
                            rel = "Lower than cluster median"
                    param_comparisons.append({
                        "parameter": f,
                        "unit": extract_unit_from_column(f) or "",
                        "source_value": s_val,
                        "cluster_median": c_med,
                        "comparison": rel,
                    })
                same_cluster_df = complete_df.loc[final_labels == assigned_cid]
                similar_in_cluster = [
                    {
                        "source_id": str(r["_source_id"]),
                        "station": str(r["Station"]),
                        "district": str(r["District"]),
                    }
                    for _, r in same_cluster_df.head(6).iterrows()
                    if str(r["_source_id"]) != resolved_sid
                ][:5]
                source_cluster_assignment = {
                    "assignment_status": "assigned",
                    "station": ctx["station"],
                    "district": ctx["district"],
                    "water_type": ctx["water_type"],
                    "assigned_cluster_id": assigned_cid,
                    "cluster_size": cluster_prof["size"] if cluster_prof else 0,
                    "available_features_count": len(present_feats),
                    "total_features_count": len(features),
                    "imputed_missing_features_count": len(features) - len(present_feats),
                    "parameter_comparisons": param_comparisons,
                    "similar_sources_in_cluster": similar_in_cluster,
                }

        result_payload = {
            "water_type_filter": water_type_filter or "All",
            "complete_case_rows": int(len(complete_df)),
            "features_used": features,
            "k_evaluation": k_eval,
            "selected_k": final_k,
            "pca_explained_variance_ratio": ev_ratio,
            "cluster_profiles": cluster_profiles,
            "source_cluster_assignment": source_cluster_assignment,
            "visualization_points_sample": points,
        }
        wq_snap = self.data_manager._require_wq()
        save_model_metadata(
            "kmeans",
            {
                "algorithm": "K-Means",
                "version": self.MODEL_VERSION,
                "training_dataset_version": int(wq_snap.version),
                "dataset_checksum_sha256": wq_snap.checksum_sha256,
                **{k: v for k, v in result_payload.items() if k not in {"visualization_points_sample", "source_cluster_assignment"}},
            },
            meta_dir=self.data_manager.settings.models_meta_dir_path,
        )

        return {
            "algorithm": "K-Means",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": resolved_sid,
            "observation_id": resolved_obs,
            "result": result_payload,
            "evidence_and_explanations": [
                f"Clustered {len(complete_df)} complete-case rows ({water_type_filter or 'All'}) using RobustScaler across {len(features)} core hydrochemical features.",
                f"Selected k={final_k} (best silhouette={round(best_sil, 4)} across k={k_min}..{k_max}).",
            ],
            "limitations_and_warnings": [
                "Clusters represent exploratory hydrochemical regimes only and must NOT be interpreted as 'safe' or 'unsafe' without Forward Chaining criteria.",
            ],
        }
