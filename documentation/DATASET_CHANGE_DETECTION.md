# Dataset Change Detection — AquaSense AI (Phase 9)

## 1. Detected Operations
Both `water_quality` and `purification_knowledge` datasets emit structured change events for:
- `add_record` (new water-quality or purification record)
- `edit_record` (modified measurements, metadata, or purification guidance)
- `delete_record` (administrator-only record deletion)
- `add_column` (dynamic schema extension)
- `update_column_metadata` (administrator dynamic column metadata update)
- `restore_dataset` (administrator backup restoration)
- `manual_recompute` (administrator-triggered component recomputation)

## 2. Change Event Payload (`sync_events`)
Each recorded event persists:
- `event_id` (`EVT-...`)
- `dataset_type` (`water_quality` | `purification_knowledge`)
- `operation`
- `affected_record_ids`
- `affected_fields`
- `version_before` and `version_after`
- `actor_id` and `actor_username`
- `timestamp` (UTC ISO-8601)
- `validation_result` (`passed` | `failed`) and `validation_error`
- `sync_status` (`pending` | `in_progress` | `completed` | `partial_failure` | `failed`)
- `outbox_published` and `idempotency_key`
