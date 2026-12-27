# Phase 6 API Documentation — AquaSense AI (V2)

Base URL: `http://127.0.0.1:8000/api`

---

## 1. Purification Recommendation Endpoints
- `POST /api/purification/recommendations/source/{source_id}` (body: `{"water_use_category": "drinking_water", "scale": "community"}`) — Generates structured treatment recommendations, compatibility/sequencing notes, and dataset versions.
- `POST /api/purification/recommendations/observation/{observation_id}` — Same workflow for an observation row index.
- `GET /api/purification/methods` — Lists the 90 purification method/substance entries from the audited CSV.
- `GET /api/purification/parameters` — Lists all 90 parameter criteria flags.
- `GET /api/purification/recommendations/{recommendation_id}` — Retrieves cached recommendation if still valid for the active `cache_generation` (`404` if invalidated or missing).

## 2. Alternative Water-Source Endpoints
- `GET /api/alternatives/categories` — Returns the 4 independent water-use categories.
- `POST /api/alternatives/source/{source_id}` (body: `{"water_use_category": "drinking_water", "max_results": 10}`) — Returns same-district ranked alternatives with Haversine distance (`km`), completeness, reasons, and limitations.
- `GET /api/alternatives/source/{source_id}/map?water_use_category=drinking_water` — Returns map-ready selected source and ranked alternative markers.
- `GET /api/alternatives/source/{source_id}/comparison?water_use_category=drinking_water` — Returns side-by-side comparison payload.
