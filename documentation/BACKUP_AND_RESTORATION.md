# Backup & Restoration — AquaSense AI (Phase 8)

**Storage**: `datasets/backups/` + SQLite `dataset_backups` table  
**Endpoints**: `GET /api/admin/backups`, `POST /api/admin/backups`, `POST /api/admin/restore/{version_id}`

1. Every mutating dataset operation automatically creates a timestamped backup snapshot (`wq_v<N>_<TS>.csv` or `pur_v<N>_<TS>.csv`) with SHA-256 checksum **before** publishing changes.
2. Administrators can list backups, create manual backups, and restore any previous version (with UI confirmation).
3. **Restoration Sequence**:
   - Backs up the current active state first (so recovery is always reversible).
   - Validates the target backup file.
   - Publishes atomically, increments version number, logs `restore_backup` in `audit_logs`, re-indexes RAG if purification was restored, and emits SSE `dataset_updated`.
   - Original supplied files in `datasets/water_quality/` and `datasets/purification_knowledge/` are never overwritten.
