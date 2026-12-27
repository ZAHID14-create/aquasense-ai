# Outlier & Anomaly Analysis — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/outlier_ml_service.py` (`get_outliers`)  
**Endpoint**: `GET /api/analytics/outliers`

## 1. Detection Methods
- **IQR Method (`?method=iqr`, default)**: Flags observations outside `[Q1 - 1.5 × IQR, Q3 + 1.5 × IQR]`.
- **Z-Score Method (`?method=zscore`)**: Flags observations with `|z| > 3.0` (where `std > 0`).
- **Isolation Forest**: Excluded per project rules (not one of the eight selected AI algorithms).

## 2. Output & Caveats
Each flagged record returns `source_id`, `station`, `district`, `parameter`, `measured_value`, `unit`, `detection_method`, and `reason`.  
**Caveat**: A statistical outlier is not necessarily a polluted or unsafe measurement; it may reflect natural mineralization, sampling variance, or unit inconsistencies (e.g., `µg/L` values mixed into `mg/L`).
