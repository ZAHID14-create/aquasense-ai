# Synchronization Monitor Guide — AquaSense AI (Phase 9)

**Component**: `frontend/src/components/SynchronizationMonitorPage.tsx`

## 1. Access Control
- Visible in navigation (`Sync Monitor`) only to authenticated `administrator` users.
- Read-only dataset version and live sync status indicators remain visible in the header for all users.
- Retry (`/api/sync/jobs/{job_id}/retry`) and recompute (`/api/sync/recompute/{component}`) actions are strictly enforced on the backend via `require_roles("administrator")`.

## 2. Displayed Telemetry
- Overall synchronization status (`healthy`, `syncing`, `degraded`).
- Active `water_quality_dataset_version`, `purification_dataset_version`, and `rag_index_version`.
- Pending jobs, failed jobs, and total retry count.
- Component-by-component freshness table (`current_dataset_version`, `last_known_good_version`, `status`, `is_stale`, `calculation_timestamp`, and Admin `Recompute` action).
- AI Model Registry (`model_version`, `input_dataset_version`, `training_dataset_version`, `evaluation_status`, `deployment_status`).
- Synchronization Jobs table with Admin `Retry` action on failed jobs.
- Synchronization Event History and Dependency Registry JSON view.
