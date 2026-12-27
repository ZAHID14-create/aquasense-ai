"""Regression tests for H2 (compensation), H4 (backup pruning), H5 (baseline mismatch), and restore checksums."""

import hashlib
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import pytest

from app.config.settings import Settings
from app.models.domain import DatasetVersionRecord, PurificationSnapshot
from app.repositories.file_storage import LocalFileStorage
from app.repositories.sqlite_store import SQLiteStateStore
from app.services.data_editing_service import DataEditingService
from app.services.data_manager import CentralDataManager


class _FailingDBStore(SQLiteStateStore):
    def __init__(self, db_path: Path) -> None:
        super().__init__(db_path)
        self.fail_record_backup = False
        self.fail_upsert_dataset_state = False
        self.fail_append_audit_log = False

    def record_backup(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        if self.fail_record_backup:
            raise RuntimeError("simulated DB failure on record_backup")
        return super().record_backup(*args, **kwargs)

    def upsert_dataset_state(self, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        if self.fail_upsert_dataset_state:
            raise RuntimeError("simulated DB failure on upsert_dataset_state")
        return super().upsert_dataset_state(*args, **kwargs)

    def append_audit_log(self, *args: Any, **kwargs: Any) -> str:
        if self.fail_append_audit_log:
            raise RuntimeError("simulated DB failure on append_audit_log")
        return super().append_audit_log(*args, **kwargs)


class _DeleteFailStorage(LocalFileStorage):
    def __init__(self, working_dir: Path, backup_dir: Path) -> None:
        super().__init__(working_dir, backup_dir)
        self.fail_delete = True

    def delete_backup_file(self, dataset_key: str, file_name: str) -> bool:
        if self.fail_delete:
            raise RuntimeError("simulated remote storage delete outage")
        return super().delete_backup_file(dataset_key, file_name)


def _make_pur_manager(tmp_path: Path, store: SQLiteStateStore, storage: LocalFileStorage) -> CentralDataManager:
    src_pur = Path(__file__).resolve().parents[2] / "datasets" / "purification_knowledge" / "AquaSense_AI_Master_Purification_Knowledge.csv"
    local_pur = tmp_path / "baseline_pur.csv"
    local_pur.write_bytes(src_pur.read_bytes())
    cfg = Settings(
        PURIFICATION_DATASET_PATH=str(local_pur),
        WORKING_DATASETS_DIR=str(tmp_path / "working"),
        DATASET_BACKUP_DIR=str(tmp_path / "backups"),
        SQLITE_DB_PATH=str(tmp_path / "state.db"),
        BACKUP_RETENTION_MAX=1,
        ALLOW_BASELINE_RESET=False,
    )
    dm = CentralDataManager(cfg, store=store, file_storage=storage)
    dm.sync_purification(force=True)
    return dm


def _admin_user() -> Dict[str, Any]:
    return {"id": "USR-ADM", "username": "adm", "role": "administrator"}


def test_h2_create_backup_cleans_up_storage_on_db_failure(tmp_path: Path) -> None:
    store = _FailingDBStore(tmp_path / "state.db")
    storage = LocalFileStorage(tmp_path / "working", tmp_path / "backups")
    dm = _make_pur_manager(tmp_path, store, storage)
    svc = DataEditingService(dm, store)

    store.fail_record_backup = True
    with pytest.raises(RuntimeError, match="record_backup"):
        svc.create_backup_snapshot("purification_knowledge", created_by="adm")
    # Uploaded backup file must be cleaned up when DB insert fails
    assert list((tmp_path / "backups").glob("*.csv")) == []


def test_h2_publish_compensates_working_file_and_keeps_snapshot_on_db_failure(tmp_path: Path) -> None:
    store = _FailingDBStore(tmp_path / "state.db")
    storage = LocalFileStorage(tmp_path / "working", tmp_path / "backups")
    dm = _make_pur_manager(tmp_path, store, storage)
    svc = DataEditingService(dm, store)

    orig_ver = dm._require_pur().version
    orig_df = dm._require_pur().dataframe.copy()
    modified_df = orig_df.copy()
    first_col = modified_df.columns[1]
    modified_df.iloc[0, 1] = "UPDATED_VALUE"

    # Case 1: no prior working file -> newly written working file deleted on DB failure
    store.fail_upsert_dataset_state = True
    with pytest.raises(RuntimeError, match="upsert_dataset_state"):
        svc._publish_pur_dataframe(
            modified_df, _admin_user(), "edit_record", "0", [str(first_col)], {}, {"v": "UPDATED_VALUE"}
        )
    assert dm._require_pur().version == orig_ver
    assert not (tmp_path / "working" / "purification_working.csv").exists()

    # Successful publish creates working file v2
    store.fail_upsert_dataset_state = False
    v2 = svc._publish_pur_dataframe(
        modified_df, _admin_user(), "edit_record", "0", [str(first_col)], {}, {"v": "UPDATED_VALUE"}
    )
    assert v2 == orig_ver + 1
    v2_bytes = (tmp_path / "working" / "purification_working.csv").read_bytes()

    # Case 2: audit log fails after v2 exists -> working bytes restored & snapshot remains v2
    modified_v3 = modified_df.copy()
    modified_v3.iloc[0, 1] = "SHOULD_ROLL_BACK"
    store.fail_append_audit_log = True
    with pytest.raises(RuntimeError, match="append_audit_log"):
        svc._publish_pur_dataframe(
            modified_v3, _admin_user(), "edit_record", "0", [str(first_col)], {}, {"v": "SHOULD_ROLL_BACK"}
        )
    assert dm._require_pur().version == v2
    assert (tmp_path / "working" / "purification_working.csv").read_bytes() == v2_bytes
    assert store.get_dataset_state("purification_knowledge")["version"] == v2


def test_h4_prune_preserves_db_record_when_storage_delete_fails(tmp_path: Path) -> None:
    store = SQLiteStateStore(tmp_path / "state.db")
    storage = _DeleteFailStorage(tmp_path / "working", tmp_path / "backups")
    dm = _make_pur_manager(tmp_path, store, storage)
    svc = DataEditingService(dm, store)

    b1 = svc.create_backup_snapshot("purification_knowledge", created_by="adm", notes="first")
    b2 = svc.create_backup_snapshot("purification_knowledge", created_by="adm", notes="second")
    # Retention max=1, but delete failed -> both DB records preserved for retry
    remaining = store.list_backups("purification_knowledge")
    assert {r["version_id"] for r in remaining} == {b1["version_id"], b2["version_id"]}

    # Once storage recovers, next prune removes the older record safely
    storage.fail_delete = False
    svc._prune_old_backups("purification_knowledge")
    remaining_after = store.list_backups("purification_knowledge")
    assert len(remaining_after) == 1
    assert remaining_after[0]["version_id"] == b2["version_id"]


def test_h5_baseline_checksum_mismatch_preserves_working_copy_and_restore_checksum_guard(tmp_path: Path) -> None:
    store = SQLiteStateStore(tmp_path / "state.db")
    storage = LocalFileStorage(tmp_path / "working", tmp_path / "backups")
    dm = _make_pur_manager(tmp_path, store, storage)
    svc = DataEditingService(dm, store)

    # Save edited working copy
    edited_df = dm._require_pur().dataframe.copy()
    edited_col = edited_df.columns[1]
    edited_df.iloc[0, 1] = "CLOUD_EDIT_PRESERVED"
    svc._publish_pur_dataframe(
        edited_df, _admin_user(), "edit_record", "0", [str(edited_col)], {}, {}
    )

    # Modify baseline CSV on disk to simulate updated Git baseline
    baseline_path = tmp_path / "baseline_pur.csv"
    baseline_path.write_bytes(baseline_path.read_bytes() + b"\n")

    # Restart with ALLOW_BASELINE_RESET=false -> working copy MUST be preserved!
    dm_restart = CentralDataManager(dm.settings, store=store, file_storage=storage)
    dm_restart.sync_purification(force=True)
    assert str(dm_restart._require_pur().dataframe.iloc[0, 1]) == "CLOUD_EDIT_PRESERVED"

    # Tampered backup fails SHA-256 verification on restore
    backup = store.list_backups("purification_knowledge")[0]
    b_path = tmp_path / "backups" / backup["file_name"]
    b_path.write_bytes(b_path.read_bytes() + b"\nCORRUPT")
    with pytest.raises(ValueError, match="checksum verification failed"):
        DataEditingService(dm_restart, store).restore_backup_version(backup["version_id"], _admin_user())
