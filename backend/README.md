# AquaSense AI Backend (Phase 2)

Python 3.11.9 + FastAPI backend providing centralized dataset loading, validation, composite source identity, version tracking, and read-only REST APIs for AquaSense AI (V2).

## Virtual Environment & Startup (PowerShell)

```powershell
cd "C:\Users\MOHAMED ZAHIDULLA\OneDrive\Desktop\Water Quality Analysis V2\backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running Automated Tests

```powershell
cd "C:\Users\MOHAMED ZAHIDULLA\OneDrive\Desktop\Water Quality Analysis V2\backend"
.\.venv\Scripts\python.exe -m pytest -v
```

## Configuration

Copy `.env.example` to `.env` if custom relative paths or CORS origins are needed. By default, `app/config/settings.py` resolves `../datasets/water_quality/CLEANED_combined_water_quality_by_district.xlsx` (sheet `CLE_combined_water_quality_by_d`) and `../datasets/purification_knowledge/Karnataka_Water_Purification_Reference_Standards_Audited.csv` relative to `backend/`.
