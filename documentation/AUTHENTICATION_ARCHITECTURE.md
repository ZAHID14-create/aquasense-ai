# Authentication Architecture — AquaSense AI (Phase 8)

**Modules**: `backend/app/services/auth/auth_service.py`, `backend/app/api/auth.py`, `backend/app/api/deps.py`

## 1. Password Hashing & Token Lifecycle
- **Password Hashing**: Uses **Argon2id** via `argon2.PasswordHasher()` (`argon2-cffi`). Plaintext passwords are never stored, logged, or returned.
- **Access Tokens**: Short-lived HS256 JWTs (`ACCESS_TOKEN_EXPIRE_MINUTES=15` by default).
- **Refresh Token Rotation**: Cryptographically random 32-byte refresh tokens stored as SHA-256 hashes in SQLite (`refresh_tokens`), rotated on every `/api/auth/refresh` call and revoked on `/api/auth/logout`, password change, or account deactivation.
- **Cookie & Bearer Support**: Issues `HttpOnly`, `SameSite=Lax` cookies (`aquasense_access`, `aquasense_refresh`) plus `aquasense_csrf` double-submit token for cookie-authenticated mutations.

## 2. First Administrator Bootstrap
No default administrator username or password is hardcoded in source code or documentation.
1. **Environment Variables** (`BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_EMAIL`): Automatically initializes the first administrator on startup **only if 0 administrators exist**.
2. **One-Time Setup Endpoint** (`POST /api/auth/bootstrap-admin`): Protected by `BOOTSTRAP_SETUP_SECRET`; permanently disabled (`403 Forbidden`) once an administrator account exists.
