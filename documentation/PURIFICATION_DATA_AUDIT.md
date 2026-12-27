# Purification Knowledge Dataset Audit

**Audited File**: `datasets/purification_knowledge/Karnataka_Water_Purification_Reference_Standards_Audited.csv`  
**Audit Policy**: Read-only inspection. No threshold values or treatment guidance were invented or modified.

---

## 1. Structural Summary
- **Total Records**: 90 rows
- **Total Columns**: 14 columns
- **Exact Duplicate Rows**: 0
- **Missing Values**: 0 cells missing across all 90 × 14 = 1,260 cells (0.0% missingness; explicit text placeholders are used where no standard exists).

### Column List (14 Columns)
1. `Parameter` (90 unique)
2. `Unit_or_Reporting_Basis` (27 unique)
3. `Parameter_Role` (51 unique)
4. `Drinking_Water_Limit` (61 unique)
5. `Domestic_Use_Limit` (1 unique)
6. `Irrigation_Limit_or_Guidance` (29 unique)
7. `Aquatic_Life_Limit_or_Guidance` (14 unique)
8. `Purification_Substances` (60 unique)
9. `Purification_Methods` (65 unique)
10. `Treatment_Conditions` (16 unique)
11. `Treatment_Notes_and_Limitations`
12. `Reference_Standard`
13. `Validation_Status` (17 unique)
14. `Applicable_Sampling_Point` (7 unique)

---

## 2. Water-Use Category Coverage

| Water-Use Category | Rows with Numeric / Actionable Criteria | Rows Without Numeric Criteria | Notes & Constraints |
|---|---:|---:|---|
| **Drinking Water** (`Drinking_Water_Limit`) | **68 / 90** | **22 / 90** | Based on BIS IS 10500:2012 (Tables 2, 3, 4, 5, 6). Keeps **Acceptable** and **Permissible** limits distinct. Includes qualitative (`Agreeable`) and microbiological (`not detectable in 100 mL`) rules. |
| **Domestic Non-Drinking Use** (`Domestic_Use_Limit`) | **0 / 90** | **90 / 90** | All 90 rows state: *"No validated universal numerical household-water threshold established in the cited references for bathing, laundry or cleaning; do not substitute drinking-water or organised outdoor-bathing criteria."* Application must display **`Criteria not configured`**. |
| **Agricultural Irrigation** (`Irrigation_Limit_or_Guidance`) | **27 / 90** | **63 / 90** | Based on FAO / CPCB Class E guidance. Many values are multi-tier suitability categories (`no restriction`, `slight–moderate`, `severe`) or crop/irrigation-method dependent (e.g., surface vs. sprinkler). |
| **Aquatic Life** (`Aquatic_Life_Limit_or_Guidance`) | **6 / 90** | **84 / 90** | Based on CPCB Class D (propagation of wildlife & fisheries). E.g., `Dissolved Oxygen ≥ 4.0 mg/L`, `pH 6.5–8.5`, `Free ammonia ≤ 1.2 mg/L` (requires pH & temperature speciation; never compare total ammonia-N directly). |

---

## 3. Purification Knowledge Coverage
- **Treatment Substances & Media** (`Purification_Substances`, 60 unique): Covers activated carbon (GAC/PAC), lime-soda softening, ion-exchange resins (nitrate-selective, boron-selective), RO/NF/electrodialysis membranes, coagulants/flocculants, activated alumina, chlorine/UV/ozone disinfectants, biological nitrification/denitrification, and specialist radionuclide media.
- **Purification Methods** (`Purification_Methods`, 65 unique): Lists multi-stage treatment trains (e.g., coagulation → flocculation → sedimentation → filtration → disinfection; RO/NF/ED; aeration/stripping).
- **Operating Conditions, Dosage & Contact Time** (`Treatment_Conditions`, 16 unique): Explicitly states that **no universal dose or contact time is specified** without laboratory speciation and bench/pilot/jar testing.
- **Safety & Limitations** (`Treatment_Notes_and_Limitations`): Documents hazardous residual/brine/spent-carbon disposal, disinfection by-product trade-offs, and post-treatment remineralization needs.
- **Sampling Point & Validation** (`Applicable_Sampling_Point`, `Validation_Status`): Distinguishes raw-source criteria from treated/distribution-system criteria (e.g., residual chlorine, Total Coliform).

---

## 4. Key Limitations for Automated Systems
1. **Unstructured Text Thresholds**: Limits are stored as rich descriptive strings (e.g., `"Acceptable: ≤1; Permissible: ≤5"`, `"CPCB Class D (wildlife/fisheries): ≥4.0 mg/L."`) rather than machine-parsed min/max numeric columns. Phase 2 must build a **verified structured rule parser/mapping table** without altering or inventing unverified thresholds.
2. **Parameter Name & Unit Mismatches with Dataset A**: Some CSV parameters (e.g., 18 individual pesticides, radionuclides, THMs, `Fluoride`, `Potassium`, `COD`) are absent from `CLE_combined_water_quality_by_d` (though `Fluoride`, `Potassium`, `COD` appear in `Backup_261113_163642`), while unit conversions (e.g., `µg/L` vs `mg/L`, `µS/cm` vs `mS/cm`, `Nitrate` vs `Nitrate-N`) require explicit normalization.
3. **No Quantitative Dose/Cost Curves**: Because `Treatment_Conditions` intentionally omits universal dosages and contact times, the future Genetic Algorithm and Constraint Satisfaction modules must treat optimization variables (e.g., stage selection, compatibility, constraint satisfaction) carefully and clearly label any simulated parameters.
