"""Backup and recovery foundation for future transactional dataset edits."""

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List


class BackupRepository:
    """Creates timestamped snapshots in datasets/backups/ without altering originals."""

    def __init__(self, backup_dir: Path) -> None:
        self.backup_dir = backup_dir
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def create_backup(self, source_file: Path, label: str) -> Path:
        """Copy source_file to a timestamped backup file."""
        if not source_file.exists():
            raise FileNotFoundError(f"Cannot backup missing file: {source_file.name}")
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest_name = f"{label}_{ts}{source_file.suffix}"
        dest_path = self.backup_dir / dest_name
        shutil.copy2(source_file, dest_path)
        return dest_path

    def list_backups(self) -> List[str]:
        """List available backup filenames sorted newest first."""
        if not self.backup_dir.exists():
            return []
        files = [p.name for p in self.backup_dir.iterdir() if p.is_file()]
        return sorted(files, reverse=True)
