# Water Quality Dataset Audit — Karnataka

**Audited File**: `datasets/water_quality/CLEANED_combined_water_quality_by_district.xlsx`  
**Audit Policy**: Read-only inspection. No records were modified, imputed, or deleted.

---

## 1. Workbook & Sheet Structure
The workbook contains **2 sheets**:

| Sheet Name | Data Rows | Columns | Exact Duplicate Extra Rows | Role |
|---|---:|---:|---:|---|
| `CLE_combined_water_quality_by_d` | 2,342 | 60 | 0 | Primary cleaned station-level dataset |
| `Backup_261113_163642` | 212,018 | 92 | 151,338 | Historical/raw pre-cleaning backup sheet |

- `CLE_combined_water_quality_by_d` is the active dataset for analysis.
- `Backup_261113_163642` contains 212,018 rows (including 151,338 exact duplicate extra rows) and 92 columns (including `LocationName`, `Subtributary`, `Chemical Oxygen Demand (mg/L)`, `Colour`, `Fluoride (mg/L)`, `Potassium (mg/L)`, and duplicate/unmerged agency columns). It is preserved untouched for provenance.

---

## 2. Categorical & Agency Breakdown (`CLE_combined_water_quality_by_d`)

### 2.1 Water Types & Source Agencies
All 2,342 rows have non-missing `Water_Type`, `Source_Agency`, and `Agency`:

| `Water_Type` | `Source_Agency` | Row Count | Share |
|---|---|---:|---:|
| `Groundwater` | `CGWB` | 2,029 | 86.64% |
| `Surface water` | `CPCB` | 270 | 11.53% |
| `Surface water` | `CWC` | 39 | 1.67% |
| `Suspended sediments` | `CWC` | 4 | 0.17% |

- **Unspecified water types**: 0.
- **Suspended sediments**: Kept strictly distinguishable (4 rows) from ordinary groundwater and surface-water sources.
- **Redundant columns**: `Agency` and `Source_Agency` are identical across all rows.

### 2.2 District Coverage (29 Districts)
All 2,342 rows have `State = "Karnataka"` (`State LGD Code = 29`) and a populated `District` and `District LGD Code` (29 unique districts).  
**Missing Karnataka districts**: **Chikkaballapura** and **Vijayanagara** are not present (only 29 of Karnataka's 31 districts are represented). Several districts use older/alternate spellings (`Bangalore Rural`, `Bangalore Urban`, `Belgaum`, `Bellary`, `Bijapur`, `Dakshin Kannada`, `Mysore`, `Ramanagar`, `Tumkur`).

Row counts per district show severe class imbalance:
- Highest: `Bangalore Urban` (142), `Kalaburagi` (141), `Hassan` (126), `Belgaum` (115), `Kolar` (110), `Mysore` (109), `Dakshin Kannada` (106), `Tumkur` (104), `Shivamogga` (101), `Uttara Kannada` (99), `Bijapur` (92), `Mandya` (92), `Bangalore Rural` (90), `Chikkamagaluru` (90), `Raichur` (88).
- Middle: `Davanagere` (80), `Kodagu` (80), `Udupi` (79), `Chitradurga` (71), `Bidar` (68), `Bellary` (63), `Haveri` (60), `Koppal` (52), `Dharwad` (51), `Bagalkote` (48), `Chamarajanagara` (44), `Gadag` (38).
- Severely underrepresented: `Ramanagar` (2), `Yadgir` (1).

---

## 3. Sampling Dates & Temporal Information
- **Critical Finding**: Neither `CLE_combined_water_quality_by_d` nor `Backup_261113_163642` contains a **Sampling Date** column.
- Inspection of fractional values in `CLE_combined_water_quality_by_d` (e.g., `3.2818181818181817`, `6.916666666666667`) indicates the 2,342 rows represent **station-level aggregated/averaged summaries** rather than individual dated observations.
- **Impact**: Sampling-date recency cannot be computed on the current 2,342 rows. Future observation-level additions (Phase 2+) must include an explicit `Sampling_Date` field.

---

## 4. Duplicate & Source Identification Analysis
- **Exact duplicate rows**: 0 in `CLE_combined_water_quality_by_d`.
- **Station names**: 2,311 unique `Station` values across 2,342 rows.
- **Repeated `Station` names**: 29 station names appear across 60 rows, **but they represent distinct physical locations** in different districts, water types, or coordinates (e.g., `Begur` appears in Bangalore Urban, Chamarajanagara, and Kodagu; `GOTTIGERE LAKE` appears in Bangalore Urban and Tumkur; `Haralahalli` appears as CWC Surface water in Haveri and CGWB Groundwater in Mandya).
- **Proposed Composite Source Identifier**: `(District LGD Code, Water_Type, Source_Agency, Station, round(Latitude, 5), round(Longitude, 5))` — or an explicit generated `Source_ID` hash/UUID mapped to those attributes. `Station` alone is **not** unique.

---

## 5. Geographic Coverage Audit
- **Availability**: `Latitude` and `Longitude` are **100% populated** (0 missing out of 2,342 rows; all valid `float`/`int`).
- **Range**:
  - `Latitude`: `11.633333°N` to `18.386944°N` (median `13.783333°N`)
  - `Longitude`: `74.129722°E` to `78.529167°E` (median `76.1875°E`)
- **Karnataka Bounding Box Check** (`11.5–18.6°N`, `74.0–78.6°E`): **2,342 / 2,342 (100%)** fall within Karnataka's geographic extent.
- **Limitation**: There are 1,776 unique latitudes and 1,633 unique longitudes across 2,342 rows, indicating some stations share coordinates (e.g., rounded DMS-to-decimal conversions or co-located monitoring points).

---

## 6. Missing Values, Data Types, Units & Suspicious Values
- **100% Empty Columns**: `DistrictName` (2,342 missing, 100%) and `UNNAMED_COL_59` (2,342 missing, 100%).
- **Metadata Columns with Missingness**: `River` (98.16% missing — CWC only), `Local River` (98.16% missing), `Basin` (98.16% missing), `Tributary` (98.68% missing), `Block` (14.05% missing), `Village` (14.05% missing), `Tehsil` (0.47% missing).
- **Parameter Completeness per Row (out of 41 parameter columns)**:
  - `Groundwater` (n=2,029): min=1, median=14, max=39; **161 rows** have ≤3 parameters.
  - `Surface water` (n=309): min=0, median=6, max=38; **18 rows** have ≤3 parameters.
  - `Suspended sediments` (n=4): min=1, median=1, max=3; **4 rows** have ≤3 parameters.
- **Extreme Missingness (>90% missing)**: 19 of 41 parameter columns have >90% missingness (including `Total Phosphorus` 99.79%, `Sodium Adsorption Ratio (%)` 99.19%, `Nitrate (mg/L)` 98.93%, `Hardness_Magnesium` 98.85%, `Hardness Calcium` 98.76%, `Manual Daily Suspended Sediments` 98.63%, and heavy metals `Cd`, `Cr`, `Hg`, `Ni`, `Pb`, `Zn`, `Cu` at 98.29%).
- **Unit & Encoding Anomalies (Preserved, Flagged for Review)**:
  1. `Electric Conductivity (mS/cm)` (n=205, min=35.39, med=688.33, max=580,461.14): Values are numerically consistent with **µS/cm**, not `mS/cm`.
  2. `Electric Conductivity (I 1/4 S/cm)` (n=2,031, min=40.0, med=983.0, max=10,950.0): Header contains mojibake `I 1/4` for `µ` (`µS/cm`).
  3. `Silica(mg/L)`: **40 negative values** (min = `-0.004345361`).
  4. `Arsenic (mg/L)` (max=`30.845`), `Uranium(mg/L)` (max=`1215.715`), `Iron(mg/L)` (max=`55.965`): Extreme maxima suggest possible **µg/L** values mixed into `mg/L` columns, and high zero counts (`Arsenic`: 1,045/1,073 zeros; `Uranium`: 399/707 zeros; `TDS`: 555/1,310 zeros; `Turbidity`: 91/134 zeros) suggest below-detection-limit (BDL) values encoded as `0.0`.
  5. `Sodium Adsorption Ratio (%)`: Labeled `(%)` instead of dimensionless ratio.
  6. `Amonia N (mgN/L)`: Typo in column name (`Amonia`).
- **Handling Policy**: Missing values are **never** replaced with `0`, mean, or median in the stored dataset. Suspicious values are flagged for domain review rather than silently altered.
