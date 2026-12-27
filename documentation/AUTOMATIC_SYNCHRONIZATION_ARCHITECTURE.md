# Automatic Synchronization Architecture — AquaSense AI (Phase 9)

## 1. Overview
AquaSense AI (V2) uses a centralized `SynchronizationCoordinator` (`backend/app/services/sync/coordinator.py`) integrated with `CentralDataManager`, `DataEditingService`, `SQLiteStateStore`, `RAGKnowledgeService`, and `DataEventBus` to propagate validated dataset updates across all dependent backend services and connected frontend clients without manual restarts or full-page reloads.

## 2. End-to-End Flow
1. **Authorized Change**: Authenticated `authorized_editor` or `administrator` submits a mutation with `expected_version`.
2. **Validation & Concurrency Gate**: Optimistic concurrency (`409 Conflict` on version mismatch) and domain validation (`422` on invalid coordinates/fields) run before any state change. Failed validations are recorded in `sync_events` (`validation_result="failed"`) and emit `dataset_validation_failed` without advancing dataset versions.
3. **Backup & Atomic Commit**: `DataEditingService` writes a CSV snapshot to `datasets/backups/`, commits atomically to `datasets/working/`, increments the dataset version, and invalidates `CentralDataManager` caches.
4. **Durable Outbox & Dependency Jobs**: `SynchronizationCoordinator.on_dataset_committed()` records a `sync_events` row, resolves affected components via `DEPENDENCY_REGISTRY`, marks affected components `pending`/`stale` (preserving `last_known_good_version`), creates idempotent `sync_jobs` in dependency order, and executes immediate or background recomputations.
5. **SSE & Frontend Refresh**: SSE events (`dataset_updated`, `map_updated`, `assessment_updated`, `analytics_updated`, `recommendations_updated`, `alternatives_updated`, `knowledge_index_updated`, `model_training_completed`, `synchronization_failed`, etc.) trigger targeted component refreshes in the React frontend.
