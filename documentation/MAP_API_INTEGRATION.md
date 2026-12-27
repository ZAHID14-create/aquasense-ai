# Map API Integration — AquaSense AI (Phase 5)

**Frontend Client**: `frontend/src/services/api.ts` (Axios + Vite `/api` proxy to `http://127.0.0.1:8000`)

## 1. Bulk Map Endpoint (Eliminating N+1 Requests)
- **`GET /api/water-quality/map-sources`**: Returns all `2,342` map-ready composite sources in a single cached response, including `dataset_version`, `cache_generation`, `last_sync_at`, `total_observations` (`2,342`), `unique_station_names` (`2,311`), `unique_composite_sources` (`2,342`), `unique_coordinate_pairs`, `excluded_invalid_coordinates_count` (`0`), and pre-computed `category_statuses` across all four water-use categories.

## 2. Source Inspection & Dynamic SSE Refresh
- **`GET /api/water-quality/sources/{source_id}`**: Loads raw measurements, units, anomaly flags, and observation list on marker click.
- **`POST /api/assessment/source/{source_id}`**: Runs full four-category assessment with parameter-level coverage and exceedances.
- **`POST /api/ai/forward-chaining`**: Runs Forward Chaining rule inference for the selected source.
- **`POST /api/ai/constraint-satisfaction`**: Retrieves verified CSV purification guidance without inventing dosages.
- **`GET /api/data/events`**: Subscribed via `EventSource` (`subscribeToDataEvents`) to automatically refresh map data when validated datasets update.
