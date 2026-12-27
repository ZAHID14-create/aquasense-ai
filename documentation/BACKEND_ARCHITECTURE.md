# Backend Architecture — AquaSense AI (Phase 2)

## 1. Technology Stack
- **Runtime**: Python 3.11.9 (`.venv` under `backend/.venv`)
- **Web Framework**: FastAPI + Uvicorn (ASGI)
- **Data & Validation**: Pandas, NumPy, OpenPyXL (streaming `read_only=True` XLSX reader), Pydantic v2, Pydantic Settings
- **Testing**: Pytest + FastAPI `TestClient` (`httpx`)

## 2. Modular Package Structure (`backend/app/`)
- `main.py`: FastAPI application factory, lifespan startup/shutdown, CORS configuration, middleware registration, and router mounting under `/api`.
- `config/settings.py`: Environment-driven `Settings` resolving relative dataset and backup paths dynamically without hardcoded usernames.
- `models/domain.py`: Internal dataclasses (`WaterQualitySnapshot`, `PurificationSnapshot`, `DatasetVersionRecord`).
- `schemas/`: Pydantic response models (`common.py`, `water_quality.py`, `purification.py`, `data_management.py`).
- `repositories/`:
  - `water_quality_repo.py`: Discovers XLSX sheets, reads **only** `CLE_combined_water_quality_by_d` (never merging `Backup_261113_163642`), preserves `NaN` as missing (`None` in JSON), computes SHA-256 checksums, attaches composite `source_id`, coordinate validation flags, and anomaly flags.
  - `purification_repo.py`: Loads `Karnataka_Water_Purification_Reference_Standards_Audited.csv` without altering thresholds.
  - `backup_repo.py`: Timestamped backup and listing foundation under `datasets/backups/`.
- `services/`:
  - `data_manager.py`: Thread-safe `CentralDataManager` acting as the single source of truth for both datasets, version history, change detection, cache invalidation, and query/filter/pagination/sorting operations.
  - `validation_service.py`: Produces structured validation reports (missingness, duplicates, coordinates, districts, water types, agencies, anomaly counts).
  - `event_bus.py`: Async pub/sub `DataEventBus` powering Server-Sent Events (`/api/data/events`).
- `api/`: Route handlers separated from data access (`system.py`, `water_quality.py`, `purification.py`, `data_management.py`, `deps.py`).
- `middleware/`: `error_handler.py` (safe JSON errors with no internal paths/tracebacks) and `security_headers.py`.
- `utils/`: `source_identity.py`, `validators.py`, `logging_config.py` (structured JSON logging).

## 3. Security Foundations
- Read-only public API in Phase 2 (`allow_methods=["GET"]`; `POST`/`PUT`/`DELETE` rejected with 405).
- No internal file paths, Windows usernames, or stack traces exposed in API responses.
- Defensive HTTP headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`).
