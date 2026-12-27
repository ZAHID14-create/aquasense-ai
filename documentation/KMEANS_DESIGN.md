# K-Means Clustering Design — Algorithm 7

**Module**: `app/services/ai/kmeans_clustering.py` (`KMeansClusteringService`, `kmeans-v1.0.0`)  
**Endpoint**: `POST /api/ai/k-means`  
**Metadata File**: `backend/app/data/models_meta/kmeans_meta.json`

## 1. Methodology
- **Stratification**: Separates `Groundwater` and `Surface water` via `water_type_filter` (default `"Groundwater"`).
- **Missingness & Normalization**: Uses complete cases across 10 core hydrochemical features (no synthetic imputation) normalized with `RobustScaler` (median/IQR).
- **Cluster Selection**: Evaluates $k \in [k_{\min}, k_{\max}]$ using **Silhouette Score** and **Davies-Bouldin Index**, plus 2D SVD **PCA** projection coordinates (`visualization_points_sample`) for future frontend consumption.
- **Safety Disclaimer**: Clusters represent exploratory hydrochemical regimes only and are **never** labeled as safe or unsafe.

## 2. Observed Results (`water_type_filter="Groundwater"`, 1,580 Complete Cases)
- $k=2$: Silhouette = `0.9630`, Davies-Bouldin = `0.0255` (selected)
- $k=3$: Silhouette = `0.5123`, Davies-Bouldin = `0.7289`
- $k=4$: Silhouette = `0.3115`, Davies-Bouldin = `0.8325`
- **PCA Explained Variance Ratio**: `[0.6220, 0.2029]` (82.49% in 2D).
- **Cluster Profiles ($k=2$)**: Cluster 0 (`n = 1,579`, typical groundwater medians: `pH=8.148`, `EC=996.7`, `Sulphate=52.0`) vs. Cluster 1 (`n = 1`, extreme `Sulphate=8598.0 mg/L` outlier).
