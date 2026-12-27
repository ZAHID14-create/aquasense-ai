# Correlation Analysis — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/correlation_pca_service.py` (`CorrelationPCAService`)  
**Endpoint**: `GET /api/analytics/correlation`

## 1. Implementation
- Supports both **Spearman** (`?method=spearman`, default — robust to skewness/outliers) and **Pearson** (`?method=pearson`) correlation over 11 core hydrogeochemical parameters (`pH`, `EC µS/cm`, `Ca`, `Mg`, `Na`, `SO4`, `HCO3`, `Total Hardness`, `Total Alkalinity`, `Chloride`, `TDS`).
- Enforces `min_periods=10` and returns pairwise **`sample_count`** alongside every correlation coefficient in `heatmap_pairs` for Recharts heatmap rendering.
- Supports `?water_type=` and `?district=` stratification.

## 2. Scientific Guardrails
- Explicitly warns that **correlation does not imply causation**.
- Warns when mixed water types (`Groundwater` + `Surface water`) or geographic differences may confound correlations.
