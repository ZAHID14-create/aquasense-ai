# Final Deployment Guide — AquaSense AI (V2)

## 1. Target Environment

- **Operating System**: Windows 11 (native execution; WSL2 not required)
- **Python**: 3.11.9 (virtual environment at `backend/.venv`)
- **Node.js**: v18+ / npm (for React + Vite frontend)

## 2. Environment Configuration

Copy `backend/.env.example` to `backend/.env` and customize secrets before starting:

```powershell
Copy-Item backend\.env.example backend\.env
```

Key variables in `backend/.env`:
- `API_PREFIX=/api` (matches Vite proxy and frontend `baseURL: '/api'`)
- `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`
- `JWT_SECRET_KEY`: Replace with a strong random 64-character secret in production.
- `BOOTSTRAP_SETUP_SECRET`: One-time secret for initializing the first administrator account via `POST /api/auth/bootstrap-admin`.
- `COOKIE_SECURE=false` for local HTTP (`true` behind HTTPS reverse proxy).

## 3. Quick Start (Recommended)

From the project root (`Water Quality Analysis V2`), run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start_aquasense.ps1
```

This script verifies `backend/.venv`, `frontend/node_modules`, `backend/.env`, and both datasets, then launches:
- **FastAPI Backend**: `http://127.0.0.1:8000` (API Docs: `http://127.0.0.1:8000/docs`, Health: `http://127.0.0.1:8000/api/health`)
- **React/Vite Frontend**: `http://127.0.0.1:5173`

## 4. Manual Startup & Shutdown

**Backend**:
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend (Development)**:
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

**Frontend (Production Build)**:
```powershell
cd frontend
npm run build
```
The compiled static bundle is output to `frontend/dist/`.

**Shutdown**: Press `Ctrl+C` in each terminal window (or close the two PowerShell windows launched by `start_aquasense.ps1`).

## 5. First-Time Administrator Setup

No administrator credentials are hardcoded. When 0 administrators exist in `backend/app/data/aquasense_state.db`, either:
1. Set `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_PASSWORD`, and `BOOTSTRAP_ADMIN_EMAIL` in `backend/.env` before first startup, OR
2. Call `POST /api/auth/bootstrap-admin` with `BOOTSTRAP_SETUP_SECRET` (automatically disabled once an administrator exists).
