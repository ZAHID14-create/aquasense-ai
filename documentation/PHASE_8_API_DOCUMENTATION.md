# Phase 8 API Documentation — AquaSense AI (V2)

Base URL: `http://127.0.0.1:8000/api`

## Authentication (`/auth`)
- `POST /auth/bootstrap-admin` — One-time admin creation (protected by `BOOTSTRAP_SETUP_SECRET`; disabled once an admin exists).
- `POST /auth/login` — Verifies Argon2id password, sets `HttpOnly` access/refresh cookies + `aquasense_csrf`, returns JWT + user profile.
- `POST /auth/refresh` — Rotates refresh token cookie and issues new access token.
- `POST /auth/logout` — Revokes refresh token and clears cookies.
- `GET /auth/me` — Returns authenticated user.
- `POST /auth/change-password` — Changes password and revokes all active refresh tokens.

## User Management (`/users` — Administrator Only)
- `GET /users`, `POST /users`, `GET /users/{user_id}`, `PATCH /users/{user_id}`, `POST /users/{user_id}/reset-password`, `POST /users/{user_id}/activate`, `POST /users/{user_id}/deactivate`.

## Transactional Dataset Management (`/data-management`)
- `POST /data-management/water-quality/records` (`authorized_editor`, `administrator`)
- `PATCH /data-management/water-quality/records/{record_id}` (`authorized_editor`, `administrator`)
- `DELETE /data-management/water-quality/records/{record_id}` (`administrator`)
- `POST /data-management/water-quality/columns` (`authorized_editor`, `administrator`)
- `GET /data-management/water-quality/export?format=csv|xlsx`
- `POST /data-management/purification/records`, `PATCH /data-management/purification/records/{record_id}`, `DELETE /data-management/purification/records/{record_id}`, `POST /data-management/purification/columns`, `GET /data-management/purification/export`
- `GET /data-management/dynamic-columns`, `GET /data-management/audit-history`

## Admin Audit & Backups (`/admin` — Administrator Only)
- `GET /admin/audit-logs`, `GET /admin/backups`, `POST /admin/backups`, `POST /admin/restore/{version_id}`
