# Phase 9 Synchronization API Documentation — AquaSense AI

**Router**: `backend/app/api/sync.py` (prefix `/api/sync`)

| Method | Endpoint | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/api/sync/status` | Public / Read-only | Overall sync status, dataset/RAG versions, component states, and model registry. |
| `GET` | `/api/sync/history` | Public / Read-only | Recent `sync_events` history with optional `dataset_type` filter. |
| `GET` | `/api/sync/dependencies` | Public / Read-only | Dataset-to-component dependency registry. |
| `GET` | `/api/sync/jobs` | Public / Read-only | Synchronization jobs list with optional `status` filter. |
| `GET` | `/api/sync/jobs/{job_id}` | Public / Read-only | Detailed status for a specific synchronization job. |
| `GET` | `/api/sync/dataset-versions` | Public / Read-only | Current water-quality & purification versions + version history. |
| `GET` | `/api/sync/component-versions` | Public / Read-only | Per-component freshness (`dataset_version_used`, `is_stale`, `last_known_good_version`) and model registry. |
| `GET` | `/api/sync/failures` | `administrator` | Failed jobs and failed/partial-failure events (`401`/`403` enforced). |
| `POST` | `/api/sync/jobs/{job_id}/retry` | `administrator` | Retry a failed synchronization job (`401`/`403` enforced). |
| `POST` | `/api/sync/recompute/{component}` | `administrator` | Trigger manual component recomputation or controlled ML evaluation (`401`/`403` enforced). |
| `PATCH` | `/api/data-management/columns/{dataset_key}/{column_name}` | `administrator` | Update dynamic column metadata and trigger selective sync. |
| `GET` | `/api/data/events` | Public / SSE | Extended Server-Sent Events stream for all Phase 9 synchronization events. |
