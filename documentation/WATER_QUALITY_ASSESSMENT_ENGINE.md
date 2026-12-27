# Water-Quality Assessment Engine — AquaSense AI (Phase 3)

## 1. Overview
`WaterQualityAssessmentEngine` (`app/services/assessment/engine.py`) evaluates any water source (`source_id`) or observation (`observation_id`) retrieved from `CentralDataManager` independently across **four water-use categories**.

## 2. Four Independent Water-Use Categories
1. **Drinking Water** (`drinking_water`):
   - Reference: BIS IS 10500:2012 (Second Revision), verified from `Karnataka_Water_Purification_Reference_Standards_Audited.csv`.
   - Keeps **Acceptable** and **Permissible** limits distinct (`within_acceptable`, `within_permissible`).
   - `Uranium(mg/L)` is marked `Criteria not configured` (`dw_qualified=True`) because the CSV notes competing WHO/USEPA (`0.03 mg/L`) vs. AERB (`0.06 mg/L`) bases.
2. **Domestic Non-Drinking Use** (`domestic_non_drinking`):
   - Covers bathing, washing clothes, cleaning floors and utensils (cooking/food preparation is assessed under Drinking Water).
   - Always returns **`Criteria not configured`** (`unconfigured_criteria=90`), as the audited CSV establishes no universal household-water numerical threshold.
3. **Agricultural Irrigation** (`agricultural_irrigation`):
   - Reference: FAO Irrigation & Drainage Paper 29 Rev. 1 / CPCB Class E.
   - Notes crop, soil, and irrigation-method (surface vs. sprinkler/drip) dependencies.
4. **Aquatic Life** (`aquatic_life`):
   - Reference: CPCB Designated Best Use Class D (wildlife & fisheries: `Dissolved Oxygen ≥ 4.0 mg/L`, `pH 6.5–8.5`, `Free Ammonia ≤ 1.2 mg/L`).
   - Free ammonia is speciated from total ammonia-N and pH (Emerson et al., 1975) rather than comparing total ammonia-N directly against `1.2 mg/L`.

## 3. Statuses & Coverage Guardrails
- Statuses: `Meets configured criteria`, `Exceeds configured criteria`, `Insufficient data`, `Criteria not configured`.
- A source with `< 3` measured drinking-water parameters (or `< 2` for irrigation/aquatic life) and no exceedances is classified as **`Insufficient data`**, never as safe.
- Every response reports `parameters_assessed`, `applicable_parameters_total`, `missing_measurements`, `unconfigured_criteria`, `coverage_pct`, triggered rules, and explicit disclaimers.
