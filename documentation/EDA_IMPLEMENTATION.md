# EDA Implementation — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/eda_service.py` (`EDAService`)  
**Endpoints**: `/api/analytics/overview`, `/district-distribution`, `/water-type-distribution`, `/agency-distribution`, `/distributions`

## 1. Geographic & Structural EDA
- **Total Observations**: `2,342` | **Unique Station Names**: `2,311` | **Unique Composite Source IDs**: `2,342`.
- **District Coverage**: `29` of `31` Karnataka districts represented (`Chikkaballapura` and `Vijayanagara` are absent).
- **Water Types**: `Groundwater` (`2,029`, `86.64%`), `Surface water` (`309`, `13.19%`), `Suspended sediments` (`4`, `0.17%`).
- **Agencies**: `CGWB` (`2,029`), `CPCB` (`270`), `CWC` (`43`).
- **Parameter Availability**: `Fluoride (mg/L)` is not present in the active cleaned sheet (`CLE_combined_water_quality_by_d`); `EDAService` evaluates only the 41 parameter columns actually present.

## 2. Distribution Analysis
- Computes binned histograms (`bins=4..40`), box-plot quartiles (`min`, `Q1`, `median`, `Q3`, `max`, `IQR`), and `1.5 × IQR` outlier counts, stratified by `Groundwater` vs. `Surface water` via `?water_type=...`.
