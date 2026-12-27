# Security Implementation — AquaSense AI (Phase 8)

1. **Zero Client-Side Role Trust**: Removed all Phase 7 `X-User-Role` checks. Identity and role are resolved exclusively from verified HS256 JWTs + active user lookup in SQLite.
2. **HTTP Status Codes**: `401 Unauthorized` for missing/expired/invalid tokens or inactive accounts; `403 Forbidden` for authenticated users lacking the required role.
3. **CSRF Protection**: State-changing requests (`POST`, `PATCH`, `DELETE`) using cookie authentication require matching `X-CSRF-Token` header and `aquasense_csrf` cookie.
4. **Secret Management**: `JWT_SECRET_KEY` and `BOOTSTRAP_SETUP_SECRET` are loaded from `.env` / environment variables (with an ephemeral per-process `secrets.token_urlsafe(48)` fallback in dev).
5. **No Credential Leakage**: Password hashes, JWTs, and refresh tokens are never returned by APIs or written to audit logs.
