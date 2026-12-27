"""PostgreSQL (Supabase-compatible) transactional state store mirroring SQLiteStateStore."""

import json
import math
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import urlparse

from app.config.settings import BACKEND_DIR
from app.utils.logging_config import get_logger

logger = get_logger("postgres_store")

DEFAULT_MIGRATION_PATH = BACKEND_DIR / "migrations" / "001_init.sql"


def _to_iso(value: Any) -> Optional[str]:
    """Normalize PostgreSQL datetime/timestamp values to ISO-8601 strings matching SQLiteStateStore."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value)


def _sanitize_for_json(value: Any) -> Any:
    """Recursively replace non-finite floats (NaN, Infinity, -Infinity) with None for PostgreSQL JSONB."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _sanitize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_for_json(v) for v in value]
    # Handle NumPy scalar floats without requiring NumPy import
    item_fn = getattr(value, "item", None)
    if callable(item_fn):
        try:
            scalar = item_fn()
            if isinstance(scalar, float):
                return scalar if math.isfinite(scalar) else None
            return scalar
        except Exception:
            pass
    return value


def _safe_json_dumps(value: Any, *, default: Any = None) -> str:
    """Serialize to strict RFC 8259 JSON accepted by PostgreSQL JSONB (no NaN/Infinity tokens)."""
    sanitized = _sanitize_for_json(value)
    return json.dumps(sanitized, allow_nan=False, default=default)


def _decode_json(value: Any, fallback: Any) -> Any:
    if value is None:
        return fallback
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return fallback


def is_transaction_pooler_url(database_url: str) -> bool:
    """Detect Supabase/PgBouncer transaction pooler (port 6543), which disallows prepared statements."""
    try:
        parsed = urlparse(database_url)
        return parsed.port == 6543
    except Exception:
        return False


def normalize_database_url(database_url: str) -> str:
    """Normalize postgres:// scheme to postgresql:// expected by psycopg v3."""
    url = database_url.strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


def split_sql_statements(sql_script: str) -> List[str]:
    """Split a migration SQL script into individual statements, stripping full-line comments."""
    lines = []
    for line in sql_script.splitlines():
        if line.strip().startswith("--"):
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


class PostgresStateStore:
    """Pooled PostgreSQL store with identical interface to SQLiteStateStore."""

    def __init__(
        self,
        database_url: str,
        *,
        min_size: int = 1,
        max_size: int = 5,
        auto_migrate: bool = True,
        migration_path: Optional[Path] = None,
        pool: Any = None,
    ) -> None:
        self.database_url = normalize_database_url(database_url)
        self.uses_transaction_pooler = is_transaction_pooler_url(self.database_url)
        self._owns_pool = pool is None

        if pool is not None:
            self._pool = pool
        else:
            try:
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool
            except ImportError as exc:
                raise RuntimeError(
                    "PostgreSQL support requires 'psycopg[binary]' and 'psycopg-pool'. "
                    "Install backend/requirements.txt."
                ) from exc

            connect_kwargs: Dict[str, Any] = {"row_factory": dict_row}
            if self.uses_transaction_pooler:
                connect_kwargs["prepare_threshold"] = None

            self._pool = ConnectionPool(
                conninfo=self.database_url,
                min_size=min_size,
                max_size=max_size,
                kwargs=connect_kwargs,
                open=True,
                timeout=30.0,
            )

        if auto_migrate:
            self.apply_migrations(migration_path or DEFAULT_MIGRATION_PATH)

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        with self._pool.connection() as conn:
            yield conn

    def close(self) -> None:
        """Close the connection pool cleanly on application shutdown."""
        if self._owns_pool and self._pool is not None:
            try:
                self._pool.close()
            except Exception as exc:
                logger.warning("Error closing PostgreSQL pool: %s", exc)

    def apply_migrations(self, migration_path: Path) -> None:
        """Execute idempotent schema DDL statements from SQL migration file."""
        if not migration_path.exists():
            raise FileNotFoundError(f"PostgreSQL migration file not found: {migration_path}")
        statements = split_sql_statements(migration_path.read_text(encoding="utf-8"))
        with self._connection() as conn:
            with conn.cursor() as cur:
                for stmt in statements:
                    cur.execute(stmt)
            conn.commit()
        logger.info("PostgreSQL schema verified (%d statements)", len(statements))

    # --- Users ---

    def count_administrators(self) -> int:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'administrator'")
                row = cur.fetchone()
                return int(row["cnt"]) if row else 0

    def create_user(
        self,
        username: str,
        email: str,
        full_name: str,
        role: str,
        password_hash: str,
        is_active: bool = True,
    ) -> Dict[str, Any]:
        uid = f"USR-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO users (id, username, email, full_name, role, password_hash, is_active, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (uid, username.strip(), email.strip(), full_name.strip(), role, password_hash, bool(is_active), now),
                )
            conn.commit()
        return self.get_user_by_id(uid, include_hash=False)  # type: ignore

    def get_user_by_username(self, username: str, include_hash: bool = False) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(%s)", (username.strip(),))
                row = cur.fetchone()
                return self._user_row_to_dict(row, include_hash) if row else None

    def get_user_by_id(self, user_id: str, include_hash: bool = False) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
                row = cur.fetchone()
                return self._user_row_to_dict(row, include_hash) if row else None

    def list_users(self, role: Optional[str] = None, search: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            query = "SELECT * FROM users WHERE 1=1"
            params: List[Any] = []
            if role:
                query += " AND role = %s"
                params.append(role)
            if search:
                query += " AND (LOWER(username) LIKE %s OR LOWER(full_name) LIKE %s OR LOWER(email) LIKE %s)"
                q = f"%{search.strip().lower()}%"
                params.extend([q, q, q])
            query += " ORDER BY created_at DESC"
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
            return [self._user_row_to_dict(r, include_hash=False) for r in rows]

    def update_user(self, user_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"email", "full_name", "role", "is_active", "password_hash", "last_login_at"}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_user_by_id(user_id, include_hash=False)
        if "is_active" in updates:
            updates["is_active"] = bool(updates["is_active"])
        set_clause = ", ".join(f"{k} = %s" for k in updates)
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(f"UPDATE users SET {set_clause} WHERE id = %s", (*updates.values(), user_id))
            conn.commit()
        return self.get_user_by_id(user_id, include_hash=False)

    @staticmethod
    def _user_row_to_dict(row: Dict[str, Any], include_hash: bool) -> Dict[str, Any]:
        d = {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "created_at": _to_iso(row["created_at"]),
            "last_login_at": _to_iso(row["last_login_at"]),
        }
        if include_hash:
            d["password_hash"] = row["password_hash"]
        return d

    # --- Refresh Tokens ---

    def store_refresh_token(self, token_hash: str, user_id: str, expires_at: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO refresh_tokens (token_hash, user_id, expires_at, revoked, created_at) VALUES (%s, %s, %s, FALSE, %s)",
                    (token_hash, user_id, expires_at, now),
                )
            conn.commit()

    def get_refresh_token(self, token_hash: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM refresh_tokens WHERE token_hash = %s", (token_hash,))
                row = cur.fetchone()
                if not row:
                    return None
                return {
                    "token_hash": row["token_hash"],
                    "user_id": row["user_id"],
                    "expires_at": _to_iso(row["expires_at"]),
                    "revoked": bool(row["revoked"]),
                    "created_at": _to_iso(row["created_at"]),
                }

    def revoke_refresh_token(self, token_hash: str) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE token_hash = %s", (token_hash,))
            conn.commit()

    def revoke_all_user_tokens(self, user_id: str) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE refresh_tokens SET revoked = TRUE WHERE user_id = %s", (user_id,))
            conn.commit()

    # --- Append-Only Audit Logs ---

    def append_audit_log(
        self,
        user_id: Optional[str],
        username: Optional[str],
        user_role: Optional[str],
        operation: str,
        result: str,
        dataset: Optional[str] = None,
        record_id: Optional[str] = None,
        changed_fields: Optional[List[str]] = None,
        previous_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        version_before: Optional[int] = None,
        version_after: Optional[int] = None,
    ) -> str:
        aid = f"AUD-{uuid.uuid4().hex[:12].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO audit_logs (
                        audit_id, user_id, username, user_role, operation, dataset, record_id,
                        changed_fields_json, previous_values_json, new_values_json, timestamp,
                        version_before, version_after, result
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s, %s)
                    """,
                    (
                        aid,
                        user_id,
                        username,
                        user_role,
                        operation,
                        dataset,
                        record_id,
                        _safe_json_dumps(changed_fields or []),
                        _safe_json_dumps(previous_values or {}, default=str),
                        _safe_json_dumps(new_values or {}, default=str),
                        now,
                        version_before,
                        version_after,
                        result,
                    ),
                )
            conn.commit()
        return aid

    def list_audit_logs(
        self,
        limit: int = 100,
        dataset: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            query = "SELECT * FROM audit_logs WHERE 1=1"
            params: List[Any] = []
            if dataset:
                query += " AND dataset = %s"
                params.append(dataset)
            if user_id:
                query += " AND user_id = %s"
                params.append(user_id)
            query += " ORDER BY timestamp DESC LIMIT %s"
            params.append(limit)
            with conn.cursor() as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
            out = []
            for r in rows:
                out.append({
                    "audit_id": r["audit_id"],
                    "user_id": r["user_id"],
                    "username": r["username"],
                    "user_role": r["user_role"],
                    "operation": r["operation"],
                    "dataset": r["dataset"],
                    "record_id": r["record_id"],
                    "changed_fields": _decode_json(r["changed_fields_json"], []),
                    "previous_values": _decode_json(r["previous_values_json"], {}),
                    "new_values": _decode_json(r["new_values_json"], {}),
                    "timestamp": _to_iso(r["timestamp"]),
                    "version_before": r["version_before"],
                    "version_after": r["version_after"],
                    "result": r["result"],
                })
            return out

    # --- Backups & Dynamic Columns ---

    def record_backup(
        self,
        version_id: str,
        dataset_key: str,
        version_number: int,
        file_name: str,
        checksum_sha256: str,
        row_count: int,
        column_count: int,
        created_by: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO dataset_backups (
                        version_id, dataset_key, version_number, file_name, checksum_sha256,
                        row_count, column_count, created_by, created_at, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (version_id, dataset_key, version_number, file_name, checksum_sha256, row_count, column_count, created_by, now, notes),
                )
            conn.commit()
        return self.get_backup(version_id)  # type: ignore

    @staticmethod
    def _backup_row_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["created_at"] = _to_iso(d.get("created_at"))
        return d

    def get_backup(self, version_id: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM dataset_backups WHERE version_id = %s", (version_id,))
                row = cur.fetchone()
                return self._backup_row_to_dict(row) if row else None

    def list_backups(self, dataset_key: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if dataset_key:
                    cur.execute(
                        "SELECT * FROM dataset_backups WHERE dataset_key = %s ORDER BY created_at DESC",
                        (dataset_key,),
                    )
                else:
                    cur.execute("SELECT * FROM dataset_backups ORDER BY created_at DESC")
                rows = cur.fetchall()
            return [self._backup_row_to_dict(r) for r in rows]

    def delete_backup_record(self, version_id: str) -> bool:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM dataset_backups WHERE version_id = %s", (version_id,))
                deleted = cur.rowcount > 0
            conn.commit()
            return deleted

    @staticmethod
    def _dyn_col_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["suitable_for_assessment"] = 1 if d.get("suitable_for_assessment") else 0
        d["suitable_for_analytics"] = 1 if d.get("suitable_for_analytics") else 0
        d["created_at"] = _to_iso(d.get("created_at"))
        return d

    def register_dynamic_column(
        self,
        dataset_key: str,
        column_name: str,
        description: str,
        data_type: str,
        unit: Optional[str],
        parameter_category: str,
        validation_rules: Optional[str],
        created_by: str,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO dynamic_columns (
                        dataset_key, column_name, description, data_type, unit, parameter_category,
                        validation_rules, suitable_for_assessment, suitable_for_analytics, created_by, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, FALSE, FALSE, %s, %s)
                    RETURNING *
                    """,
                    (dataset_key, column_name, description, data_type, unit, parameter_category, validation_rules, created_by, now),
                )
                row = cur.fetchone()
            conn.commit()
            return self._dyn_col_to_dict(row)

    def update_dynamic_column_metadata(
        self,
        dataset_key: str,
        column_name: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        allowed = {"description", "unit", "parameter_category", "validation_rules", "suitable_for_assessment", "suitable_for_analytics"}
        fields: Dict[str, Any] = {}
        for k, v in updates.items():
            if k not in allowed:
                continue
            if k in {"suitable_for_assessment", "suitable_for_analytics"}:
                fields[k] = bool(v)
            else:
                fields[k] = v
        if not fields:
            return None
        set_clause = ", ".join(f"{k} = %s" for k in fields)
        vals = list(fields.values()) + [dataset_key, column_name]
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE dynamic_columns SET {set_clause} WHERE dataset_key = %s AND column_name = %s RETURNING *",
                    vals,
                )
                row = cur.fetchone()
            conn.commit()
            return self._dyn_col_to_dict(row) if row else None

    def list_dynamic_columns(self, dataset_key: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if dataset_key:
                    cur.execute("SELECT * FROM dynamic_columns WHERE dataset_key = %s", (dataset_key,))
                else:
                    cur.execute("SELECT * FROM dynamic_columns")
                rows = cur.fetchall()
            return [self._dyn_col_to_dict(r) for r in rows]

    def get_dynamic_column(self, dataset_key: str, column_name: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM dynamic_columns WHERE dataset_key = %s AND column_name = %s",
                    (dataset_key, column_name),
                )
                row = cur.fetchone()
            return self._dyn_col_to_dict(row) if row else None

    def delete_dynamic_column(self, dataset_key: str, column_name: str) -> bool:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM dynamic_columns WHERE dataset_key = %s AND column_name = %s",
                    (dataset_key, column_name),
                )
                deleted = cur.rowcount > 0
            conn.commit()
            return deleted

    # --- Synchronization Outbox, Jobs, Component State & Model Registry ---

    def record_sync_event(
        self,
        *,
        event_id: str,
        dataset_type: str,
        operation: str,
        affected_record_ids: List[str],
        affected_fields: List[str],
        version_before: int,
        version_after: int,
        actor_id: Optional[str],
        actor_username: Optional[str],
        validation_result: str,
        validation_error: Optional[str] = None,
        sync_status: str = "pending",
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                if idempotency_key:
                    cur.execute("SELECT * FROM sync_events WHERE idempotency_key = %s", (idempotency_key,))
                    existing = cur.fetchone()
                    if existing:
                        return self._sync_event_to_dict(existing, duplicate=True)
                cur.execute(
                    """
                    INSERT INTO sync_events (
                        event_id, dataset_type, operation, affected_record_ids_json, affected_fields_json,
                        version_before, version_after, actor_id, actor_username, timestamp,
                        validation_result, validation_error, sync_status, outbox_published, idempotency_key
                    ) VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, FALSE, %s)
                    RETURNING *
                    """,
                    (
                        event_id,
                        dataset_type,
                        operation,
                        _safe_json_dumps(affected_record_ids),
                        _safe_json_dumps(affected_fields),
                        version_before,
                        version_after,
                        actor_id,
                        actor_username,
                        now,
                        validation_result,
                        validation_error,
                        sync_status,
                        idempotency_key,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
            return self._sync_event_to_dict(row)

    @staticmethod
    def _sync_event_to_dict(row: Dict[str, Any], duplicate: bool = False) -> Dict[str, Any]:
        d = dict(row)
        d["affected_record_ids"] = _decode_json(d.pop("affected_record_ids_json", None), [])
        d["affected_fields"] = _decode_json(d.pop("affected_fields_json", None), [])
        d["outbox_published"] = bool(d.get("outbox_published"))
        d["timestamp"] = _to_iso(d.get("timestamp"))
        d["outbox_published_at"] = _to_iso(d.get("outbox_published_at"))
        d["duplicate"] = duplicate
        return d

    def mark_sync_event_published(self, event_id: str, sync_status: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                if sync_status:
                    cur.execute(
                        "UPDATE sync_events SET outbox_published = TRUE, outbox_published_at = %s, sync_status = %s WHERE event_id = %s",
                        (now, sync_status, event_id),
                    )
                else:
                    cur.execute(
                        "UPDATE sync_events SET outbox_published = TRUE, outbox_published_at = %s WHERE event_id = %s",
                        (now, event_id),
                    )
            conn.commit()

    def update_sync_event_status(self, event_id: str, sync_status: str) -> None:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE sync_events SET sync_status = %s WHERE event_id = %s", (sync_status, event_id))
            conn.commit()

    def list_sync_events(self, limit: int = 50, dataset_type: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if dataset_type:
                    cur.execute(
                        "SELECT * FROM sync_events WHERE dataset_type = %s ORDER BY timestamp DESC LIMIT %s",
                        (dataset_type, limit),
                    )
                else:
                    cur.execute("SELECT * FROM sync_events ORDER BY timestamp DESC LIMIT %s", (limit,))
                rows = cur.fetchall()
            return [self._sync_event_to_dict(r) for r in rows]

    def list_unpublished_outbox_events(self) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM sync_events WHERE outbox_published = FALSE AND validation_result = 'passed' ORDER BY timestamp ASC"
                )
                rows = cur.fetchall()
            return [self._sync_event_to_dict(r) for r in rows]

    @staticmethod
    def _sync_job_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["started_at"] = _to_iso(d.get("started_at"))
        d["completed_at"] = _to_iso(d.get("completed_at"))
        d["created_at"] = _to_iso(d.get("created_at"))
        return d

    def create_sync_job(
        self,
        *,
        job_id: str,
        event_id: str,
        component: str,
        dataset_type: str,
        target_version: int,
        idempotency_key: str,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM sync_jobs WHERE idempotency_key = %s", (idempotency_key,))
                existing = cur.fetchone()
                if existing:
                    return self._sync_job_to_dict(existing)
                cur.execute(
                    """
                    INSERT INTO sync_jobs (
                        job_id, event_id, component, dataset_type, target_version, status,
                        retry_count, max_retries, created_at, idempotency_key
                    ) VALUES (%s, %s, %s, %s, %s, 'queued', 0, 3, %s, %s)
                    RETURNING *
                    """,
                    (job_id, event_id, component, dataset_type, target_version, now, idempotency_key),
                )
                row = cur.fetchone()
            conn.commit()
            return self._sync_job_to_dict(row)

    def update_sync_job(
        self,
        job_id: str,
        *,
        status: str,
        error_message: Optional[str] = None,
        increment_retry: bool = False,
        started_at: Optional[str] = None,
        completed_at: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if increment_retry:
                    cur.execute(
                        """
                        UPDATE sync_jobs
                        SET status = %s, error_message = %s, retry_count = retry_count + 1,
                            started_at = COALESCE(%s, started_at), completed_at = %s
                        WHERE job_id = %s
                        RETURNING *
                        """,
                        (status, error_message, started_at, completed_at, job_id),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE sync_jobs
                        SET status = %s, error_message = %s,
                            started_at = COALESCE(%s, started_at), completed_at = %s
                        WHERE job_id = %s
                        RETURNING *
                        """,
                        (status, error_message, started_at, completed_at, job_id),
                    )
                row = cur.fetchone()
            conn.commit()
            return self._sync_job_to_dict(row) if row else None

    def get_sync_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM sync_jobs WHERE job_id = %s", (job_id,))
                row = cur.fetchone()
            return self._sync_job_to_dict(row) if row else None

    def list_sync_jobs(self, limit: int = 100, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                if status:
                    cur.execute(
                        "SELECT * FROM sync_jobs WHERE status = %s ORDER BY created_at DESC LIMIT %s",
                        (status, limit),
                    )
                else:
                    cur.execute("SELECT * FROM sync_jobs ORDER BY created_at DESC LIMIT %s", (limit,))
                rows = cur.fetchall()
            return [self._sync_job_to_dict(r) for r in rows]

    def list_sync_jobs_for_event(self, event_id: str) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM sync_jobs WHERE event_id = %s ORDER BY created_at ASC", (event_id,))
                rows = cur.fetchall()
            return [self._sync_job_to_dict(r) for r in rows]

    @staticmethod
    def _dataset_state_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["updated_at"] = _to_iso(d.get("updated_at"))
        return d

    def get_dataset_state(self, dataset_key: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM dataset_state WHERE dataset_key = %s", (dataset_key,))
                row = cur.fetchone()
            return self._dataset_state_to_dict(row) if row else None

    def upsert_dataset_state(
        self,
        *,
        dataset_key: str,
        version: int,
        checksum_sha256: str,
        source_checksum_sha256: str,
        working_file_name: Optional[str],
        row_count: int,
        column_count: int,
        notes: str = "",
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO dataset_state (
                        dataset_key, version, checksum_sha256, source_checksum_sha256,
                        working_file_name, row_count, column_count, updated_at, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (dataset_key) DO UPDATE SET
                        version = EXCLUDED.version,
                        checksum_sha256 = EXCLUDED.checksum_sha256,
                        source_checksum_sha256 = EXCLUDED.source_checksum_sha256,
                        working_file_name = EXCLUDED.working_file_name,
                        row_count = EXCLUDED.row_count,
                        column_count = EXCLUDED.column_count,
                        updated_at = EXCLUDED.updated_at,
                        notes = EXCLUDED.notes
                    RETURNING *
                    """,
                    (
                        dataset_key,
                        version,
                        checksum_sha256,
                        source_checksum_sha256,
                        working_file_name,
                        row_count,
                        column_count,
                        now,
                        notes,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
            return self._dataset_state_to_dict(row)

    @staticmethod
    def _component_row_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["is_stale"] = bool(d.get("is_stale"))
        d["calculation_timestamp"] = _to_iso(d.get("calculation_timestamp"))
        d["metadata"] = _decode_json(d.pop("metadata_json", None), {})
        raw_lkg = d.pop("lkg_result_json", None)
        d["lkg_result"] = _decode_json(raw_lkg, None)
        return d

    def upsert_component_sync_state(
        self,
        *,
        component: str,
        dataset_type: str,
        current_dataset_version: int,
        last_known_good_version: int,
        config_version: str,
        status: str,
        is_stale: bool,
        error_message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        lkg_result: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        lkg_json = _safe_json_dumps(lkg_result) if lkg_result is not None else None
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO component_sync_state (
                        component, dataset_type, current_dataset_version, last_known_good_version,
                        config_version, calculation_timestamp, status, is_stale, error_message, metadata_json, lkg_result_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
                    ON CONFLICT (component) DO UPDATE SET
                        dataset_type = EXCLUDED.dataset_type,
                        current_dataset_version = EXCLUDED.current_dataset_version,
                        last_known_good_version = EXCLUDED.last_known_good_version,
                        config_version = EXCLUDED.config_version,
                        calculation_timestamp = EXCLUDED.calculation_timestamp,
                        status = EXCLUDED.status,
                        is_stale = EXCLUDED.is_stale,
                        error_message = EXCLUDED.error_message,
                        metadata_json = EXCLUDED.metadata_json,
                        lkg_result_json = COALESCE(EXCLUDED.lkg_result_json, component_sync_state.lkg_result_json)
                    RETURNING *
                    """,
                    (
                        component,
                        dataset_type,
                        current_dataset_version,
                        last_known_good_version,
                        config_version,
                        now,
                        status,
                        bool(is_stale),
                        error_message,
                        _safe_json_dumps(metadata or {}),
                        lkg_json,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
            return self._component_row_to_dict(row)

    def delete_component_sync_states(self, components: List[str]) -> int:
        if not components:
            return 0
        placeholders = ",".join("%s" for _ in components)
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(f"DELETE FROM component_sync_state WHERE component IN ({placeholders})", components)
                deleted = int(cur.rowcount)
            conn.commit()
            return deleted

    def get_component_sync_state(self, component: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM component_sync_state WHERE component = %s", (component,))
                row = cur.fetchone()
            return self._component_row_to_dict(row) if row else None

    def list_component_sync_states(self) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM component_sync_state ORDER BY component ASC")
                rows = cur.fetchall()
            return [self._component_row_to_dict(r) for r in rows]

    @staticmethod
    def _model_row_to_dict(row: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(row)
        d["metrics"] = _decode_json(d.pop("metrics_json", None), {})
        return d

    def upsert_model_registry(
        self,
        *,
        model_id: str,
        input_dataset_version: int,
        feature_config_version: str,
        training_dataset_version: int,
        model_version: str,
        training_date: str,
        evaluation_status: str,
        deployment_status: str,
        metrics: Optional[Dict[str, Any]] = None,
        previous_approved_version: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO model_registry (
                        model_id, input_dataset_version, feature_config_version, training_dataset_version,
                        model_version, training_date, evaluation_status, deployment_status,
                        metrics_json, previous_approved_version, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                    ON CONFLICT (model_id) DO UPDATE SET
                        input_dataset_version = EXCLUDED.input_dataset_version,
                        feature_config_version = EXCLUDED.feature_config_version,
                        training_dataset_version = EXCLUDED.training_dataset_version,
                        model_version = EXCLUDED.model_version,
                        training_date = EXCLUDED.training_date,
                        evaluation_status = EXCLUDED.evaluation_status,
                        deployment_status = EXCLUDED.deployment_status,
                        metrics_json = EXCLUDED.metrics_json,
                        previous_approved_version = EXCLUDED.previous_approved_version,
                        notes = EXCLUDED.notes
                    RETURNING *
                    """,
                    (
                        model_id,
                        input_dataset_version,
                        feature_config_version,
                        training_dataset_version,
                        model_version,
                        training_date,
                        evaluation_status,
                        deployment_status,
                        _safe_json_dumps(metrics or {}),
                        previous_approved_version,
                        notes,
                    ),
                )
                row = cur.fetchone()
            conn.commit()
            return self._model_row_to_dict(row)

    def list_model_registry(self) -> List[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM model_registry ORDER BY model_id ASC")
                rows = cur.fetchall()
            return [self._model_row_to_dict(r) for r in rows]

    def get_model_registry_entry(self, model_id: str) -> Optional[Dict[str, Any]]:
        with self._connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM model_registry WHERE model_id = %s", (model_id,))
                row = cur.fetchone()
            return self._model_row_to_dict(row) if row else None
