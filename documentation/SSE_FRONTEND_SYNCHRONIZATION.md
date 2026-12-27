# SSE & Frontend Live Synchronization — AquaSense AI (Phase 9)

## 1. Extended SSE Event Types
`GET /api/data/events` (`DataEventBus`) broadcasts structured events without secrets/tokens:
- `dataset_updated`
- `dataset_validation_completed` / `dataset_validation_failed`
- `assessment_updated`
- `analytics_updated`
- `map_updated`
- `recommendations_updated`
- `alternatives_updated`
- `model_training_started` / `model_training_completed` / `model_training_failed` / `model_version_approved`
- `knowledge_index_updated` / `knowledge_index_failed`
- `synchronization_completed` / `synchronization_failed`

## 2. Targeted Component Refresh & Reconnection Recovery
- `subscribeToDataEvents()` (`frontend/src/services/api.ts`) subscribes to all Phase 9 SSE events.
- `App.tsx` increments `syncTrigger`, refreshes map/source data on spatial/assessment updates without a full-page reload, keeps `selectedSource` synchronized, and displays live `Dataset vX · PUR vY · RAG vZ` + stale badges in the header.
- On SSE interruption and subsequent reconnection (`hadDisconnect`), `subscribeToDataEvents()` emits `reconnected_recovery` so `App.tsx` automatically fetches `/api/water-quality/map-sources` and `/api/sync/status` to recover any missed updates.
