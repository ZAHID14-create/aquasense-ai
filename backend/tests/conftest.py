"""Global pytest isolation so test runs never overwrite production SQLite state or model metadata."""

import os
import shutil
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def isolate_test_storage(tmp_path_factory: pytest.TempPathFactory):
    root = tmp_path_factory.mktemp("aquasense_test_env")
    meta_dir = root / "models_meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    src_meta = Path(__file__).resolve().parents[1] / "app" / "data" / "models_meta"
    if src_meta.exists():
        for p in src_meta.glob("*_meta.json"):
            shutil.copy2(p, meta_dir / p.name)

    os.environ["SQLITE_DB_PATH"] = str(root / "test_state.db")
    os.environ["WORKING_DATASETS_DIR"] = str(root / "working")
    os.environ["DATASET_BACKUP_DIR"] = str(root / "backups")
    os.environ["MODELS_META_DIR"] = str(meta_dir)

    from app.config.settings import get_settings

    get_settings.cache_clear()
    yield root
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def reset_global_rate_limiter():
    """Reset in-memory rate limiter between tests without disabling production limits."""
    from app.middleware.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()
