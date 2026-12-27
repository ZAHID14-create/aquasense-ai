"""SQLite transactional persistence for users, refresh tokens, audit logs, backups, and dynamic columns."""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class SQLiteStateStore:
    """Thread-safe SQLite store for auth, RBAC, append-only audit logs, backups, and schema metadata."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def close(self) -> None:
        """No-op for SQLite (connections are short-lived per operation)."""
        return None

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('public_user', 'authorized_editor', 'administrator')),
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT
                );

                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    audit_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    username TEXT,
                    user_role TEXT,
                    operation TEXT NOT NULL,
                    dataset TEXT,
                    record_id TEXT,
                    changed_fields_json TEXT,
                    previous_values_json TEXT,
                    new_values_json TEXT,
                    timestamp TEXT NOT NULL,
                    version_before INTEGER,
                    version_after INTEGER,
                    result TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dataset_backups (
                    version_id TEXT PRIMARY KEY,
                    dataset_key TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    file_name TEXT NOT NULL,
                    checksum_sha256 TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    column_count INTEGER NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS dynamic_columns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dataset_key TEXT NOT NULL,
                    column_name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    data_type TEXT NOT NULL,
                    unit TEXT,
                    parameter_category TEXT NOT NULL,
                    validation_rules TEXT,
                    suitable_for_assessment INTEGER NOT NULL DEFAULT 0,
                    suitable_for_analytics INTEGER NOT NULL DEFAULT 0,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(dataset_key, column_name)
                );

                CREATE TABLE IF NOT EXISTS sync_events (
                    event_id TEXT PRIMARY KEY,
                    dataset_type TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    affected_record_ids_json TEXT NOT NULL,
                    affected_fields_json TEXT NOT NULL,
                    version_before INTEGER NOT NULL,
                    version_after INTEGER NOT NULL,
                    actor_id TEXT,
                    actor_username TEXT,
                    timestamp TEXT NOT NULL,
                    validation_result TEXT NOT NULL,
                    validation_error TEXT,
                    sync_status TEXT NOT NULL,
                    outbox_published INTEGER NOT NULL DEFAULT 0,
                    outbox_published_at TEXT,
                    idempotency_key TEXT UNIQUE
                );

                CREATE TABLE IF NOT EXISTS sync_jobs (
                    job_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    component TEXT NOT NULL,
                    dataset_type TEXT NOT NULL,
                    target_version INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL DEFAULT 3,
                    error_message TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    created_at TEXT NOT NULL,
                    idempotency_key TEXT UNIQUE,
                    FOREIGN KEY(event_id) REFERENCES sync_events(event_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS component_sync_state (
                    component TEXT PRIMARY KEY,
                    dataset_type TEXT NOT NULL,
                    current_dataset_version INTEGER NOT NULL,
                    last_known_good_version INTEGER NOT NULL,
                    config_version TEXT NOT NULL,
                    calculation_timestamp TEXT NOT NULL,
                    status TEXT NOT NULL,
                    is_stale INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    metadata_json TEXT
                );

                CREATE TABLE IF NOT EXISTS model_registry (
                    model_id TEXT PRIMARY KEY,
                    input_dataset_version INTEGER NOT NULL,
                    feature_config_version TEXT NOT NULL,
                    training_dataset_version INTEGER NOT NULL,
                    model_version TEXT NOT NULL,
                    training_date TEXT NOT NULL,
                    evaluation_status TEXT NOT NULL,
                    deployment_status TEXT NOT NULL,
                    metrics_json TEXT,
                    previous_approved_version TEXT,
                    notes TEXT
                );

                CREATE TABLE IF NOT EXISTS dataset_state (
                    dataset_key TEXT PRIMARY KEY,
                    version INTEGER NOT NULL,
                    checksum_sha256 TEXT NOT NULL,
                    source_checksum_sha256 TEXT NOT NULL,
                    working_file_name TEXT,
                    row_count INTEGER NOT NULL,
                    column_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    notes TEXT
                );
                """
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(component_sync_state)").fetchall()}
            if "lkg_result_json" not in cols:
                conn.execute("ALTER TABLE component_sync_state ADD COLUMN lkg_result_json TEXT")
                conn.commit()

    # --- Users ---

    def count_administrators(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE role = 'administrator'").fetchone()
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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (id, username, email, full_name, role, password_hash, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, username.strip(), email.strip(), full_name.strip(), role, password_hash, 1 if is_active else 0, now),
            )
            conn.commit()
        return self.get_user_by_id(uid, include_hash=False)  # type: ignore

    def get_user_by_username(self, username: str, include_hash: bool = False) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)).fetchone()
            return self._user_row_to_dict(row, include_hash) if row else None

    def get_user_by_id(self, user_id: str, include_hash: bool = False) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._user_row_to_dict(row, include_hash) if row else None

    def list_users(self, role: Optional[str] = None, search: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            query = "SELECT * FROM users WHERE 1=1"
            params: List[Any] = []
            if role:
                query += " AND role = ?"
                params.append(role)
            if search:
                query += " AND (LOWER(username) LIKE ? OR LOWER(full_name) LIKE ? OR LOWER(email) LIKE ?)"
                q = f"%{search.strip().lower()}%"
                params.extend([q, q, q])
            query += " ORDER BY created_at DESC"
            rows = conn.execute(query, params).fetchall()
            return [self._user_row_to_dict(r, include_hash=False) for r in rows]

    def update_user(self, user_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"email", "full_name", "role", "is_active", "password_hash", "last_login_at"}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_user_by_id(user_id, include_hash=False)
        if "is_active" in updates:
            updates["is_active"] = 1 if updates["is_active"] else 0
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", (*updates.values(), user_id))
            conn.commit()
        return self.get_user_by_id(user_id, include_hash=False)

    @staticmethod
    def _user_row_to_dict(row: sqlite3.Row, include_hash: bool) -> Dict[str, Any]:
        d = {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "last_login_at": row["last_login_at"],
        }
        if include_hash:
            d["password_hash"] = row["password_hash"]
        return d

    # --- Refresh Tokens ---

    def store_refresh_token(self, token_hash: str, user_id: str, expires_at: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO refresh_tokens (token_hash, user_id, expires_at, revoked, created_at) VALUES (?, ?, ?, 0, ?)",
                (token_hash, user_id, expires_at, now),
            )
            conn.commit()

    def get_refresh_token(self, token_hash: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM refresh_tokens WHERE token_hash = ?", (token_hash,)).fetchone()
            return dict(row) if row else None

    def revoke_refresh_token(self, token_hash: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE token_hash = ?", (token_hash,))
            conn.commit()

    def revoke_all_user_tokens(self, user_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE user_id = ?", (user_id,))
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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (
                    audit_id, user_id, username, user_role, operation, dataset, record_id,
                    changed_fields_json, previous_values_json, new_values_json, timestamp,
                    version_before, version_after, result
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    user_id,
                    username,
                    user_role,
                    operation,
                    dataset,
                    record_id,
                    json.dumps(changed_fields or []),
                    json.dumps(previous_values or {}, default=str),
                    json.dumps(new_values or {}, default=str),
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
        with self._lock, self._connect() as conn:
            query = "SELECT * FROM audit_logs WHERE 1=1"
            params: List[Any] = []
            if dataset:
                query += " AND dataset = ?"
                params.append(dataset)
            if user_id:
                query += " AND user_id = ?"
                params.append(user_id)
            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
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
                    "changed_fields": json.loads(r["changed_fields_json"] or "[]"),
                    "previous_values": json.loads(r["previous_values_json"] or "{}"),
                    "new_values": json.loads(r["new_values_json"] or "{}"),
                    "timestamp": r["timestamp"],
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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO dataset_backups (
                    version_id, dataset_key, version_number, file_name, checksum_sha256,
                    row_count, column_count, created_by, created_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (version_id, dataset_key, version_number, file_name, checksum_sha256, row_count, column_count, created_by, now, notes),
            )
            conn.commit()
        return self.get_backup(version_id)  # type: ignore

    def get_backup(self, version_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM dataset_backups WHERE version_id = ?", (version_id,)).fetchone()
            return dict(row) if row else None

    def list_backups(self, dataset_key: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if dataset_key:
                rows = conn.execute(
                    "SELECT * FROM dataset_backups WHERE dataset_key = ? ORDER BY created_at DESC", (dataset_key,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM dataset_backups ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    def delete_backup_record(self, version_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM dataset_backups WHERE version_id = ?", (version_id,))
            conn.commit()
            return cur.rowcount > 0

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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO dynamic_columns (
                    dataset_key, column_name, description, data_type, unit, parameter_category,
                    validation_rules, suitable_for_assessment, suitable_for_analytics, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (dataset_key, column_name, description, data_type, unit, parameter_category, validation_rules, created_by, now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dynamic_columns WHERE dataset_key = ? AND column_name = ?",
                (dataset_key, column_name),
            ).fetchone()
            return dict(row)

    def update_dynamic_column_metadata(
        self,
        dataset_key: str,
        column_name: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        allowed = {"description", "unit", "parameter_category", "validation_rules", "suitable_for_assessment", "suitable_for_analytics"}
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return None
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [dataset_key, column_name]
        with self._lock, self._connect() as conn:
            conn.execute(
                f"UPDATE dynamic_columns SET {set_clause} WHERE dataset_key = ? AND column_name = ?",
                vals,
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dynamic_columns WHERE dataset_key = ? AND column_name = ?",
                (dataset_key, column_name),
            ).fetchone()
            return dict(row) if row else None

    def list_dynamic_columns(self, dataset_key: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if dataset_key:
                rows = conn.execute("SELECT * FROM dynamic_columns WHERE dataset_key = ?", (dataset_key,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM dynamic_columns").fetchall()
            return [dict(r) for r in rows]

    def get_dynamic_column(self, dataset_key: str, column_name: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM dynamic_columns WHERE dataset_key = ? AND column_name = ?",
                (dataset_key, column_name),
            ).fetchone()
            return dict(row) if row else None

    def delete_dynamic_column(self, dataset_key: str, column_name: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM dynamic_columns WHERE dataset_key = ? AND column_name = ?",
                (dataset_key, column_name),
            )
            conn.commit()
            return cur.rowcount > 0

    # --- Phase 9 Synchronization Outbox, Jobs, Component State & Model Registry ---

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
        with self._lock, self._connect() as conn:
            if idempotency_key:
                existing = conn.execute(
                    "SELECT * FROM sync_events WHERE idempotency_key = ?", (idempotency_key,)
                ).fetchone()
                if existing:
                    return self._sync_event_to_dict(existing, duplicate=True)
            conn.execute(
                """
                INSERT INTO sync_events (
                    event_id, dataset_type, operation, affected_record_ids_json, affected_fields_json,
                    version_before, version_after, actor_id, actor_username, timestamp,
                    validation_result, validation_error, sync_status, outbox_published, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    event_id,
                    dataset_type,
                    operation,
                    json.dumps(affected_record_ids),
                    json.dumps(affected_fields),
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
            conn.commit()
            row = conn.execute("SELECT * FROM sync_events WHERE event_id = ?", (event_id,)).fetchone()
            return self._sync_event_to_dict(row)

    @staticmethod
    def _sync_event_to_dict(row: sqlite3.Row, duplicate: bool = False) -> Dict[str, Any]:
        d = dict(row)
        d["affected_record_ids"] = json.loads(d.pop("affected_record_ids_json") or "[]")
        d["affected_fields"] = json.loads(d.pop("affected_fields_json") or "[]")
        d["outbox_published"] = bool(d["outbox_published"])
        d["duplicate"] = duplicate
        return d

    def mark_sync_event_published(self, event_id: str, sync_status: Optional[str] = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            if sync_status:
                conn.execute(
                    "UPDATE sync_events SET outbox_published = 1, outbox_published_at = ?, sync_status = ? WHERE event_id = ?",
                    (now, sync_status, event_id),
                )
            else:
                conn.execute(
                    "UPDATE sync_events SET outbox_published = 1, outbox_published_at = ? WHERE event_id = ?",
                    (now, event_id),
                )
            conn.commit()

    def update_sync_event_status(self, event_id: str, sync_status: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE sync_events SET sync_status = ? WHERE event_id = ?", (sync_status, event_id))
            conn.commit()

    def list_sync_events(self, limit: int = 50, dataset_type: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if dataset_type:
                rows = conn.execute(
                    "SELECT * FROM sync_events WHERE dataset_type = ? ORDER BY timestamp DESC LIMIT ?",
                    (dataset_type, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM sync_events ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
            return [self._sync_event_to_dict(r) for r in rows]

    def list_unpublished_outbox_events(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sync_events WHERE outbox_published = 0 AND validation_result = 'passed' ORDER BY timestamp ASC"
            ).fetchall()
            return [self._sync_event_to_dict(r) for r in rows]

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
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT * FROM sync_jobs WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            if existing:
                return dict(existing)
            conn.execute(
                """
                INSERT INTO sync_jobs (
                    job_id, event_id, component, dataset_type, target_version, status,
                    retry_count, max_retries, created_at, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, 'queued', 0, 3, ?, ?)
                """,
                (job_id, event_id, component, dataset_type, target_version, now, idempotency_key),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM sync_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return dict(row)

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
        with self._lock, self._connect() as conn:
            if increment_retry:
                conn.execute(
                    """
                    UPDATE sync_jobs
                    SET status = ?, error_message = ?, retry_count = retry_count + 1,
                        started_at = COALESCE(?, started_at), completed_at = ?
                    WHERE job_id = ?
                    """,
                    (status, error_message, started_at, completed_at, job_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE sync_jobs
                    SET status = ?, error_message = ?,
                        started_at = COALESCE(?, started_at), completed_at = ?
                    WHERE job_id = ?
                    """,
                    (status, error_message, started_at, completed_at, job_id),
                )
            conn.commit()
            row = conn.execute("SELECT * FROM sync_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def get_sync_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM sync_jobs WHERE job_id = ?", (job_id,)).fetchone()
            return dict(row) if row else None

    def list_sync_jobs(self, limit: int = 100, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM sync_jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, limit)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM sync_jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def list_sync_jobs_for_event(self, event_id: str) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sync_jobs WHERE event_id = ? ORDER BY created_at ASC", (event_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_dataset_state(self, dataset_key: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM dataset_state WHERE dataset_key = ?", (dataset_key,)).fetchone()
            return dict(row) if row else None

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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO dataset_state (
                    dataset_key, version, checksum_sha256, source_checksum_sha256,
                    working_file_name, row_count, column_count, updated_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_key) DO UPDATE SET
                    version = excluded.version,
                    checksum_sha256 = excluded.checksum_sha256,
                    source_checksum_sha256 = excluded.source_checksum_sha256,
                    working_file_name = excluded.working_file_name,
                    row_count = excluded.row_count,
                    column_count = excluded.column_count,
                    updated_at = excluded.updated_at,
                    notes = excluded.notes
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
            conn.commit()
            row = conn.execute("SELECT * FROM dataset_state WHERE dataset_key = ?", (dataset_key,)).fetchone()
            return dict(row)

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
        lkg_json = json.dumps(lkg_result) if lkg_result is not None else None
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO component_sync_state (
                    component, dataset_type, current_dataset_version, last_known_good_version,
                    config_version, calculation_timestamp, status, is_stale, error_message, metadata_json, lkg_result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(component) DO UPDATE SET
                    dataset_type = excluded.dataset_type,
                    current_dataset_version = excluded.current_dataset_version,
                    last_known_good_version = excluded.last_known_good_version,
                    config_version = excluded.config_version,
                    calculation_timestamp = excluded.calculation_timestamp,
                    status = excluded.status,
                    is_stale = excluded.is_stale,
                    error_message = excluded.error_message,
                    metadata_json = excluded.metadata_json,
                    lkg_result_json = COALESCE(excluded.lkg_result_json, component_sync_state.lkg_result_json)
                """,
                (
                    component,
                    dataset_type,
                    current_dataset_version,
                    last_known_good_version,
                    config_version,
                    now,
                    status,
                    1 if is_stale else 0,
                    error_message,
                    json.dumps(metadata or {}),
                    lkg_json,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM component_sync_state WHERE component = ?", (component,)).fetchone()
            return self._component_row_to_dict(row)

    def delete_component_sync_states(self, components: List[str]) -> int:
        if not components:
            return 0
        placeholders = ",".join("?" for _ in components)
        with self._lock, self._connect() as conn:
            cur = conn.execute(f"DELETE FROM component_sync_state WHERE component IN ({placeholders})", components)
            conn.commit()
            return int(cur.rowcount)

    @staticmethod
    def _component_row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["is_stale"] = bool(d["is_stale"])
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        raw_lkg = d.pop("lkg_result_json", None)
        d["lkg_result"] = json.loads(raw_lkg) if raw_lkg else None
        return d

    def get_component_sync_state(self, component: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM component_sync_state WHERE component = ?", (component,)).fetchone()
            return self._component_row_to_dict(row) if row else None

    def list_component_sync_states(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM component_sync_state ORDER BY component ASC").fetchall()
            return [self._component_row_to_dict(r) for r in rows]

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
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_registry (
                    model_id, input_dataset_version, feature_config_version, training_dataset_version,
                    model_version, training_date, evaluation_status, deployment_status,
                    metrics_json, previous_approved_version, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    input_dataset_version = excluded.input_dataset_version,
                    feature_config_version = excluded.feature_config_version,
                    training_dataset_version = excluded.training_dataset_version,
                    model_version = excluded.model_version,
                    training_date = excluded.training_date,
                    evaluation_status = excluded.evaluation_status,
                    deployment_status = excluded.deployment_status,
                    metrics_json = excluded.metrics_json,
                    previous_approved_version = excluded.previous_approved_version,
                    notes = excluded.notes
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
                    json.dumps(metrics or {}),
                    previous_approved_version,
                    notes,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM model_registry WHERE model_id = ?", (model_id,)).fetchone()
            d = dict(row)
            d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
            return d

    def list_model_registry(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM model_registry ORDER BY model_id ASC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
                out.append(d)
            return out

    def get_model_registry_entry(self, model_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM model_registry WHERE model_id = ?", (model_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["metrics"] = json.loads(d.pop("metrics_json") or "{}")
            return d
