"""State store factory selecting SQLite locally or PostgreSQL when DATABASE_URL is configured."""

from typing import Union

from app.config.settings import Settings
from app.repositories.postgres_store import PostgresStateStore
from app.repositories.sqlite_store import SQLiteStateStore

StateStore = Union[SQLiteStateStore, PostgresStateStore]


def is_postgres_url(url: str) -> bool:
    u = (url or "").strip().lower()
    return u.startswith("postgres://") or u.startswith("postgresql://")


def create_state_store(settings: Settings) -> StateStore:
    """Create PostgreSQL store if DATABASE_URL is set to a postgres URI, otherwise SQLiteStateStore."""
    if is_postgres_url(settings.database_url):
        return PostgresStateStore(
            database_url=settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
            auto_migrate=settings.db_auto_migrate,
        )
    return SQLiteStateStore(settings.sqlite_path)
