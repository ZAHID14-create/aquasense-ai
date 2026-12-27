# XGBoost Design — Algorithm 8

**Module**: `app/services/ai/xgboost_pipeline.py` (`XGBoostService`, `xgb-v1.0.0`)  
**Endpoint**: `POST /api/ai/xgboost`  
**Metadata File**: `backend/app/data/models_meta/xgboost_meta.json`

## 1. Pipeline & Leakage Prevention
- **Native Missingness**: `XGBClassifier` handles `NaN` natively without synthetic imputation.
- **Source-Aware Splitting & Early Stopping**: `source_aware_train_val_test_split()` grouped by `source_id`, with `early_stopping_rounds=15` evaluated on the validation fold and `scale_pos_weight` computed from training class counts only.

## 2. Observed Results (`target="chloride_high"`, Disjoint 9 Features)
- **Splits**: Train = `1,233` (`0`: 981, `1`: 252), Validation = `284` (`0`: 230, `1`: 54), Test = `379` (`0`: 300, `1`: 79); `scale_pos_weight = 3.893`.
- **Validation**: Accuracy = `0.9613`, F1 (weighted) = `0.9619`, F1 (macro) = `0.9392`, Confusion Matrix = `[[222, 8], [3, 51]]`.
- **Test**: Accuracy = `0.9208`, F1 (weighted) = `0.9201`, F1 (macro) = `0.8778`, Confusion Matrix = `[[287, 13], [17, 62]]`.
- **Top Gain Importances**: `Electric Conductivity (I 1/4 S/cm)` (`0.4056`), `Sodium (mg/L)` (`0.2015`), `Total Hardness` (`0.0778`).
- **SHAP Explainability**: `unavailable` on this host due to Windows Application Control blocking `numba._fast_dict`.
