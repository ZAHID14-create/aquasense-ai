# API Documentation — AquaSense AI (Phase 2)

Base URL: `http://127.0.0.1:8000/api`

---

## 1. System Endpoints

### `GET /api/health`
Returns service liveness and dataset readiness (`status: "ok" | "degraded"`, `datasets_loaded: bool`, `timestamp`).

### `GET /api/system/status`
Returns application metadata, active dataset versions, last sync timestamp, water-type counts, total unique sources (`2342`), and total purification standards (`90`).

---

## 2. Water Quality Endpoints

### `GET /api/water-quality/summary`
Returns `selected_sheet` (`CLE_combined_water_quality_by_d`), `available_sheets`, `total_rows` (`2342`), `total_columns` (`60`), `total_unique_sources` (`2342`), `district_count` (`29`), `water_type_counts`, `agency_counts`, `valid_coordinates_count` (`2342`), `missing_coordinates_count` (`0`), `has_sampling_date_column` (`false`), `flagged_anomaly_rows`, and `dataset_version`.

### `GET /api/water-quality/records`
Paginated, filterable, and sortable water-quality records.
- **Query Params**: `page` (`>=1`), `page_size` (`1..200`), `district`, `water_type`, `agency`, `search`, `sort_by` (`row_index|district|station|water_type|measured_parameters_count`), `sort_order` (`asc|desc`).
- **Response**: `pagination` metadata + `items` (each with `source_id`, metadata, `measurements` preserving `null` for missing values, and `anomaly_flags`).

### `GET /api/water-quality/sources`
Paginated, filterable, and sortable unique water sources grouped by composite `source_id`.
- **Query Params**: `page`, `page_size`, `district`, `water_type`, `agency`, `search`, `sort_by` (`station|district|water_type|source_id|observation_count|measured_parameters_count`), `sort_order`.

### `GET /api/water-quality/sources/{source_id}`
Returns source metadata, all associated observation rows, and `sampling_date_available`. Returns `404` if `source_id` does not exist.

### `GET /api/water-quality/districts`
Returns all 29 districts with `district_lgd_code`, `total_records`, `water_type_counts`, and `agency_counts`.

### `GET /api/water-quality/parameters`
Returns metadata and summary statistics for all 41 water-quality parameter columns (unit, non-missing count, missing count & percentage, min, median, max, zero count, negative count).

---

## 3. Purification Knowledge Endpoints

### `GET /api/purification/records`
Paginated, searchable list of the 90 purification reference records (`page`, `page_size`, `search`, `role`).

### `GET /api/purification/parameters`
Returns all 90 parameters with boolean flags indicating whether Drinking, Domestic (`false` for all 90), Irrigation, and Aquatic Life criteria/guidance exist.

### `GET /api/purification/summary`
Returns record/column counts, missingness (`0`), exact duplicates (`0`), criteria counts per water-use category, `domestic_display_policy: "Criteria not configured"`, and parameter-role breakdown.

---

## 4. Data Management & Sync Endpoints

### `GET /api/data/status`
Returns loaded status, active version, SHA-256 checksum, row/column counts, sheet info, `last_sync_at`, and `cache_generation` (without exposing internal filesystem paths).

### `GET /api/data/versions`
Returns chronological dataset version history (`active`, `superseded`, `validation_failed`).

### `GET /api/data/validation-report`
Returns the complete validation report for both datasets.

### `GET /api/data/events`
Server-Sent Events (`text/event-stream`) endpoint for notifying connected clients of validated data updates and heartbeats.
