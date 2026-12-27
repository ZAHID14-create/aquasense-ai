"""Argon2id password hashing, JWT access tokens, refresh token rotation, and bootstrap admin."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import jwt

from app.config.settings import Settings
from app.repositories.sqlite_store import SQLiteStateStore

VALID_ROLES = {"public_user", "authorized_editor", "administrator"}


class AuthService:
    """Handles authentication, token rotation, password changes, and admin bootstrap."""

    def __init__(self, settings: Settings, store: SQLiteStateStore) -> None:
        self.settings = settings
        self.store = store
        self._hasher = PasswordHasher()  # Argon2id

    def hash_password(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify_password(self, password_hash: str, plain_password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, plain_password)
        except VerifyMismatchError:
            return False

    @staticmethod
    def hash_refresh_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    def bootstrap_initial_admin_from_env(self) -> bool:
        """Initialize the first admin from environment variables ONLY if 0 admins exist."""
        if self.store.count_administrators() > 0:
            return False
        u = self.settings.bootstrap_admin_username.strip()
        p = self.settings.bootstrap_admin_password.strip()
        e = self.settings.bootstrap_admin_email.strip() or "admin@localhost"
        min_len = 12 if self.settings.is_production else 8
        if not u or not p or len(p) < min_len:
            return False
        if self.store.get_user_by_username(u) is not None:
            return False

        admin = self.store.create_user(
            username=u,
            email=e,
            full_name="System Administrator",
            role="administrator",
            password_hash=self.hash_password(p),
            is_active=True,
        )
        self.store.append_audit_log(
            user_id=admin["id"],
            username=admin["username"],
            user_role="administrator",
            operation="bootstrap_admin_env",
            result="success",
        )
        return True

    def bootstrap_admin_once(self, setup_secret: str, username: str, email: str, full_name: str, password: str) -> Dict[str, Any]:
        """One-time setup endpoint protected by BOOTSTRAP_SETUP_SECRET; disabled once an admin exists."""
        if self.store.count_administrators() > 0:
            raise PermissionError("Bootstrap is disabled because an administrator account already exists.")
        expected = self.settings.bootstrap_setup_secret.strip()
        if not expected or not secrets.compare_digest(setup_secret, expected):
            raise PermissionError("Invalid bootstrap setup secret.")
        min_len = 12 if self.settings.is_production else 8
        if len(password) < min_len:
            raise ValueError(f"Password must be at least {min_len} characters.")
        admin = self.store.create_user(
            username=username,
            email=email,
            full_name=full_name,
            role="administrator",
            password_hash=self.hash_password(password),
            is_active=True,
        )
        self.store.append_audit_log(
            user_id=admin["id"],
            username=admin["username"],
            user_role="administrator",
            operation="bootstrap_admin_endpoint",
            result="success",
        )
        return admin

    def _issue_tokens(self, user: Dict[str, Any]) -> Tuple[str, str]:
        now = datetime.now(timezone.utc)
        access_exp = now + timedelta(minutes=self.settings.access_token_expire_minutes)
        payload = {
            "sub": user["id"],
            "username": user["username"],
            "role": user["role"],
            "iat": int(now.timestamp()),
            "exp": int(access_exp.timestamp()),
        }
        access_token = jwt.encode(payload, self.settings.jwt_secret_key, algorithm="HS256")

        raw_refresh = secrets.token_urlsafe(32)
        refresh_exp = (now + timedelta(days=self.settings.refresh_token_expire_days)).isoformat()
        self.store.store_refresh_token(self.hash_refresh_token(raw_refresh), user["id"], refresh_exp)
        return access_token, raw_refresh

    def login(self, username: str, password: str) -> Dict[str, Any]:
        user = self.store.get_user_by_username(username, include_hash=True)
        if not user or not self.verify_password(user["password_hash"], password):
            self.store.append_audit_log(
                user_id=user["id"] if user else None,
                username=username,
                user_role=user["role"] if user else None,
                operation="login",
                result="failed_invalid_credentials",
            )
            raise PermissionError("Invalid username or password.")

        if not user["is_active"]:
            self.store.append_audit_log(
                user_id=user["id"],
                username=user["username"],
                user_role=user["role"],
                operation="login",
                result="failed_account_inactive",
            )
            raise PermissionError("Account is deactivated.")

        now_iso = datetime.now(timezone.utc).isoformat()
        updated = self.store.update_user(user["id"], last_login_at=now_iso)
        access_token, raw_refresh = self._issue_tokens(updated)  # type: ignore

        self.store.append_audit_log(
            user_id=user["id"],
            username=user["username"],
            user_role=user["role"],
            operation="login",
            result="success",
        )
        return {
            "user": updated,
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
        }

    def refresh_session(self, raw_refresh_token: str) -> Dict[str, Any]:
        token_hash = self.hash_refresh_token(raw_refresh_token)
        rec = self.store.get_refresh_token(token_hash)
        if not rec or rec["revoked"]:
            raise PermissionError("Invalid or revoked refresh token.")
        if datetime.fromisoformat(rec["expires_at"]) < datetime.now(timezone.utc):
            self.store.revoke_refresh_token(token_hash)
            raise PermissionError("Refresh token expired.")

        user = self.store.get_user_by_id(rec["user_id"], include_hash=False)
        if not user or not user["is_active"]:
            raise PermissionError("User account inactive or missing.")

        # Rotate refresh token (single use)
        self.store.revoke_refresh_token(token_hash)
        access_token, new_refresh = self._issue_tokens(user)
        return {
            "user": user,
            "access_token": access_token,
            "refresh_token": new_refresh,
            "token_type": "bearer",
        }

    def logout(self, user_id: str, raw_refresh_token: Optional[str] = None) -> None:
        if raw_refresh_token:
            self.store.revoke_refresh_token(self.hash_refresh_token(raw_refresh_token))
        else:
            self.store.revoke_all_user_tokens(user_id)
        u = self.store.get_user_by_id(user_id)
        self.store.append_audit_log(
            user_id=user_id,
            username=u["username"] if u else None,
            user_role=u["role"] if u else None,
            operation="logout",
            result="success",
        )

    def verify_access_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, self.settings.jwt_secret_key, algorithms=["HS256"])
        except jwt.ExpiredSignatureError as exc:
            raise PermissionError("Access token expired.") from exc
        except jwt.PyJWTError as exc:
            raise PermissionError("Invalid access token.") from exc

        user = self.store.get_user_by_id(payload["sub"], include_hash=False)
        if not user or not user["is_active"]:
            raise PermissionError("User account inactive or not found.")
        return user

    def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        min_len = 12 if self.settings.is_production else 8
        if len(new_password) < min_len:
            raise ValueError(f"New password must be at least {min_len} characters.")
        user = self.store.get_user_by_id(user_id, include_hash=True)
        if not user or not self.verify_password(user["password_hash"], current_password):
            raise PermissionError("Current password is incorrect.")
        self.store.update_user(user_id, password_hash=self.hash_password(new_password))
        self.store.revoke_all_user_tokens(user_id)
        self.store.append_audit_log(
            user_id=user_id,
            username=user["username"],
            user_role=user["role"],
            operation="change_password",
            result="success",
        )
