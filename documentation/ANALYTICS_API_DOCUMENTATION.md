# Analytics API Documentation — AquaSense AI (Phase 4)

Base URL: `http://127.0.0.1:8000/api/analytics`  
All endpoints include `dataset_version` so callers can verify freshness against `/api/data/status`.

| Endpoint | Purpose | Query Filters |
|---|---|---|
| `GET /overview` | 12-stage Data Science workflow status & dataset summary | — |
| `GET /data-quality` | Missingness, duplicates, unit anomalies, empty/ambiguous columns | — |
| `GET /district-distribution` | Observation, station-name, and composite source counts by district (`29/31`) | — |
| `GET /water-type-distribution` | `Groundwater` vs `Surface water` vs `Suspended sediments` | — |
| `GET /agency-distribution` | `CGWB`, `CPCB`, `CWC` breakdown | — |
| `GET /parameter-statistics` | Valid count, missing, zeros, mean, median, SD, min, max, Q1, Q3, IQR | `district`, `water_type`, `agency`, `source_id`, `parameter` |
| `GET /district-statistics` | District-level statistics for a selected parameter | `parameter` |
| `GET /source-statistics` | Statistics for a specific `source_id` (`404` if missing) | `source_id` (required) |
| `GET /distributions` | Binned histogram + box-plot quartiles + IQR outlier count | `parameter`, `water_type`, `bins` |
| `GET /correlation` | Pearson / Spearman correlation + pairwise sample counts | `method`, `water_type`, `district` |
| `GET /feature-engineering` | Feature dictionary + computed derived-feature summaries | — |
| `GET /pca` | Exploratory PCA (explained variance, cumulative variance, loadings, scores) | `water_type` |
| `GET /clusters` | K-Means clusters + `0.9630` Silhouette diagnostic (`log1p` comparison) | — |
| `GET /model-evaluation` | Saved Random Forest, XGBoost, and K-Means evaluation metrics | — |
| `GET /outliers` | Statistical IQR / Z-score outliers with explanations | `parameter`, `method`, `limit` |
