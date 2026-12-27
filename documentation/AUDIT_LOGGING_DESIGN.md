# Audit Logging Design — AquaSense AI (Phase 8)

**Table**: `audit_logs` in SQLite (`backend/app/repositories/sqlite_store.py`)

## Recorded Events & Fields
Records: `login` (success & failed), `logout`, `change_password`, `bootstrap_admin_*`, `create_user`, `update_user`, `reset_user_password`, `activate_user`, `deactivate_user`, `add_water_quality_record`, `edit_water_quality_record`, `delete_water_quality_record`, `add_*_column`, `add/edit/delete_purification_record`, `manual_backup`, and `restore_backup`.

Each entry stores `audit_id`, `user_id`, `username`, `user_role`, `operation`, `dataset`, `record_id`, `changed_fields`, `previous_values`, `new_values`, `timestamp`, `version_before`, `version_after`, and `result`. Passwords, hashes, and tokens are never logged.
