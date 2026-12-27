"""Tests for local and Supabase Storage adapters and bounded backup retention."""

from pathlib import Path
from typing import Dict

import httpx
import pytest

from app.config.settings import Settings
from app.repositories.file_storage import (
    LocalFileStorage,
    SupabaseFileStorage,
    create_file_storage,
)


def test_factory_selects_local_or_supabase(tmp_path: Path) -> None:
    local_cfg = Settings(
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
        WORKING_DATASETS_DIR=str(tmp_path / "working"),
        DATASET_BACKUP_DIR=str(tmp_path / "backups"),
    )
    local_store = create_file_storage(local_cfg)
    assert isinstance(local_store, LocalFileStorage)
    assert local_store.is_remote is False

    supa_cfg = Settings(
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="test-service-role-key-not-real",
        SUPABASE_STORAGE_BUCKET="aquasense-datasets",
        WORKING_DATASETS_DIR=str(tmp_path / "working"),
        DATASET_BACKUP_DIR=str(tmp_path / "backups"),
    )
    supa_store = create_file_storage(supa_cfg)
    assert isinstance(supa_store, SupabaseFileStorage)
    assert supa_store.is_remote is True
    supa_store.close()


def test_local_file_storage_roundtrip(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "working", tmp_path / "backups")
    wp = storage.save_working_bytes("water_quality_working.csv", b"a,b\n1,2\n")
    assert wp.exists()
    assert storage.ensure_working_file("water_quality_working.csv") == wp
    assert storage.ensure_working_file("missing.csv") is None

    bp = storage.save_backup_bytes("water_quality", "wq_v1.csv", b"a,b\n1,2\n")
    assert bp.exists()
    assert storage.ensure_backup_file("water_quality", "wq_v1.csv") == bp
    assert storage.delete_backup_file("water_quality", "wq_v1.csv") is True
    assert storage.delete_backup_file("water_quality", "wq_v1.csv") is False


def test_supabase_file_storage_upload_download_delete_and_error_redaction(tmp_path: Path) -> None:
    objects: Dict[str, bytes] = {}
    secret_key = "SUPER_SECRET_SERVICE_ROLE_VALUE"
    captured_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("Authorization", ""))
        key = request.url.path.split("/storage/v1/object/aquasense-datasets/", 1)[-1]
        if request.method == "POST":
            if key.endswith("fail.csv"):
                return httpx.Response(500, text="internal failure")
            objects[key] = request.content
            return httpx.Response(200, json={"Key": key})
        if request.method == "GET":
            if key not in objects:
                return httpx.Response(404, json={"error": "not_found"})
            return httpx.Response(200, content=objects[key])
        if request.method == "DELETE":
            if key not in objects:
                return httpx.Response(404, json={"error": "not_found"})
            objects.pop(key)
            return httpx.Response(200, json={"message": "deleted"})
        return httpx.Response(405)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    storage = SupabaseFileStorage(
        supabase_url="https://example.supabase.co",
        service_role_key=secret_key,
        bucket="aquasense-datasets",
        working_dir=tmp_path / "working",
        backup_dir=tmp_path / "backups",
        client=client,
    )

    # Save working dataset and simulate fresh container losing local cache
    wp = storage.save_working_bytes("water_quality_working.csv", b"col\nval\n")
    assert "working/water_quality_working.csv" in objects
    wp.unlink()
    restored_wp = storage.ensure_working_file("water_quality_working.csv")
    assert restored_wp is not None and restored_wp.read_bytes() == b"col\nval\n"

    # Missing remote object returns None
    assert storage.ensure_working_file("does_not_exist.csv") is None

    # Save, delete local, re-download, and delete backup
    bp = storage.save_backup_bytes("water_quality", "wq_v1.csv", b"bk\n1\n")
    assert "backups/water_quality/wq_v1.csv" in objects
    bp.unlink()
    restored_bp = storage.ensure_backup_file("water_quality", "wq_v1.csv")
    assert restored_bp is not None and restored_bp.read_bytes() == b"bk\n1\n"
    assert storage.delete_backup_file("water_quality", "wq_v1.csv") is True
    assert "backups/water_quality/wq_v1.csv" not in objects

    # Error message never leaks service role key
    with pytest.raises(RuntimeError) as exc_info:
        storage.save_working_bytes("fail.csv", b"x")
    assert secret_key not in str(exc_info.value)
    assert all(h == f"Bearer {secret_key}" for h in captured_auth)


def test_file_storage_blocks_path_traversal_and_invalid_dataset_keys(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path / "working", tmp_path / "backups")
    for bad_name in ("../evil.csv", "..\\evil.csv", "sub/file.csv", "", ".", "..", "a\x00b.csv"):
        with pytest.raises(ValueError):
            storage.save_working_bytes(bad_name, b"x")
        with pytest.raises(ValueError):
            storage.ensure_working_file(bad_name)
    with pytest.raises(ValueError):
        storage.save_backup_bytes("arbitrary_bucket", "ok.csv", b"x")
    assert storage.delete_working_file("missing.csv") is False
    wp = storage.save_working_bytes("temp.csv", b"1,2\n")
    assert wp.exists()
    assert storage.delete_working_file("temp.csv") is True
    assert not wp.exists()
