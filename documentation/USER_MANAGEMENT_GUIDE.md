# User Management & Bootstrap Guide — AquaSense AI (Phase 8)

## 1. Secure First-Administrator Initialization
No default credentials are shipped in code or documentation. Choose one method:
- **Option A (`.env` Startup Bootstrap)**: Set `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_PASSWORD` (min 8 chars), and `BOOTSTRAP_ADMIN_EMAIL` in `backend/.env` before starting Uvicorn. Once created, remove the password from `.env`.
- **Option B (One-Time Setup API)**: Set `BOOTSTRAP_SETUP_SECRET` in `backend/.env` and call `POST /api/auth/bootstrap-admin` once. Subsequent calls return `403 Forbidden`.

## 2. Administrator User Management UI
Signed-in Administrators see the **Users** tab (`UserManagementPage.tsx`), supporting:
- Creating `public_user`, `authorized_editor`, and `administrator` accounts.
- Searching and filtering by role.
- Assigning roles, activating/deactivating accounts (with confirmation), and resetting passwords.
- Non-administrators attempting to access User Management see an **Access Denied** screen, and backend `/api/users` endpoints enforce `401`/`403`.
