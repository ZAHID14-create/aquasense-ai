# Descriptive Statistics — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/eda_service.py` (`EDAService`)  
**Endpoints**: `/api/analytics/parameter-statistics`, `/district-statistics`, `/source-statistics`

## 1. Calculation Policy
For every valid numerical parameter, `EDAService` computes:
- `valid_count`, `missing_count`, `zero_count` (legitimate zeros kept distinct from `NaN` and never excluded globally)
- `mean`, `median`, `std` (sample SD, `ddof=1`), `min`, `max`, `q1`, `q3`, `iqr`
- Displayed values are rounded to 2 decimal places (`_round2`).
- When `valid_count == 0` (e.g., `Potential of Hydrogen (pH)` under `Suspended sediments`), returns `status: "unavailable"` and `"-"` instead of `0`.

## 2. Filtering & Granularity
- Supports `district`, `water_type`, `agency`, `source_id`, and `parameter` filters.
- Note: `date_range` filtering is not active because `CLE_combined_water_quality_by_d` has no sampling-date column (`has_sampling_date_column: false`).
