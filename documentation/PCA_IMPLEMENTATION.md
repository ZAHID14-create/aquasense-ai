# Principal Component Analysis (PCA) — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/correlation_pca_service.py` (`get_pca`)  
**Endpoint**: `GET /api/analytics/pca`

## 1. Methodology
- Exploratory statistical dimensionality reduction (explicitly **not** a 9th selected AI algorithm).
- Uses Z-score standardization (`mean=0, std=1`) over complete cases of the 10 core hydrochemical features (`pH`, `EC µS/cm`, `Ca`, `Mg`, `Na`, `SO4`, `HCO3`, `Total Hardness`, `Total Alkalinity`, `Chloride`), stratified by `water_type` (default `"Groundwater"`, `n=1,580` complete cases).
- Returns `explained_variance_ratio`, `cumulative_explained_variance`, `loadings` (`PC1`–`PC3`), and 2D/3D `scores_sample` for frontend visualization.

## 2. Guardrails
- PCA components are linear combinations of standardized hydrochemical variables and must **not** be interpreted as individual contaminants or safety categories.
