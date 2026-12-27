# Dynamic Data & Synchronization Architecture — AquaSense AI (V2)

This document defines the future (Phase 2+) architecture for authorized editing, versioning, validation, and centralized synchronization of both datasets, along with Role-Based Access Control (RBAC).

---

## 1. Supported Dataset Operations (Phase 2+)
Both `CLEANED_combined_water_quality_by_district.xlsx` (or its active CSV/XLSX mirror) and `Karnataka_Water_Purification_Reference_Standards_Audited.csv` must support:
- Adding rows, new water sources, and new sampling observations (with explicit `Sampling_Date` support).
- Editing individual cells and filling verified missing values.
- Adding new columns (schema extension with metadata registration).
- Editing purification knowledge rows.
- Deleting permitted records (soft-delete or versioned removal with audit trail).
- CSV import/export and XLSX import/export.

---

## 2. Transactional Integrity, Versioning, Backups & Concurrency
1. **Validation Gate**: Every write passes Pydantic schema & domain validation (coordinate bounds, non-negative concentrations, valid `Water_Type`, valid `District`, unit checks) before touching storage.
2. **Automatic Backups**: Before any mutating commit, the previous dataset file is snapshotted to `datasets/backups/` with an ISO timestamp and version ID.
3. **Dataset Versioning**: Monotonic version numbers (`v1`, `v2`, ...) + SHA-256 checksums tracked in a version manifest. Administrators can restore any previous version.
4. **Audit History**: Append-only audit log recording `timestamp`, `user_id`, `role`, `dataset`, `action`, `row_key`, `column`, `old_value`, `new_value`, and `reason`.
5. **Concurrent Editing Protection**: Optimistic concurrency control using dataset `version` / `ETag` tokens on edit requests, plus atomic file writes (write to temp file → validate → atomic rename under an in-process/file lock) to prevent partial writes or lost updates.

---

## 3. Centralized Data Synchronization Pipeline
Whenever an authorized user commits a validated dataset update, a central `DataSyncCoordinator` increments the active dataset version and triggers **differentiated downstream actions** (not all edits require the same cost):

| Downstream Component | Water-Quality Dataset Edit | Purification Standards CSV Edit | Execution Mode |
|---|---|---|---|
| **Dashboard Statistics & District Analytics** | Invalidate cache & recompute | No-op (unless thresholds changed) | **Automatic & Immediate** |
| **Karnataka Map & Source Details** | Invalidate spatial index & refresh | No-op | **Automatic & Immediate** |
| **Water-Use Assessments (Forward Chaining)** | Re-evaluate affected sources | Re-evaluate all sources against updated limits | **Automatic & Immediate** |
| **Alternative-Source Rankings** | Recompute affected district rankings | Recompute all district rankings | **Automatic & Immediate** |
| **Case-Based Reasoning (CBR) Case Base** | Update feature index & normalizers | Update treatment links | **Automatic (Async)** |
| **Purification Chatbot (RAG Index)** | Refresh source-context lookup | **Re-index vector/keyword knowledge base** | **Automatic (Async)** |
| **Reports & Exports** | Mark stale / regenerate on demand | Mark stale / regenerate on demand | **On-Demand** |
| **ML Models (RF, XGBoost, K-Means, BN)** | **Do NOT retrain on every CSV edit** | N/A | **Controlled & Validated Pipeline Only** |

### Controlled ML Retraining Policy
- Routine cell edits or single-row additions **do not** trigger automatic ML retraining.
- Retraining is triggered explicitly by an **Administrator** (or scheduled threshold policy after significant validated data growth), runs through a gated validation pipeline (schema check → CV evaluation → metric comparison against current production model), and promotes a new model version only if validation criteria pass.

---

## 4. Role-Based Access Control (RBAC) — Backend Enforced
Authentication and authorization will be enforced on every FastAPI endpoint (planned for Phase 2+, not implemented in Phase 1):

| Capability | Administrator | Authorized Editor | Public User |
|---|:---:|:---:|:---:|
| Search/filter datasets, view map, charts, reports, assessments | Yes | Yes | Yes |
| Edit datasets, add sources/observations, add columns, update CSV | Yes | Yes | No |
| Delete permitted records | Yes | Restricted | No |
| Review audit logs & restore dataset versions | Yes | No | No |
| Manage user accounts, roles & permissions | Yes | No | No |
| Trigger ML model retraining | Yes | No | No |
