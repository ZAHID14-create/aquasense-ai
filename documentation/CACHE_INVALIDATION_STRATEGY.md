# Cache Invalidation & Stale-Data Protection — AquaSense AI (Phase 9)

## 1. Cache Invalidation
- `CentralDataManager.invalidate_caches()` clears `_query_cache` and increments `_cache_generation` atomically on every validated commit and inside `SynchronizationCoordinator._compute_component()`.
- Derived services (`WaterQualityAssessmentEngine`, `EDAService`, `PurificationRecommendationService`, `AlternativeSourceService`, `CaseBasedReasoningService`) read directly from the active validated snapshot in `CentralDataManager`.

## 2. Stale-Data Protection
- `component_sync_state` tracks `current_dataset_version`, `last_known_good_version`, `config_version`, `calculation_timestamp`, `status`, and `is_stale`.
- `coordinator.get_component_freshness(component)` returns `dataset_version_used`, `latest_dataset_version`, `last_known_good_version`, `calculation_timestamp`, `processing_status`, and `is_stale`.
- `/api/analytics/overview`, `/api/ai/model-status`, `/api/assessment/source/{source_id}`, `/api/sync/status`, and `/api/sync/component-versions` expose version and staleness metadata so older results are never presented silently as current.
