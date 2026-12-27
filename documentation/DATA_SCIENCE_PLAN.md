# Data Science Workflow Plan — AquaSense AI (V2)

This document outlines the 12-stage Data Science architecture for `CLE_combined_water_quality_by_d` (2,342 rows × 60 columns). **No models are trained and no artificial labels or fake statistics are generated in Phase 1.**

---

## 1. Twelve-Stage Data Science Pipeline

1. **Data Collection & Integration**: Load `CLE_combined_water_quality_by_d` from the supplied XLSX and reference standards from the audited CSV via configurable relative paths. Keep `Groundwater` (2,029), `Surface water` (309), and `Suspended sediments` (4) explicitly tagged.
2. **Data-Quality Assessment**: Automated profiling of missingness, unit anomalies, negative/zero flags, coordinate bounds, and row-level parameter completeness.
3. **Data Cleaning (Non-Destructive)**:
   - Preserve original raw values; apply cleaning in an explicit preprocessing view.
   - Normalize mojibake header `Electric Conductivity (I 1/4 S/cm)` → `µS/cm`.
   - Quarantine/flag suspicious unit-mixed values (`Electric Conductivity (mS/cm)` with values up to 580,461; `Arsenic` max 30.845 mg/L; `Uranium` max 1,215.72 mg/L; 40 negative `Silica` values) rather than silently altering them.
   - Never replace missing values with `0`, mean, or median in the stored dataset.
4. **Data Preprocessing**: Unit harmonization (e.g., `mS/cm` vs `µS/cm` after verification), skewed-distribution transforms (`log1p` for coliforms/EC/TDS where appropriate), and train-only scaling (`StandardScaler` / `RobustScaler`) inside CV pipelines.
5. **Exploratory Data Analysis (EDA)**:
   - Stratified distributions by `Water_Type` (CGWB Groundwater vs. CPCB/CWC Surface water) and `District` (29 districts).
   - Missingness heatmaps and co-measurement matrices (identifying which parameters are measured together).
6. **Descriptive Statistics**: Count, mean, SD, median, IQR, min, max, skewness, and exceedance rates per parameter and per district.
7. **Correlation Analysis**: Spearman rank correlation (robust to outliers and non-normality) and Pearson correlation on core hydrogeochemical ions (`pH`, `EC`, `TDS`, `Ca`, `Mg`, `Na`, `Cl`, `HCO3`, `CO3`, `SO4`, `Total Hardness`, `Total Alkalinity`).
8. **Feature Engineering**:
   - Derived hydrogeochemical indices: Ionic balance / cation-anion ratios, Sodium Adsorption Ratio (recomputed from `Na`, `Ca`, `Mg` where available to verify `Sodium Adsorption Ratio (%)`), Hardness-to-Alkalinity ratio, and Data Completeness Score (count of non-missing core parameters).
   - Geospatial features: District-level spatial context and Haversine distance to nearest major river/monitoring cluster.
9. **Dimensionality Reduction (PCA)**:
   - Apply Principal Component Analysis (PCA) **only on well-populated core parameters** (see Section 2) using standardized features, stratified by `Water_Type` (primarily Groundwater n=2,029 where major ions are ~80% complete).
   - Report explained variance ratio (scree plot), PC1/PC2 loadings (biplot), and district/cluster projections.
10. **Machine Learning**: Experimental training of Random Forest, K-Means, and XGBoost (with SHAP) on validated feature subsets and independent ground-truth labels.
11. **Model Evaluation**: Stratified $k$-fold cross-validation, confusion matrices, F1/ROC-AUC (classification), RMSE/MAE/$R^2$ (regression), and Silhouette/Davies-Bouldin scores (K-Means).
12. **Visualization & Reporting**: Interactive Recharts/Leaflet dashboards and exportable analytical reports in `reports/`.

---

## 2. Feature Classification & Statistical Viability

### 2.1 Feature Types
- **Categorical**: `State`, `District`, `Water_Type` (3 classes), `Source_Agency` (3 classes), `River`, `Local River`, `Basin`, `Tributary`, `Tehsil`, `Block`, `Village`.
- **Numerical**: 41 water-quality measurement columns (columns 18–58).
- **Geographic**: `Latitude` (11.63–18.39°N), `Longitude` (74.13–78.53°E) — 100% populated.
- **Temporal**: **None present** in `CLE_combined_water_quality_by_d` (requires schema extension in Phase 2+ when dated observations are added).

### 2.2 Parameters Suitable for Meaningful Statistical Analysis
Based on Phase 1 completeness:
- **Core High-Coverage Parameters (<35% missing — primary candidates for PCA, K-Means, Correlation, and ML)**:
  - `Potential of Hydrogen (pH)` (3.93% missing)
  - `Chloride (mg/L)` (12.43% missing)
  - `Electric Conductivity (I 1/4 S/cm)` (13.28% missing)
  - `Bicarbonate (mg/L)` (18.49% missing)
  - `Carbonate (mg/L)` (19.47% missing)
  - `Magnesium (mg/L)` (19.68% missing)
  - `Calcium (mg/L)` (19.73% missing)
  - `Sodium (mg/L)` (19.77% missing)
  - `Total Hardness (mgCaCO3/L)` (20.28% missing)
  - `Sulphate (mg/L)` (21.86% missing)
  - `Total Alkalinity (mg/L as CaCO3)` (30.91% missing)
- **Moderate-Coverage Parameters (35%–75% missing — useful for targeted/stratified analysis with zero-BDL caution)**:
  - `Silica(mg/L)` (42.40% missing; 40 negative values to flag)
  - `Total Dissolved Solids (mg/L)` (44.06% missing; 555 zeros)
  - `Arsenic (mg/L)` (54.18% missing; 1,045 zeros, unit outliers)
  - `Iron(mg/L)` (65.71% missing; 397 zeros)
  - `Uranium(mg/L)` (69.81% missing; 399 zeros, unit outliers)
  - `Phosphate(mg/L)` (73.48% missing)
- **Sparse / Agency-Specific Parameters (>85% missing — NOT suitable for global PCA/imputation; analyze within `Surface water` or `Suspended sediments` subsets only)**:
  - `BOD` (86.76% missing, CPCB/CWC surface water), `DO` (86.81% missing, surface water), `Total Coliform` (91.59%), `Amonia N` (91.63%), `Fecal Coliform` (94.28%), `Turbidity` (94.28%), heavy metals `Cd/Cr/Hg/Ni/Pb/Zn/Cu` (98.29%), `Temperature` (98.21%), `Nitrate N` (98.21%), `Manual Daily Suspended Sediments` (98.63%), `Total Solids` (99.70%), `Total Phosphorus` (99.79%).
