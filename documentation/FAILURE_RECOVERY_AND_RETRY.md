# Failure Recovery and Retry — AquaSense AI (Phase 9)

## 1. Last-Known-Good (LKG) Preservation
- When a component synchronization job fails inside `SynchronizationCoordinator._execute_job()`, the exception is caught and logged.
- `sync_jobs` records `status="failed"`, `error_message`, and increments `retry_count`.
- `component_sync_state` preserves `last_known_good_version`, sets `status="failed"`, and flags `is_stale=True` so stale results are never silently presented as current.

## 2. Administrator Retry & Manual Recompute
- `POST /api/sync/jobs/{job_id}/retry` (administrator-only) resets a failed job to `queued` and re-executes `_execute_job()`.
- `POST /api/sync/recompute/{component}` (administrator-only) triggers controlled recomputation (or controlled ML retraining comparison for `ai_random_forest` / `ai_xgboost`).

## 3. Restart Recovery
On backend startup, `coordinator.recover_pending_work()` replays unpublished `sync_events` (`outbox_published=0`) and re-executes any interrupted `queued`/`running` jobs idempotently.
