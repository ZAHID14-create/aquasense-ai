# Project Architecture — AquaSense AI (V2)

## 1. Overview
**AquaSense AI** (AI-Based Water Quality Analysis and Intelligent Purification Recommendation System) is a full-stack academic engineering platform for evaluating Karnataka water sources across four independent water-use categories, performing exploratory and statistical data science, running an eight-algorithm AI reasoning/optimization/ML suite, recommending same-district alternative water sources, and providing a domain-specific purification chatbot.

In **Phase 1**, only the project structure, dataset inspection, data-quality audit, and architectural specifications are established. No models are trained and no application modules are implemented yet.

## 2. System Layers & Responsibilities

### 2.1 Frontend (`frontend/`)
- **Framework & Build**: React.js + Vite
- **Styling & UI Components**: Tailwind CSS + shadcn/ui + Lucide React
- **Data Visualization**: Recharts (statistical distributions, PCA projections, correlation heatmaps, exceedance charts)
- **Geospatial Mapping**: React Leaflet + OpenStreetMap (station markers, district filtering, alternative-source proximity visualization)
- **Responsibilities**:
  - Role-aware UI (Public User read-only views, Authorized Editor dataset workspace, Administrator governance & audit views).
  - Interactive water-source explorer, four-use assessment cards, alternative-source distance/suitability view, and purification chatbot interface.
  - Zero business-logic or threshold hardcoding in the frontend; all assessments, rankings, and permissions are served and enforced by the backend.

### 2.2 Backend (`backend/`)
- **API Framework**: Python + FastAPI + Pydantic
- **Data & Scientific Stack**: Pandas, NumPy, SciPy, openpyxl
- **AI/ML Stack**: Scikit-learn, XGBoost, SHAP (explainability), pgmpy (Bayesian Network)
- **Planned Package Layout**:
  - `app/config/`: Environment-driven settings (relative dataset paths, CORS, backup/report directories; no hardcoded usernames).
  - `app/data/`: Transactional dataset repository for XLSX/CSV reading, writing, validation, backups, versioning, and audit logging.
  - `app/schemas/`: Pydantic request/response contracts, water-use assessment schemas, RBAC user/role schemas.
  - `app/services/`: Rule-based Forward Chaining engine, four-use evaluator, Haversine alternative-source ranker, 8-algorithm AI/ML pipeline, Data Science/PCA service, RAG + fine-tuned chatbot service, and centralized synchronization coordinator.
  - `app/utils/`: Unit normalization helpers, coordinate validators, source-ID builders.

### 2.3 Storage & Dataset Flow (`datasets/`)
- **Primary Sources**:
  - `datasets/water_quality/CLEANED_combined_water_quality_by_district.xlsx` (sheet `CLE_combined_water_quality_by_d`, 2,342 rows × 60 cols; raw backup sheet `Backup_261113_163642` preserved untouched).
  - `datasets/purification_knowledge/Karnataka_Water_Purification_Reference_Standards_Audited.csv` (90 rows × 14 cols).
- **No Unnecessary Database in Phase 1**: Supplied XLSX/CSV files act as the primary source of truth, with CSV import/export and XLSX support, backed by `datasets/backups/` for future transactional edits.

## 3. Four Independent Water-Use Categories
Every selected water source will be evaluated **independently** across four categories:
1. **Drinking Water** (includes cooking and food preparation): Evaluated against verified BIS IS 10500:2012 limits in the audited standards CSV, keeping **Acceptable** and **Permissible** limits distinct.
2. **Domestic Non-Drinking Use** (bathing, washing clothes, cleaning floors and utensils): Because the audited CSV confirms **0/90** parameters have validated household-water numerical thresholds, the system must display **`Criteria not configured`** rather than substituting drinking or outdoor-bathing limits.
3. **Agricultural Irrigation**: Evaluated against verified FAO / CPCB Class E guidance where numerical criteria exist (27/90 parameters in CSV), noting crop/soil/method dependencies.
4. **Aquatic Life**: Evaluated against verified CPCB Class D (wildlife/fisheries) criteria where numerical criteria exist (6/90 parameters in CSV, e.g., DO ≥ 4.0 mg/L, pH 6.5–8.5, free ammonia ≤ 1.2 mg/L requiring pH/temperature speciation).

## 4. Future Role-Based Access Control (RBAC) Architecture
Backend-enforced RBAC (not implemented in Phase 1) will support three roles:
- **Administrator**: Full access — manage user accounts, roles, and permissions; edit both datasets; add/delete rows and columns; review audit logs; restore previous dataset versions.
- **Authorized Editor**: View both datasets; add/edit permitted records, new sources, and observations; add columns; update purification knowledge; cannot manage administrator accounts.
- **Public User**: Read-only access — search/filter datasets, inspect water sources, view charts and reports; cannot add, edit, or delete data.

## 5. Future Alternative-Source Recommendation Engine
Within the same selected district, candidate sources will be ranked using:
- Water-quality assessment for the selected intended use (insufficiently assessed sources must never be recommended as safe).
- Severity of verified criterion exceedances.
- Geographic distance from the impure source via the **Haversine formula** using validated `Latitude` and `Longitude`.
- Data completeness (number of non-missing relevant parameters).
- Sampling-date recency (currently unavailable in `CLE_combined_water_quality_by_d`; planned for future observation rows that include sampling dates).
- Comparability of measurements (matching units and water-type context).
