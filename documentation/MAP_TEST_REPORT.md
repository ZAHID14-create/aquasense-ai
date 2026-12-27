# Map Test Report — AquaSense AI (Phase 5)

**Date**: 2026-11-27

---

## 1. Frontend Automated Tests & Production Build
- **Vitest (`npm test`)**: **3 passed, 0 failed** (`src/test/map.test.tsx`, `15.78s`):
  - `validates Karnataka coordinates and excludes invalid ones`: Verified `[11.5, 18.6]` N, `[74.0, 78.6]` E bounds and exclusion of `null`/`NaN`/out-of-bounds coordinates.
  - `maps assessment statuses to exact marker colors`: Verified Green (`#16a34a`), Red (`#dc2626`), Yellow (`#eab308`), and Grey (`#64748b`).
  - `renders heading, dataset version, and source/observation counts`: Verified `"Karnataka Water Quality Map"`, `"Dataset v1"`, and `"2,311"` unique station names.
- **TypeScript + Vite Production Build (`npm run build`)**: **Passed** (`tsc -b && vite build`, `1695 modules transformed`, built in `5.90s`, zero warnings).

---

## 2. Backend Automated Tests (`pytest -v`)
- **Result**: **19 passed, 0 failed** in `91.26s` (`0:01:31`), including `GET /api/water-quality/map-sources` (`total_observations=2342`, `unique_station_names=2311`, `unique_composite_sources=2342`, `excluded_invalid_coordinates_count=0`, `len(items)=2342`).

---

## 3. Live Vite-to-FastAPI Proxy Verification
- `GET http://127.0.0.1:5173/` → **HTTP 200** (`len=633`).
- `GET http://127.0.0.1:5173/api/water-quality/map-sources` → **HTTP 200** (`total_obs=2342`, `unique_sources=2342`, `map_count=2342`, `ver=1`).

---

## 4. Chrome DevTools Browser Screenshot Status
- Automated headless Chrome screenshot capture via Chrome DevTools MCP could not attach on this host because Chrome remote debugging was not enabled (`DevToolsActivePort` missing). Visual inspection can be performed directly in Chrome at `http://127.0.0.1:5173` using the startup instructions in `PHASE_5_COMPLETION_REPORT.md`.
