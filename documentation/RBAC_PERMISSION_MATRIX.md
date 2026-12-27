# RBAC Permission Matrix — AquaSense AI (Phase 8)

All permissions are enforced on the FastAPI backend via `require_roles(...)` (`app/api/deps.py`). Client-supplied role headers (`X-User-Role`) are ignored.

| Capability | Public User | Authorized Editor | Administrator |
|---|:---:|:---:|:---:|
| View map, sources, assessments, analytics, alternatives, AI chat | Yes | Yes | Yes |
| Export water-quality & purification datasets (CSV/XLSX) | Yes | Yes | Yes |
| Add/edit water-quality records, fill verified missing values | No (`401`/`403`) | Yes | Yes |
| Add/edit purification knowledge records | No | Yes | Yes |
| Add dynamic columns with metadata | No | Yes | Yes |
| Reindex RAG knowledge base & prepare fine-tuning dataset | No | Yes | Yes |
| View editor-relevant audit history (`/data-management/audit-history`) | No | Yes | Yes |
| Delete records (`DELETE /data-management/.../records/{id}`) | No | No (`403`) | Yes |
| Trigger fine-tuning (`/chat/training/start`) | No | No (`403`) | Yes |
| Manage users, roles, activation, password resets (`/api/users`) | No | No (`403`) | Yes |
| View full audit logs, create backups, restore versions (`/api/admin`) | No | No (`403`) | Yes |
