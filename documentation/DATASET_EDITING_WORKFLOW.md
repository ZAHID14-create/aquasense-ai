# Transactional Dataset Editing Workflow — AquaSense AI (Phase 8)

**Module**: `backend/app/services/data_editing_service.py` (`DataEditingService`)

1. **Optimistic Concurrency Control**: Every edit/add/delete/column request must supply `expected_version`. If the active dataset version has advanced, the backend rejects the request with `409 Conflict`.
2. **Validation Gate**: Coordinates (`11.5–18.6°N`, `74.0–78.6°E`), sampling dates, district, water type, agency, numeric types, and required CSV columns are validated before commit. Blanks are never coerced to `0`.
3. **Automatic Pre-Publish Backup**: Before publishing any edit, `create_backup_snapshot()` writes a timestamped CSV snapshot to `datasets/backups/` and records metadata in SQLite.
4. **Atomic Working Storage**: Edits are written atomically (`*.tmp` → `os.replace`) to `datasets/working/`, leaving the original supplied XLSX and CSV files **100% untouched**.
5. **Automatic Synchronization**: Publishing increments dataset version, invalidates caches, re-indexes RAG on purification updates, and broadcasts SSE `dataset_updated` events.
