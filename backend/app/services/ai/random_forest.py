"""Algorithm 6: Random Forest pipeline (sklearn with XGBRFClassifier fallback under WDAC)."""

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from app.services.ai.data_integration import AIDataIntegrationService
from app.services.ai.ml_common import (
    compute_classification_metrics,
    prepare_supervised_dataset,
    save_model_metadata,
    source_aware_train_val_test_split,
)
from app.services.data_manager import CentralDataManager


class RandomForestService:
    """Experimental Random Forest classifier with train-only median imputation."""

    MODEL_VERSION = "rf-v1.0.0"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def run(
        self,
        target: str = "water_type",
        test_size: float = 0.2,
        val_size: float = 0.15,
        compute_shap: bool = True,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        X, y, groups, features, meta = prepare_supervised_dataset(self.data_manager, target=target)
        X_train, X_val, X_test, y_train, y_val, y_test = source_aware_train_val_test_split(
            X, y, groups, test_size=test_size, val_size=val_size
        )

        # Train-only median imputation in pure NumPy/Pandas
        medians = X_train.median()
        X_train_imp = X_train.fillna(medians)
        X_val_imp = X_val.fillna(medians)
        X_test_imp = X_test.fillna(medians)

        backend_used = "sklearn_random_forest"
        try:
            from sklearn.ensemble import RandomForestClassifier

            clf = RandomForestClassifier(
                n_estimators=150,
                max_depth=12,
                class_weight="balanced",
                random_state=42,
                n_jobs=1,
            )
            clf.fit(X_train_imp, y_train)
        except (ImportError, OSError):
            from xgboost import XGBRFClassifier

            backend_used = "xgboost_rf_fallback_under_wdac"
            neg_cnt = int((y_train == 0).sum())
            pos_cnt = int((y_train == 1).sum())
            clf = XGBRFClassifier(
                n_estimators=150,
                max_depth=10,
                scale_pos_weight=float(neg_cnt / max(1, pos_cnt)),
                random_state=42,
                n_jobs=1,
            )
            clf.fit(X_train_imp, y_train)

        val_metrics = compute_classification_metrics(y_val, clf.predict(X_val_imp))
        test_metrics = compute_classification_metrics(y_test, clf.predict(X_test_imp))

        feat_imp = {
            f: round(float(imp), 4)
            for f, imp in sorted(zip(features, clf.feature_importances_), key=lambda x: -x[1])
        }

        shap_importance: Dict[str, float] = {}
        shap_status = "skipped"
        if compute_shap and not getattr(self.data_manager.settings, "enable_shap", True):
            shap_status = "disabled_in_environment"
        elif compute_shap:
            try:
                import shap

                explainer = shap.TreeExplainer(clf)
                sample_X = X_test_imp.iloc[: min(100, len(X_test_imp))]
                sv = explainer.shap_values(sample_X)
                arr = np.asarray(sv)
                if arr.ndim == 3:
                    arr = arr[:, :, 1]
                elif isinstance(sv, list):
                    arr = np.asarray(sv[1])
                mean_abs = np.mean(np.abs(arr), axis=0)
                shap_importance = {
                    f: round(float(val), 4)
                    for f, val in sorted(zip(features, mean_abs), key=lambda x: -x[1])
                }
                shap_status = "completed"
            except (ImportError, OSError) as exc:
                shap_status = f"unavailable ({type(exc).__name__}: {str(exc).splitlines()[0]})"

        class_dist = {
            "train": {str(k): int(v) for k, v in y_train.value_counts().to_dict().items()},
            "validation": {str(k): int(v) for k, v in y_val.value_counts().to_dict().items()},
            "test": {str(k): int(v) for k, v in y_test.value_counts().to_dict().items()},
        }

        source_prediction: Optional[Dict[str, Any]] = None
        resolved_sid: Optional[str] = None
        resolved_obs: Optional[int] = None
        if source_id is not None or observation_id is not None:
            ctx = AIDataIntegrationService(self.data_manager).build_source_context(
                source_id=source_id, observation_id=observation_id
            )
            resolved_sid = ctx["source_id"]
            resolved_obs = ctx["observation_id"]
            avail = ctx["available_measurements"]
            row_vals = {f: avail.get(f, np.nan) for f in features}
            avail_feat_cnt = sum(1 for v in row_vals.values() if pd.notna(v))
            row_df = pd.DataFrame([row_vals])[features].fillna(medians)
            pred_idx = int(clf.predict(row_df)[0])
            probs = clf.predict_proba(row_df)[0] if hasattr(clf, "predict_proba") else None
            prob_map = (
                {
                    meta["class_names"].get(str(i), str(i)): round(float(probs[i]), 4)
                    for i in range(len(probs))
                }
                if probs is not None
                else {}
            )
            source_prediction = {
                "station": ctx["station"],
                "district": ctx["district"],
                "actual_water_type": ctx["water_type"],
                "predicted_class": meta["class_names"].get(str(pred_idx), str(pred_idx)),
                "prediction_probabilities": prob_map,
                "available_features_count": avail_feat_cnt,
                "total_features_count": len(features),
                "insufficient_features": avail_feat_cnt < 2,
            }

        result_payload = {
            "backend_used": backend_used,
            "target": target,
            "class_names": meta["class_names"],
            "split_sizes": {"train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test))},
            "class_distribution": class_dist,
            "validation_metrics": val_metrics,
            "test_metrics": test_metrics,
            "feature_importance_gini": feat_imp,
            "shap_status": shap_status,
            "shap_mean_abs_importance": shap_importance,
            "source_prediction": source_prediction,
        }
        wq_snap = self.data_manager._require_wq()
        save_model_metadata(
            "random_forest",
            {
                "algorithm": "Random Forest",
                "version": self.MODEL_VERSION,
                "training_dataset_version": int(wq_snap.version),
                "dataset_checksum_sha256": wq_snap.checksum_sha256,
                **{k: v for k, v in result_payload.items() if k != "source_prediction"},
            },
            meta_dir=self.data_manager.settings.models_meta_dir_path,
        )

        return {
            "algorithm": "Random Forest",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": resolved_sid,
            "observation_id": resolved_obs,
            "result": result_payload,
            "evidence_and_explanations": [
                f"Trained on {len(X_train)} rows, validated on {len(X_val)} rows, tested on {len(X_test)} rows using source-aware splitting ({backend_used}).",
                "Median imputation fitted strictly on training split; SHAP used solely as an explainability tool when permitted by OS policy.",
                *meta["notes"],
            ],
            "limitations_and_warnings": [
                "Experimental ML model: predictions are statistical patterns and must not replace Forward Chaining regulatory screening.",
                "Sparse parameters (>85% missingness) are excluded to avoid synthetic imputation artifacts.",
            ],
        }
