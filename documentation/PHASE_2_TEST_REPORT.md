# Phase 2 Test Report — AquaSense AI (V2)

**Date**: 2026-11-27  
**Python Environment**: Python 3.11.9 (`backend/.venv`)  
**Test Runner**: `pytest 9.2.0` (`.\.venv\Scripts\python.exe -m pytest -v`)

---

## 1. Automated Test Suite Summary
- **Result**: **9 passed, 0 failed** (1 Starlette `httpx` deprecation warning) in `123.47s` (initial OneDrive `.venv` package import + full integration suite against actual datasets).

### Test Cases Executed

| Test Module | Test Name | Outcome | Verified Behaviour |
|---|---|---|---|
| `tests/test_api_endpoints.py` | `test_system_endpoints` | PASSED | `/api/health` returns `status="ok"`, `datasets_loaded=true`; `/api/system/status` returns `total_sources=2342`, `total_purification_standards=90` |
| `tests/test_api_endpoints.py` | `test_water_quality_endpoints_pagination_filtering_and_source_detail` | PASSED | `/api/water-quality/summary` (`2342`), pagination & district filter (`Bangalore Urban` = `142`), `search=Begur` (`4` matching sources: `3` `Begur` + `1` `BEGUR TANK`), `/sources/{source_id}` detail + `404` on unknown ID, `29` districts, `41` parameters |
| `tests/test_api_endpoints.py` | `test_purification_and_data_management_endpoints` | PASSED | `/api/purification/summary` (`90`, `domestic_display_policy="Criteria not configured"`), `/records`, `/parameters`, `/api/data/status`, `/versions`, `/validation-report` |
| `tests/test_api_endpoints.py` | `test_security_and_error_handling` | PASSED | `POST /api/water-quality/records` returns `405`; `page=0` returns `422`; no internal Windows username or `C:\` paths leaked |
| `tests/test_datasets_and_validation.py` | `test_datasets_load_and_primary_sheet_selected` | PASSED | Primary sheet `CLE_combined_water_quality_by_d` selected (`2342 × 60`); `Backup_261113_163642` discovered but not merged; CSV `90 × 14` with `0` missing cells and `0` duplicates |
| `tests/test_datasets_and_validation.py` | `test_missing_values_preserved_and_not_replaced_with_zero` | PASSED | `BOD` preserves `2032` missing values (`310` non-missing, `0` zeros); `Silica(mg/L)` preserves `40` negative values |
| `tests/test_datasets_and_validation.py` | `test_duplicate_detection_and_composite_source_identity` | PASSED | `0` exact duplicate rows; `2342` unique composite `source_id` values; repeated `Begur` stations in different districts receive distinct IDs |
| `tests/test_datasets_and_validation.py` | `test_coordinate_and_date_validation` | PASSED | `2342/2342` valid coordinates in Karnataka; out-of-bounds rejected; date validator accepts ISO dates and rejects invalid formats |
| `tests/test_datasets_and_validation.py` | `test_version_tracking_and_change_detection` | PASSED | Version `1` active for both datasets; `detect_changes()` returns `False` when files are unchanged |

---

## 2. Live Server Verification (`uvicorn app.main:app --host 127.0.0.1 --port 8012`)
- `GET /api/health` → **HTTP 200**: `{"status":"ok","service":"AquaSense AI","version":"2.0.0-phase2","datasets_loaded":true,...}`
- `GET /api/system/status` → **HTTP 200**: `{"water_quality_loaded":true,"purification_loaded":true,"water_quality_version":1,"purification_version":1,"water_types":{"Groundwater":2029,"Surface water":309,"Suspended sediments":4},"total_sources":2342,"total_purification_standards":90,...}`
