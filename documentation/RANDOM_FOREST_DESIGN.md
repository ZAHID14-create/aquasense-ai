# Random Forest Design — Algorithm 6

**Module**: `app/services/ai/random_forest.py` (`RandomForestService`, `rf-v1.0.0`)  
**Endpoint**: `POST /api/ai/random-forest`  
**Metadata File**: `backend/app/data/models_meta/random_forest_meta.json`

## 1. Target, Leakage Prevention & Preprocessing
- **Defensible Targets** (never rule-generated safety labels):
  - `water_type`: Predicts `Groundwater` (`0`) vs. `Surface water` (`1`) from 10 core physicochemical features (4 `Suspended sediments` rows excluded).
  - `chloride_high`: Predicts `Chloride > 250 mg/L` from 9 disjoint features (`Chloride` and `TDS` excluded).
- **Source-Aware Splitting**: `source_aware_train_val_test_split()` groups by composite `source_id` so observations from the same physical source never leak across train/validation/test splits.
- **Train-Only Imputation**: Median imputation is fitted strictly on `X_train` and applied to `X_val` and `X_test`.
- **Class Imbalance**: Handled via `class_weight="balanced"` (and `scale_pos_weight` in XGBoost-RF fallback if OS Application Control blocks `sklearn`).

## 2. Observed Results (`target="water_type"`, `sklearn_random_forest`)
- **Splits**: Train = `1,302` (`0`: 1,277, `1`: 25), Validation = `301` (`0`: 293, `1`: 8), Test = `401` (`0`: 394, `1`: 7).
- **Validation**: Accuracy = `0.9934`, F1 (weighted) = `0.9929`, F1 (macro) = `0.9269`, Confusion Matrix = `[[293, 0], [2, 6]]`.
- **Test**: Accuracy = `0.9975`, F1 (weighted) = `0.9974`, F1 (macro) = `0.9609`, Confusion Matrix = `[[394, 0], [1, 6]]`.
- **Top Gini Feature Importances**: `Electric Conductivity (I 1/4 S/cm)` (`0.4534`), `Chloride (mg/L)` (`0.1025`), `Total Hardness` (`0.0938`).
- **SHAP Explainability**: Attempted as an explainability tool (not a 9th algorithm); on this Windows host, `shap` reported `unavailable` because Windows Application Control blocked `numba` (`_fast_dict`).
