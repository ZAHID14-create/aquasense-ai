# Dynamic Schema Management — AquaSense AI (Phase 8)

**Endpoints**: `POST /api/data-management/water-quality/columns`, `POST /api/data-management/purification/columns`, `GET /api/data-management/dynamic-columns`

## Required Metadata
Adding a column requires:
- `column_name`, `description`, `data_type` (`float|int|string|date`), `unit` (optional), `parameter_category`, `validation_rules` (optional).

## Safety Guardrail
All newly added columns are registered in SQLite (`dynamic_columns`) with:
- `suitable_for_assessment = 0` (`False`)
- `suitable_for_analytics = 0` (`False`)

They are **never** silently added to drinking-water criteria, Forward Chaining rules, or ML feature matrices until explicitly configured and validated.
