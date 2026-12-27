# Transactional Event Publishing (SQLite Outbox) — AquaSense AI (Phase 9)

## 1. SQLite Transactional Outbox
To guarantee committed dataset updates are never lost between commit and SSE publication:
- `SQLiteStateStore` (`backend/app/repositories/sqlite_store.py`) persists `sync_events` with `outbox_published = 0` and unique `idempotency_key`.
- `SynchronizationCoordinator.on_dataset_committed()` publishes SSE events (`dataset_validation_completed`, `dataset_updated`) and marks `outbox_published = 1` with `outbox_published_at`.
- Each downstream component job in `sync_jobs` has a unique `idempotency_key` (`{event_id}:{component}:{target_version}`) preventing duplicate execution.

## 2. Startup Recovery
During FastAPI lifespan startup (`backend/app/main.py`), `coordinator.recover_pending_work()` queries:
- `sync_events` where `outbox_published = 0 AND validation_result = 'passed'` and republishes them.
- `sync_jobs` stuck in `queued` or `running` and executes them idempotently.
