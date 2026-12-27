# Machine Learning Analysis & K-Means Diagnostics — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/outlier_ml_service.py`  
**Endpoints**: `GET /api/analytics/clusters`, `GET /api/analytics/model-evaluation`

---

## 1. Supervised ML Integration (Random Forest & XGBoost)
Both models use source-aware `GroupShuffleSplit` (`_source_id`), train-only preprocessing, and saved metadata in `backend/app/data/models_meta/`:
- **Random Forest (`rf-v1.0.0`, target=`water_type`)**: Train `1,302`, Val `301` (`acc=0.9934`, `f1_macro=0.9269`), Test `401` (`acc=0.9975`, `f1_macro=0.9609`, CM `[[394, 0], [1, 6]]`). Top feature: `Electric Conductivity (I 1/4 S/cm)` (`0.4534`).
- **XGBoost (`xgb-v1.0.0`, target=`chloride_high`, 9 disjoint features)**: Train `1,233`, Val `284` (`acc=0.9613`, `f1_macro=0.9392`), Test `379` (`acc=0.9208`, `f1_macro=0.8778`, CM `[[287, 13], [17, 62]]`). Top feature: `Electric Conductivity (I 1/4 S/cm)` (`0.4056`).
- **Disclaimer**: Experimental predictions only; predicting `water_type` or `chloride_high` does not establish drinking-water safety.

---

## 2. Investigation of the `0.9630` K-Means Silhouette Score
Under `RobustScaler` on `1,580` complete-case `Groundwater` stations (`k=2`):
- **Cluster 0**: `n = 1,579` (typical groundwater medians: `Sulphate = 52.0 mg/L`)
- **Cluster 1**: `n = 1` (single extreme outlier: `Sulphate = 8,598.0 mg/L`)

Because `8,598.0 mg/L` sits `> 100 IQRs` away from the remaining `1,579` points on linear `RobustScaler`, K-Means at `k=2` isolates that single station into its own singleton cluster, inflating the Silhouette score to `0.9630`. `GET /api/analytics/clusters` also computes a `log1p + Z-score` comparison across `k=2..5` to expose this scale/outlier artifact transparently.
