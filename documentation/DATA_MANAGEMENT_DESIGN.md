# Data Management Design — AquaSense AI (Phase 2)

## 1. Centralized Single Source of Truth
`CentralDataManager` (`app/services/data_manager.py`) is the sole owner of in-memory dataset snapshots (`WaterQualitySnapshot` and `PurificationSnapshot`). API routes never read Excel/CSV files directly.

## 2. Composite Water-Source Identity Strategy
Because 29 station names (e.g., `Begur`, `Gopalapura`, `GOTTIGERE LAKE`, `Haralahalli`) repeat across different districts, water types, or coordinates, `Station` alone cannot serve as a primary key.

`build_composite_source_id()` (`app/utils/source_identity.py`) computes a deterministic identifier:
- **Inputs**: `(District LGD Code, District, Water_Type, Source_Agency, Station, round(Latitude, 5), round(Longitude, 5))`
- **Format**: `KA-<WT>-<12-char SHA-256 hex>`, where `<WT>` is `GW` (Groundwater), `SW` (Surface water), `SS` (Suspended sediments), or `UNK`.
- **Result on Supplied Dataset**: **2,342** distinct composite `source_id` values across 2,342 rows (correctly separating all 4 `Begur` / `BEGUR TANK` locations).
- **Limitation**: If a future observation row at the exact same station and coordinates is added with a `Sampling_Date`, it will share the same `source_id` and appear under `observations` for that source (`observation_count > 1`). Missing identity fields are left empty rather than invented.

## 3. Validation, Missingness & Anomaly Policy
- **Primary Sheet Isolation**: Only `CLE_combined_water_quality_by_d` is loaded; `Backup_261113_163642` (212,018 rows) is never merged.
- **Missingness Preservation**: `NaN`/`None` values are preserved as `None` (`null` in JSON) and never coerced to `0`, mean, or median.
- **Non-Destructive Anomaly Flagging**: Suspicious values (e.g., `Electric Conductivity (mS/cm) > 50`, `Silica(mg/L) < 0`, `Arsenic/Uranium > 1.0 mg/L`, `Total Coliform < Fecal Coliform`) are attached to `anomaly_flags` without modifying raw values.
- **Coordinate & Date Validation**: Coordinates are checked against Karnataka's bounding box (`11.5–18.6°N`, `74.0–78.6°E`). A reusable `validate_date_value()` helper is ready for future dated observation rows.

## 4. Versioning, Last-Known-Good & Change Notification
- Every load computes a file **SHA-256 checksum** (`detect_changes()`).
- Before publishing a new snapshot, `ValidationService` validates schema, row counts, and enums. If validation fails, the event is logged as `validation_failed` and the **last-known-good snapshot** remains active.
- Publishing a new version invalidates query caches (`cache_generation += 1`) and emits events to `DataEventBus` (`/api/data/events` SSE stream).
- `BackupRepository` (`datasets/backups/`) provides timestamped snapshot creation for Phase 3+ write workflows.
