"""Algorithm 8: XGBoost pipeline with native missingness handling and SHAP."""

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from app.services.ai.data_integration import AIDataIntegrationService
from app.services.ai.ml_common import (
    compute_classification_metrics,
    prepare_supervised_dataset,
    save_model_metadata,
    source_aware_train_val_test_split,
)
from app.services.data_manager import CentralDataManager


class XGBoostService:
    """Experimental XGBoost classifier handling native NaN values and SHAP explanations."""

    MODEL_VERSION = "xgb-v1.0.0"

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

        # Compute class-imbalance scale_pos_weight from training fold only
        neg_cnt = int((y_train == 0).sum())
        pos_cnt = int((y_train == 1).sum())
        scale_pos = float(neg_cnt / max(1, pos_cnt))

        model = XGBClassifier(
            n_estimators=150,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.85,
            colsample_bytree=0.85,
            scale_pos_weight=scale_pos,
            eval_metric="logloss",
            early_stopping_rounds=15,
            random_state=42,
            n_jobs=1,
        )
        model.fit(
            X_train,
            y_train,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )

        val_metrics = compute_classification_metrics(y_val, model.predict(X_val))
        test_metrics = compute_classification_metrics(y_test, model.predict(X_test))

        gain_imp = {
            f: round(float(imp), 4)
            for f, imp in sorted(zip(features, model.feature_importances_), key=lambda x: -x[1])
        }

        shap_importance: Dict[str, float] = {}
        shap_status = "skipped"
        if compute_shap and not getattr(self.data_manager.settings, "enable_shap", True):
            shap_status = "disabled_in_environment"
        elif compute_shap:
            try:
                import shap

                explainer = shap.TreeExplainer(model)
                sample_X = X_test.iloc[: min(100, len(X_test))]
                sv = explainer.shap_values(sample_X)
                mean_abs = np.mean(np.abs(np.asarray(sv)), axis=0)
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
            row_df = pd.DataFrame([row_vals])[features]
            pred_idx = int(model.predict(row_df)[0])
            probs = model.predict_proba(row_df)[0]
            prob_map = {
                meta["class_names"].get(str(i), str(i)): round(float(probs[i]), 4)
                for i in range(len(probs))
            }
            source_prediction = {
                "station": ctx["station"],
                "district": ctx["district"],
                "water_type": ctx["water_type"],
                "predicted_class": meta["class_names"].get(str(pred_idx), str(pred_idx)),
                "prediction_probability_positive": round(float(probs[1]), 4) if len(probs) > 1 else None,
                "prediction_probabilities": prob_map,
                "actual_measured_chloride": avail.get("Chloride (mg/L)"),
                "chloride_threshold_mg_l": 250.0 if target == "chloride_high" else None,
                "available_features_count": avail_feat_cnt,
                "total_features_count": len(features),
                "insufficient_features": avail_feat_cnt < 2,
            }

        result_payload = {
            "target": target,
            "class_names": meta["class_names"],
            "split_sizes": {"train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test))},
            "class_distribution": class_dist,
            "scale_pos_weight": round(scale_pos, 3),
            "validation_metrics": val_metrics,
            "test_metrics": test_metrics,
            "feature_importance_gain": gain_imp,
            "shap_status": shap_status,
            "shap_mean_abs_importance": shap_importance,
            "source_prediction": source_prediction,
        }
        wq_snap = self.data_manager._require_wq()
        save_model_metadata(
            "xgboost",
            {
                "algorithm": "XGBoost",
                "version": self.MODEL_VERSION,
                "training_dataset_version": int(wq_snap.version),
                "dataset_checksum_sha256": wq_snap.checksum_sha256,
                **{k: v for k, v in result_payload.items() if k != "source_prediction"},
            },
            meta_dir=self.data_manager.settings.models_meta_dir_path,
        )

        return {
            "algorithm": "XGBoost",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": resolved_sid,
            "observation_id": resolved_obs,
            "result": result_payload,
            "evidence_and_explanations": [
                f"Trained on {len(X_train)} rows with native NaN handling, early stopping on {len(X_val)} validation rows, evaluated on {len(X_test)} test rows (source-aware GroupShuffleSplit).",
                "SHAP TreeExplainer used solely as an explainability tool.",
                *meta["notes"],
            ],
            "limitations_and_warnings": [
                "Experimental ML model: predictions reflect statistical associations, not regulatory compliance.",
            ],
        }
