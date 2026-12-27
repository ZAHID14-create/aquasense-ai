# Final System Architecture — AquaSense AI (V2)

## 1. High-Level Architecture

AquaSense AI (V2) is a full-stack water quality analysis, multi-use assessment, and intelligent purification recommendation platform for Karnataka water sources, built with a **React + TypeScript + Vite** frontend and a **Python + FastAPI** backend backed by a centralized data management layer and SQLite transactional state store.

```text
React / Vite Frontend (Port 5173)
  ├── Karnataka Map & Filters (React Leaflet + OpenStreetMap + MarkerCluster)
  ├── Data Science & Analytics Dashboard (12-stage workflow, EDA, PCA, Outliers)
  ├── Eight Selected AI Techniques Explorer
  ├── Alternative Water Sources & Purification Recommendations
  ├── AI Purification Assistant (RAG + Citations + Grounded Refusal)
  ├── Transactional Dataset Management (Editor / Admin)
  ├── User Management, Audit Logs & Backups (Admin)
  └── Synchronization Monitor & Live SSE Client (/api/data/events)
          │
          ▼  (Vite /api proxy -> http://127.0.0.1:8000/api)
FastAPI Backend (Port 8000)
  ├── CentralDataManager (Single Source of Truth, Thread-Safe RLock, Caching)
  │     ├── WaterQualityRepository -> CLEANED_combined_water_quality_by_district.xlsx
  │     │     (Primary sheet: CLE_combined_water_quality_by_d, 2,342 observations)
  │     └── PurificationRepository -> Karnataka_Water_Purification_Reference_Standards_Audited.csv
  │           (90 audited parameter standards)
  ├── WaterQualityAssessmentEngine (4 independent water-use categories)
  ├── Eight Selected AI Services (FC, BN, CBR, CSP, GA, RF, K-Means, XGBoost)
  ├── Analytics Services (Data Quality, EDA, Correlation/PCA, Outliers/ML)
  ├── Purification & Same-District Haversine Alternative Source Services
  ├── RAGKnowledgeService (TfidfDenseEmbedder + Prompt-Injection Sanitization)
  ├── AuthService & RBAC (Argon2id, HS256 JWT, HttpOnly Cookies, CSRF Double-Submit)
  ├── DataEditingService (Atomic working copies, Backups, Optimistic Concurrency)
  └── SynchronizationCoordinator (SQLite Outbox, Dependency Registry, LKG Preservation)
```

## 2. Core Architectural Guarantees

- **Centralized Data Management**: All API routers and services read exclusively from `CentralDataManager`. No duplicate dataset-loading logic exists across endpoints.
- **Original Dataset Preservation**: The original Excel and CSV files under `datasets/water_quality/` and `datasets/purification_knowledge/` are never overwritten; transactional edits operate on atomic working copies in `datasets/working/` with timestamped backups in `datasets/backups/`.
- **Four-Category Independence**: Drinking Water (BIS IS 10500:2012 acceptable vs. permissible limits), Domestic Non-Drinking (`Criteria not configured`), Agricultural Irrigation (FAO / CPCB Class E), and Aquatic Life (CPCB Class D with Emerson free-ammonia speciation) are evaluated independently.
- **Event-Driven Synchronization**: Dataset commits write to a durable SQLite outbox (`sync_events`, `sync_jobs`), invalidate caches, recompute affected downstream components in dependency order, update the RAG vector index when purification standards change, and push live SSE notifications to the frontend.
