"""Persistent file storage abstraction for working datasets and backups (local disk or Supabase Storage)."""

import os
from pathlib import Path
from typing import Optional, Protocol

import httpx

from app.config.settings import Settings
from app.utils.logging_config import get_logger

logger = get_logger("file_storage")


ALLOWED_DATASET_KEYS = frozenset({"water_quality", "purification_knowledge"})


def _validate_filename(file_name: str) -> str:
    """Reject directory traversal, path separators, or control characters in storage filenames."""
    clean = (file_name or "").strip()
    if (
        not clean
        or clean in {".", ".."}
        or "/" in clean
        or "\\" in clean
        or ".." in clean
        or any(ord(ch) < 32 for ch in clean)
        or Path(clean).name != clean
    ):
        raise ValueError(f"Invalid storage filename: '{file_name}'.")
    return clean


def _validate_dataset_key(dataset_key: str) -> str:
    clean = (dataset_key or "").strip()
    if clean not in ALLOWED_DATASET_KEYS:
        raise ValueError(f"Invalid storage dataset key: '{dataset_key}'.")
    return clean


def _safe_child_path(base_dir: Path, file_name: str) -> Path:
    clean_name = _validate_filename(file_name)
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / clean_name).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise ValueError(f"Storage path escapes base directory: '{file_name}'.")
    return candidate


class FileStorageBackend(Protocol):
    """Unified interface for reading, writing, and pruning working datasets and backups."""

    is_remote: bool

    def save_working_bytes(self, file_name: str, data: bytes) -> Path: ...
    def ensure_working_file(self, file_name: str) -> Optional[Path]: ...
    def delete_working_file(self, file_name: str) -> bool: ...
    def save_backup_bytes(self, dataset_key: str, file_name: str, data: bytes) -> Path: ...
    def ensure_backup_file(self, dataset_key: str, file_name: str) -> Optional[Path]: ...
    def delete_backup_file(self, dataset_key: str, file_name: str) -> bool: ...


def _atomic_write_bytes(target_path: Path, data: bytes) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    with open(tmp_path, "wb") as f:
        f.write(data)
    os.replace(tmp_path, target_path)
    return target_path


class LocalFileStorage:
    """Default local filesystem storage preserving existing offline development behavior."""

    is_remote = False

    def __init__(self, working_dir: Path, backup_dir: Path) -> None:
        self.working_dir = working_dir
        self.backup_dir = backup_dir
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def save_working_bytes(self, file_name: str, data: bytes) -> Path:
        return _atomic_write_bytes(_safe_child_path(self.working_dir, file_name), data)

    def ensure_working_file(self, file_name: str) -> Optional[Path]:
        path = _safe_child_path(self.working_dir, file_name)
        return path if path.exists() else None

    def delete_working_file(self, file_name: str) -> bool:
        path = _safe_child_path(self.working_dir, file_name)
        if path.exists():
            path.unlink()
            return True
        return False

    def save_backup_bytes(self, dataset_key: str, file_name: str, data: bytes) -> Path:
        _validate_dataset_key(dataset_key)
        return _atomic_write_bytes(_safe_child_path(self.backup_dir, file_name), data)

    def ensure_backup_file(self, dataset_key: str, file_name: str) -> Optional[Path]:
        _validate_dataset_key(dataset_key)
        path = _safe_child_path(self.backup_dir, file_name)
        return path if path.exists() else None

    def delete_backup_file(self, dataset_key: str, file_name: str) -> bool:
        _validate_dataset_key(dataset_key)
        path = _safe_child_path(self.backup_dir, file_name)
        if path.exists():
            path.unlink()
            return True
        return False


class SupabaseFileStorage:
    """Private Supabase Storage REST adapter backed by a local ephemeral cache directory.

    Credentials (SUPABASE_SERVICE_ROLE_KEY) stay strictly server-side and are never logged.
    """

    is_remote = True

    def __init__(
        self,
        *,
        supabase_url: str,
        service_role_key: str,
        bucket: str,
        working_dir: Path,
        backup_dir: Path,
        timeout: float = 30.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self._service_role_key = service_role_key.strip()
        self.bucket = bucket.strip()
        self.working_dir = working_dir
        self.backup_dir = backup_dir
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._owns_client = client is None
        self._client = client or httpx.Client(timeout=timeout)

    def _headers(self, content_type: Optional[str] = None, upsert: bool = False) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._service_role_key}",
            "apikey": self._service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        if upsert:
            headers["x-upsert"] = "true"
        return headers

    def _object_url(self, object_path: str) -> str:
        clean_path = object_path.lstrip("/")
        return f"{self.supabase_url}/storage/v1/object/{self.bucket}/{clean_path}"

    def _upload_object(self, object_path: str, data: bytes, content_type: str = "text/csv; charset=utf-8") -> None:
        url = self._object_url(object_path)
        resp = self._client.post(
            url,
            content=data,
            headers=self._headers(content_type=content_type, upsert=True),
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase Storage upload failed for '{object_path}' (HTTP {resp.status_code}).")

    def _download_object(self, object_path: str) -> Optional[bytes]:
        url = self._object_url(object_path)
        resp = self._client.get(url, headers=self._headers())
        if resp.status_code == 404:
            return None
        if resp.status_code != 200:
            raise RuntimeError(f"Supabase Storage download failed for '{object_path}' (HTTP {resp.status_code}).")
        return resp.content

    def _delete_object(self, object_path: str) -> bool:
        url = self._object_url(object_path)
        resp = self._client.delete(url, headers=self._headers())
        if resp.status_code in (200, 204):
            return True
        if resp.status_code == 404:
            return False
        raise RuntimeError(f"Supabase Storage delete failed for '{object_path}' (HTTP {resp.status_code}).")

    def save_working_bytes(self, file_name: str, data: bytes) -> Path:
        clean_name = _validate_filename(file_name)
        local_path = _safe_child_path(self.working_dir, clean_name)
        self._upload_object(f"working/{clean_name}", data)
        return _atomic_write_bytes(local_path, data)

    def ensure_working_file(self, file_name: str) -> Optional[Path]:
        clean_name = _validate_filename(file_name)
        local_path = _safe_child_path(self.working_dir, clean_name)
        if local_path.exists():
            return local_path
        data = self._download_object(f"working/{clean_name}")
        if data is None:
            return None
        return _atomic_write_bytes(local_path, data)

    def delete_working_file(self, file_name: str) -> bool:
        clean_name = _validate_filename(file_name)
        local_path = _safe_child_path(self.working_dir, clean_name)
        local_deleted = False
        if local_path.exists():
            local_path.unlink()
            local_deleted = True
        remote_deleted = self._delete_object(f"working/{clean_name}")
        return local_deleted or remote_deleted

    def save_backup_bytes(self, dataset_key: str, file_name: str, data: bytes) -> Path:
        clean_key = _validate_dataset_key(dataset_key)
        clean_name = _validate_filename(file_name)
        local_path = _safe_child_path(self.backup_dir, clean_name)
        self._upload_object(f"backups/{clean_key}/{clean_name}", data)
        return _atomic_write_bytes(local_path, data)

    def ensure_backup_file(self, dataset_key: str, file_name: str) -> Optional[Path]:
        clean_key = _validate_dataset_key(dataset_key)
        clean_name = _validate_filename(file_name)
        local_path = _safe_child_path(self.backup_dir, clean_name)
        if local_path.exists():
            return local_path
        data = self._download_object(f"backups/{clean_key}/{clean_name}")
        if data is None:
            return None
        return _atomic_write_bytes(local_path, data)

    def delete_backup_file(self, dataset_key: str, file_name: str) -> bool:
        clean_key = _validate_dataset_key(dataset_key)
        clean_name = _validate_filename(file_name)
        local_deleted = False
        local_path = _safe_child_path(self.backup_dir, clean_name)
        if local_path.exists():
            local_path.unlink()
            local_deleted = True
        remote_deleted = self._delete_object(f"backups/{clean_key}/{clean_name}")
        return local_deleted or remote_deleted

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


def create_file_storage(settings: Settings) -> FileStorageBackend:
    """Select Supabase Storage when URL + service-role key are set; otherwise local disk."""
    if settings.supabase_url.strip() and settings.supabase_service_role_key.strip():
        logger.info("Using Supabase Storage bucket '%s' for persistent datasets/backups", settings.supabase_storage_bucket)
        return SupabaseFileStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            bucket=settings.supabase_storage_bucket,
            working_dir=settings.working_dir_path,
            backup_dir=settings.backup_dir_path,
        )
    return LocalFileStorage(
        working_dir=settings.working_dir_path,
        backup_dir=settings.backup_dir_path,
    )
