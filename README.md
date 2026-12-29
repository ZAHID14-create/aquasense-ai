# AquaSense AI — Karnataka Water Quality Analysis & Intelligent Purification Recommendation System

**GitHub Repository:** https://github.com/ZAHID14-create/aquasense-ai

**Live Demo:** https://aquasense-ai.pages.dev/

AquaSense AI is an academic and engineering full-stack platform for exploring Karnataka water-quality monitoring data, performing four-category water-use screening assessments, running hydrochemical and statistical analytics, invoking integrated AI/ML and reasoning modules, generating rule-based purification recommendations, discovering nearby same-district alternative water sources, and managing datasets with role-based access control.

> **Important Notice:** All automated assessments in this system are screening outputs against configured reference thresholds and project data. They do **not** constitute laboratory certification, regulatory approval, or a guarantee that water is safe to drink.

---

## 1. Key Features

- **Interactive Karnataka Water Map**: Displays validated water-quality observations on OpenStreetMap using React Leaflet (`leaflet` + `react-leaflet`) with district, agency, water-type, search, and suitability status filtering, plus source inspection and PDF report downloads. *(Note: Marker clustering is not installed in `frontend/package.json`; markers are rendered directly at their coordinates.)*
- **Four Independent Water-Use Assessments**: Separate screening evaluations for Drinking Water, Domestic Non-Drinking (project-configured irrigation proxy when present in the master CSV), Agricultural Irrigation, and Aquatic Life.
- **Data Science & Hydrochemical Analytics**: 12-stage backend analytics workflow exposed via FastAPI covering schema discovery, data-quality auditing, distributions, correlations, feature engineering, PCA, clustering diagnostics, and IQR/Z-score outliers.
- **AI/ML Algorithms & Reasoning Techniques**: Integrated implementations for Random Forest, XGBoost, K-Means, Isolation Forest, Bayesian Network, Genetic Algorithm framework, rule-based Forward Chaining, Case-Based Reasoning, and Constraint Satisfaction.
- **Rule-Based Water Purification Recommendations**: Matches identified water-quality exceedances directly to treatment methods, substances/media, operating conditions, limitations, and provenance from the master purification CSV (`AquaSense_AI_Master_Purification_Knowledge.csv`).
- **Separate RAG Knowledge Retrieval Backend**: A standalone TF-IDF dense retrieval and chat API (`/api/chat/*`) exists on the backend with citations, insufficient-evidence refusal, and prompt-injection checks; it is **not** connected to the public frontend navigation bar or the purification recommendation engine.
- **Same-District Alternative Water-Source Discovery**: Filters strictly to the selected source's district and `Meets configured criteria` (GREEN) candidates, ranked by ascending Haversine distance (km).
- **Excel-Style Dataset Management**: Virtualized spreadsheet editor supporting inline edits across all columns, multi-cell selection/copy/paste, dynamic column creation and impact-checked deletion, `.xlsx` import preview/commit (administrators), `.csv`/`.xlsx` export, working-copy persistence, backups, and restoration.
- **Distinct PDF Reports**: Generates separate ReportLab PDF reports for Karnataka Water Map source screening (`GET /api/reports/source/{source_id}/pdf`) and Water Purification guidance (`GET /api/reports/source/{source_id}/purification-pdf`).
- **Authentication, RBAC & Internal Synchronization**: Argon2id password hashing, HS256 JWT + HttpOnly cookies (`path="/"`) + CSRF double-submit protection, automatic session refresh in `AuthContext`, audit logging, SQLite-backed internal synchronization jobs/events, and Server-Sent Events (`/api/data/events`). The **Synchronization Monitor UI** has been removed from the frontend; internal backend synchronization services remain active.

---

## 2. Water-Use Assessment Methodology

The assessment engine (`backend/app/services/assessment/engine.py`) evaluates each water source or observation independently across four categories using `backend/app/services/assessment/standards_registry.py` and the active purification knowledge CSV.

| Category | Configured Reference Basis | Current Behavior & Notes |
| --- | --- | --- |
| **Drinking Water** *(including cooking & food preparation)* | BIS IS 10500:2012 | Distinguishes acceptable vs. permissible limits where defined. Missing measurements are preserved as missing (never coerced to `0`). Recorded `Arsenic = 0 mg/L` is flagged as `Qualified / Requires verification` rather than confirmed compliance because the dataset does not specify whether `0` means true absence, BDL substitution, or missing encoding. |
| **Domestic Non-Drinking** | Project-configured proxy (`Domestic_Use_Criteria_Source` in master CSV) | When `Domestic_Use_Criteria_Source` specifies an irrigation proxy, `_evaluate_domestic()` reuses `Irrigation_Limit_or_Guidance` as a **project-configured proxy criterion** and attaches a disclaimer stating it is **not** an official government domestic-use standard and is `DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED`. If no proxy is configured, it returns `Criteria not configured`. *(See [documentation/KNOWN_LIMITATIONS.md](documentation/KNOWN_LIMITATIONS.md) for the historical baseline note.)* |
| **Agricultural Irrigation** | FAO Irrigation and Drainage Paper 29 Rev. 1 / CPCB Class E | Screens applicable parameters against configured irrigation limits and notes that real-world suitability depends on crop tolerance, soil drainage, and irrigation method. |
| **Aquatic Life** | CPCB Class D + Emerson et al. (1975) speciation | Evaluates configured aquatic-life criteria and computes un-ionized free ammonia (`NH3-N`) from total ammonia-N, pH, and temperature (defaulting to `25 °C` when temperature is missing and flagging that default). |

**Screening Limitations:**
- Categories with fewer than `3` assessed applicable parameters (`MIN_ASSESSED_FOR_SUFFICIENCY = 3`) are treated carefully for sufficiency rather than assumed safe.
- Unconfigured parameters are never assigned invented universal numeric thresholds.
- Automated screening never certifies water as potable or regulatorily compliant.

---

## 3. AI/ML Algorithms and Reasoning Techniques

AquaSense AI distinguishes **machine-learning models**, **probabilistic models**, **rule-based reasoning**, and **optimization frameworks**. Exploratory or experimental models are **not** deployed or approved for production decision-making.

| Component | Category | Source Module | Implementation & Validation Status | Details & Saved Metadata |
| --- | --- | --- | --- | --- |
| **Random Forest** | Machine Learning (Supervised) | `backend/app/services/ai/random_forest.py` | Implemented — Experimental / `Validation Pending` (`Not Deployed`) | Classifies `water_type` (`Groundwater` vs. `Surface water`) using Scikit-learn. Saved metadata: `rf-v1.0.0` (`training_dataset_version: 1`, split `1302/301/401`). |
| **XGBoost** | Machine Learning (Supervised) | `backend/app/services/ai/xgboost_pipeline.py` | Implemented — Experimental / `Validation Pending` (`Not Deployed`) | Predicts `chloride_high` (`Chloride > 250 mg/L`). Saved metadata: `xgb-v1.0.0` (`training_dataset_version: 1`, split `1233/284/379`). |
| **K-Means** | Machine Learning (Unsupervised) | `backend/app/services/ai/kmeans_clustering.py` | Implemented — `Exploratory` (`Not Deployed`) | Exploratory Groundwater clustering on `1,580` complete-case rows (`10` physicochemical features). Saved metadata: `kmeans-v1.0.0` (`selected_k: 3`, Silhouette `0.5123`, Davies-Bouldin `0.7289`). |
| **Isolation Forest** | Machine Learning (Unsupervised) | `backend/app/services/ai/isolation_forest.py` | Implemented — `Exploratory` (`Not Deployed`) | On-demand multivariate anomaly detection over core physicochemical features. Returns `insufficient_data` when a source lacks required measurements. |
| **Bayesian Network** | Probabilistic Model | `backend/app/services/ai/bayesian_network.py` | Implemented — `Validation Pending` (`Not Deployed`) | Discretized CPT/BDeu probabilistic inference using `pgmpy`. Awaiting held-out probabilistic validation. |
| **Genetic Algorithm** | Optimization Framework | `backend/app/services/ai/genetic_algorithm.py` | Partially dependent on external inputs (`unavailable` / `Validation Pending`) | Optimization framework is implemented, but returns `status: "unavailable"` because validated quantitative treatment-stage cost and percentage removal-efficiency tables are missing from the purification CSV. |
| **Forward Chaining** | Rule-Based Reasoning Engine | `backend/app/services/ai/forward_chaining.py` | Implemented and operational (`rule_engine`) | Standards-based rule engine (not an ML model) driving threshold evaluation and treatment rule mapping. |
| **Case-Based Reasoning (CBR)** | Supporting Reasoning Technique | `backend/app/services/ai/case_based_reasoning.py` | Implemented and operational | Finds similar spatial/station-level monitoring cases (not time-series history, since sampling dates are absent). |
| **Constraint Satisfaction (CSP)** | Supporting Reasoning Technique | `backend/app/services/ai/constraint_satisfaction.py` | Implemented and operational | Filters feasible purification treatment options against operational constraints. |
| **CatBoost** | Machine Learning (Supervised) | *(None)* | **Not Implemented** | `catboost` is not in `backend/requirements.txt`, not installed in `.venv`, and no CatBoost module exists in `backend/app/services/ai/`. Tracked honestly as `Not Implemented` in model registry metadata. |

> **Explainability Note:** `shap` is listed in `backend/requirements.txt` as an explainability tool (not a separate ML algorithm) for Random Forest and XGBoost, but native library loading is blocked by Windows Application Control on this host (see [documentation/KNOWN_LIMITATIONS.md](documentation/KNOWN_LIMITATIONS.md)).

---

## 4. Data Science and Hydrochemical Analytics

The analytics API (`backend/app/api/analytics.py`) exposes a **12-stage workflow** (`TWELVE_STAGE_WORKFLOW`) backed by modular services under `backend/app/services/analytics/`:

1. Data collection and integration
2. Data quality assessment (`data_quality_service.py`)
3. Data cleaning (non-destructive; missing values preserved as `NaN`)
4. Data preprocessing (`schema_service.py`)
5. Exploratory Data Analysis (`eda_service.py`)
6. Descriptive statistics (`eda_service.py`)
7. Correlation analysis — Pearson & Spearman (`correlation_pca_service.py`)
8. Feature engineering (`correlation_pca_service.py`)
9. Principal Component Analysis (PCA) (`correlation_pca_service.py`)
10. Machine learning analysis (`outlier_ml_service.py`)
11. Model evaluation & outlier diagnostics — IQR & Z-score (`outlier_ml_service.py`)
12. Interpretation and reporting (`public_insights_service.py`)

Public analytics views on the dashboard cover dataset overview, district/water-type/agency distributions, parameter statistics, and data availability.

---

## 5. Purification Recommendations and Knowledge Retrieval

These two subsystems are **separate** in the codebase:

- **Rule-Based Purification Recommendations (`backend/app/services/purification/recommendation_service.py`)**:
  - Uses `WaterQualityAssessmentEngine`, `ForwardChainingService`, and `ConstraintSatisfactionService` directly over the active master CSV (`AquaSense_AI_Master_Purification_Knowledge.csv`).
  - Does **not** depend on or invoke `RAGKnowledgeService`.
  - Surfaces treatment methods, substances/media, operating conditions, notes/limitations, and reference provenance without inventing dosages, contact times, or removal efficiencies.
- **RAG Knowledge Retrieval Backend (`backend/app/services/chatbot/rag_service.py`, `/api/chat/*`)**:
  - Implements a TF-IDF dense embedder (`TfidfDenseEmbedder`) over the purification knowledge CSV with citations, insufficient-evidence refusal (`INSUFFICIENT_EVIDENCE_MSG`), and regex-based prompt-injection detection (`INJECTION_PATTERNS`).
  - Exists as a separate backend API/service and is **not** linked in the public frontend navigation bar.

---

## 6. Alternative Water-Source Discovery

Implemented in `backend/app/services/alternatives/alternative_service.py`:

- **Strict same-district filtering**: Candidates are drawn exclusively from the selected source's district.
- **Strict GREEN suitability filter**: Only candidates whose independent assessment status for the selected water-use category is `Meets configured criteria` are eligible.
- **Primary ranking factor**: Ascending geographical distance in kilometers computed via the Haversine formula (`haversine_km`, tie-broken by `source_id`).
- **Coordinate validation**: Selected sources or candidates with missing/invalid latitude or longitude are excluded and counted transparently. Same-district distances greater than `150 km` are flagged as suspicious for coordinate verification.

---

## 7. Architecture and Technology Stack

### Frontend (`frontend/package.json`)
- **Framework & Build**: React `^18.3.1`, TypeScript `^5.6.3`, Vite `^6.0.3`
- **Styling & Icons**: Tailwind CSS `^3.4.15`, `clsx`, `tailwind-merge`, Lucide React `^0.460.0`
- **Mapping & Charts**: Leaflet `^1.9.4`, React Leaflet `^4.2.1`, OpenStreetMap tiles, Recharts `^2.15.4`
- **HTTP & Testing**: Axios `^1.7.9`, Vitest `^2.1.8`, Testing Library (`@testing-library/react`, `@testing-library/jest-dom`), `jsdom`

### Backend (`backend/requirements.txt`)
- **Runtime & Web**: Python `3.11.9`, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, `python-dotenv`
- **Data Processing**: Pandas, NumPy, SciPy, `openpyxl`
- **ML & Probabilistic**: Scikit-learn, XGBoost, `pgmpy`, `shap` *(blocked on Windows Application Control; see limitations)*
- **PDF Reporting**: ReportLab
- **Security & Persistence**: `argon2-cffi`, `PyJWT`, SQLite (`app/data/aquasense_state.db`)
- **Testing**: `pytest`, `httpx`

### Directory Overview
```text
Water Quality Analysis V2/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routers (auth, users, data_management, water_quality, assessment, purification, alternatives, analytics, ai, reports, admin, sync, chat, system)
│   │   ├── config/         # Environment-based settings (settings.py)
│   │   ├── data/           # SQLite state DB and models_meta JSON files
│   │   ├── middleware/     # Security headers and error handlers
│   │   ├── repositories/   # Dataset loaders and SQLite state store
│   │   ├── schemas/        # Pydantic v2 request/response schemas
│   │   └── services/       # Assessment, purification, alternatives, analytics, ai, reports, sync, auth, chatbot
│   ├── tests/              # pytest integration and unit test suite
│   ├── .env.example        # Environment configuration template
│   └── requirements.txt
├── datasets/
│   ├── water_quality/      # Original baseline Excel workbook (preserved)
│   ├── purification_knowledge/ # Active master purification CSV (preserved)
│   ├── working/            # Editable working CSV copies created on modification
│   └── backups/            # Automatic & manual backup snapshots
├── documentation/          # Phase reports, architecture docs, and KNOWN_LIMITATIONS.md
├── frontend/
│   ├── src/
│   │   ├── components/     # Dashboard, Map, Alternatives, Purification, Dataset Management, Users, Audit & Backups
│   │   ├── context/        # AuthContext (Bearer + cookie + CSRF + automatic refresh)
│   │   ├── services/       # API client and SSE event subscription
│   │   ├── test/           # Vitest unit/component test suite
│   │   ├── types/
│   │   └── utils/
│   └── package.json
├── start_aquasense.ps1     # Windows startup script
└── README.md
```

---

## 8. Dataset Information

Original dataset files are preserved untouched. Authorized edits are persisted as working copies in `datasets/working/` with automatic pre-commit backup snapshots saved under `datasets/backups/`.

| Dataset | Active Baseline File | Sheet / Schema | Verified Baseline Counts |
| --- | --- | --- | --- |
| **Water Quality** | `datasets/water_quality/CLEANED_combined_water_quality_by_district.xlsx` | Primary sheet: `CLE_combined_water_quality_by_d` | `2,342` observations, `59` original Excel columns (`60` columns including derived/working field), `2,311` unique station names, `29` represented Karnataka districts |
| **Purification Knowledge** | `datasets/purification_knowledge/AquaSense_AI_Master_Purification_Knowledge.csv` | Master CSV schema | `90` rows, `35` columns |

> **Note:** The workbook's second sheet (`Backup_261113_163642`) is intentionally excluded from the primary sheet. Two Karnataka districts (`Chikkaballapura` and `Vijayanagara`) have zero monitoring observations in the baseline dataset and are displayed cleanly as empty states.

---

## 9. User Roles and Permissions

Backend authorization is enforced strictly by role via `require_roles(...)` in `backend/app/api/deps.py` (never by username, email, or client-supplied role headers).

| Role | Access Scope |
| --- | --- |
| `public_user` | Read-only access to Home Dashboard, Karnataka Water Map, Alternative Water Sources, Water Purification, Datasets (both tables + CSV download), PDF reports, and read-only public API endpoints. |
| `authorized_editor` | All public access plus Excel-style inline cell editing, adding observations/standards, adding dynamic columns, CSV/XLSX export, own audit history, and read-only views of Users and Audit & Backups. **Cannot** delete rows/columns, import `.xlsx`, manage users, or create/restore backups. |
| `administrator` | Full role-based access to both datasets (including row deletion, impact-checked column deletion, `.xlsx` import preview/commit), user account management, full audit logs, backup creation, dataset restoration, and backend sync/recompute APIs. Every existing and newly created `administrator` account receives identical permissions automatically. |

### Authentication & Session Handling
- Passwords hashed with **Argon2id** (`argon2-cffi`).
- **HS256 JWT** access tokens paired with rotating **refresh tokens** stored in SQLite.
- Auth and CSRF cookies are issued with `path="/"` (`aquasense_access`, `aquasense_refresh`, `aquasense_csrf`).
- State-changing cookie-authenticated requests require matching `X-CSRF-Token` header.
- `AuthContext` (`frontend/src/context/AuthContext.tsx`) retains access/CSRF tokens in memory, sends `Authorization: Bearer` when present, and intercepts `401` responses to transparently call `POST /api/auth/refresh` and retry the request.

### Synchronization Infrastructure
- Dataset edits flow through `CentralDataManager`, `DataEditingService`, and `SynchronizationCoordinator` with optimistic concurrency (`expected_version`), SHA-256 checksums, SQLite event/job tracking, cache invalidation, and SSE notifications (`/api/data/events`).
- The **Synchronization Monitor UI** has been removed from the frontend; internal backend synchronization and `/api/sync/*` endpoints remain available for internal services and testing.

---

## 10. Installation and Environment Setup (Windows 11)

1. **Create and populate the backend virtual environment**:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```
2. **Configure environment variables**:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
   Edit `backend/.env` locally to set `API_PREFIX=/api`, a strong `JWT_SECRET_KEY`, and `BOOTSTRAP_SETUP_SECRET` (do not commit real secrets or passwords).
3. **Install frontend dependencies**:
   ```powershell
   cd frontend
   npm install
   ```

---

## 11. Startup Instructions

**Option A — Startup Script (`start_aquasense.ps1`)**:
```powershell
powershell -ExecutionPolicy Bypass -File .\start_aquasense.ps1
```

**Option B — Manual Startup (two terminals)**:
- **Backend (FastAPI)**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
- **Frontend (Vite)**:
  ```powershell
  cd frontend
  npm run dev -- --host 127.0.0.1 --port 5173
  ```

Access the application at `http://127.0.0.1:5173` and FastAPI interactive docs at `http://127.0.0.1:8000/docs`.

---

## 12. Testing and Validation

- **Backend tests (`pytest`)**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Frontend unit/component tests (`vitest`)**:
  ```powershell
  cd frontend
  npm test -- --run
  ```
- **Frontend TypeScript check & production build**:
  ```powershell
  cd frontend
  npx tsc --noEmit
  npm run build
  ```

---

## 13. Known Limitations

See [documentation/KNOWN_LIMITATIONS.md](documentation/KNOWN_LIMITATIONS.md) for the repository's documented baseline limitations. Additional verified notes from the current codebase:

- **District coverage**: `29` of `31` Karnataka districts are represented in the baseline Excel sheet (`Chikkaballapura` and `Vijayanagara` have zero records).
- **Missing sampling dates**: Temporal trend analysis is unavailable; CBR reflects spatial/station analogies rather than time-series history.
- **Domestic Non-Drinking proxy note**: `documentation/KNOWN_LIMITATIONS.md` states `Criteria not configured`, whereas the active `AquaSense_AI_Master_Purification_Knowledge.csv` configures `Domestic_Use_Criteria_Source` as an **irrigation-based proxy** used by `_evaluate_domestic()` with explicit draft/proxy disclaimers.
- **CatBoost**: Not implemented (`catboost` is not installed or listed in `backend/requirements.txt`).
- **Genetic Algorithm**: Returns `unavailable` for quantitative optimization without validated stage cost and removal-efficiency tables.
- **SHAP explainability**: Native library loading is blocked by Windows Application Control on this host.
- **LLM fine-tuning**: Blocked (`training_blocked`) on CPU-only host without CUDA GPU / `torch`/`transformers`/`peft`.
- **Unvalidated ML models**: Random Forest, XGBoost, K-Means, Isolation Forest, and Bayesian Network are exploratory or awaiting formal validation and are **not** production-deployed.
- **Local execution only**: Configured for local Windows 11 execution (`127.0.0.1:5173` / `127.0.0.1:8000`).

---

## 14. Future Improvements

- Collect validated monitoring data for `Chikkaballapura` and `Vijayanagara` and include standardized sampling dates for temporal trend analysis.
- Supply verified domestic non-drinking regulatory criteria to replace the current project-configured irrigation proxy.
- Supply verified treatment-stage cost and percentage removal-efficiency data to enable quantitative Genetic Algorithm optimization.
- Complete formal validation, calibration, and artifact persistence for supervised/probabilistic ML models before any production deployment.
- Re-enable CatBoost only if `catboost` is added to project dependencies and integrated with reproducible evaluation pipelines.
- Configure cloud deployment, TLS (`COOKIE_SECURE=true`), and production-grade secret management.
