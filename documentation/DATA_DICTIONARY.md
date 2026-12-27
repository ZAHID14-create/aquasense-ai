# Data Dictionary — AquaSense AI (V2)

## 1. Water Quality Dataset (`CLE_combined_water_quality_by_d` — 60 Columns, 2,342 Rows)

### 1.1 Administrative, Agency & Location Metadata (Columns 0–17)

| # | Column Name | Observed Type(s) | Missing | Missing % | Unit / Domain | Proposed Validation Rule |
|---:|---|---|---:|---:|---|---|
| 0 | `State` | `str` | 0 | 0.0% | `"Karnataka"` | Non-empty string; enum/default `"Karnataka"` |
| 1 | `District` | `str` | 0 | 0.0% | 29 Karnataka districts | Non-empty; normalize against LGD district dictionary |
| 2 | `DistrictName` | empty | 2,342 | 100.0% | None | Mark deprecated/empty; do not drop silently from schema |
| 3 | `District LGD Code` | `int` | 0 | 0.0% | 524–635 | Positive integer; 1:1 mapping with canonical `District` |
| 4 | `State LGD Code` | `int` | 0 | 0.0% | `29` | Integer `29` for Karnataka |
| 5 | `Water_Type` | `str` | 0 | 0.0% | `Groundwater`, `Surface water`, `Suspended sediments` | Enum; never coerce `Unspecified` to GW/SW |
| 6 | `Source_Agency` | `str` | 0 | 0.0% | `CGWB`, `CPCB`, `CWC` | Enum; must match `Agency` if both retained |
| 7 | `Station` | `str` | 0 | 0.0% | 2,311 unique names | Non-empty; not globally unique (use composite key) |
| 8 | `River` | `str` | 2,299 | 98.16% | 10 river names | Optional; expected for CWC surface/sediment rows |
| 9 | `Local River` | `str` | 2,299 | 98.16% | 32 local river names | Optional |
| 10 | `Agency` | `str` | 0 | 0.0% | `CGWB`, `CPCB`, `CWC` | Redundant with `Source_Agency` |
| 11 | `Tehsil` | `str` | 11 | 0.47% | 184 unique values | Optional string |
| 12 | `Block` | `str` | 329 | 14.05% | 176 unique values | Optional string |
| 13 | `Village` | `str` | 329 | 14.05% | 1,868 unique values | Optional string |
| 14 | `Basin` | `str` | 2,299 | 98.16% | 5 basins | Optional string |
| 15 | `Tributary` | `str` | 2,311 | 98.68% | 14 tributaries | Optional string |
| 16 | `Latitude` | `float`/`int` | 0 | 0.0% | Decimal degrees (`11.63–18.39`) | Numeric in `[11.5, 18.6]` for Karnataka |
| 17 | `Longitude` | `float`/`int` | 0 | 0.0% | Decimal degrees (`74.13–78.53`) | Numeric in `[74.0, 78.6]` for Karnataka |

### 1.2 Water Quality Parameters (Columns 18–58) & Trailing Column (59)

| # | Column Name | Observed Type(s) | Missing | Missing % | Unit | Observed Min / Max | Proposed Validation Rule |
|---:|---|---|---:|---:|---|---|---|
| 18 | `Biochemical Oxygen Demand (mg/L)` | `float`/`int` | 2,032 | 86.76% | `mg/L` | 0.48 / 91.92 | `>= 0` |
| 19 | `Fecal Coliform (MPN/100mL)` | `float`/`int` | 2,208 | 94.28% | `MPN/100mL` | 6.92 / 71,802,481.8 | `>= 0` |
| 20 | `Total Coliform (MPN/100mL)` | `float`/`int` | 2,145 | 91.59% | `MPN/100mL` | 21.08 / 2,665,006,000 | `>= 0`; flag if `< Fecal Coliform` |
| 21 | `Electric Conductivity (mS/cm)` | `float`/`int` | 2,137 | 91.25% | `mS/cm` (suspect `µS/cm`) | 35.39 / 580,461.14 | `>= 0`; verify unit (`µS/cm` vs `mS/cm`) |
| 22 | `Turbidity (NTU)` | `int`/`float` | 2,208 | 94.28% | `NTU` | 0.0 / 146.81 | `>= 0` |
| 23 | `Temperature (oC)` | `float`/`int` | 2,300 | 98.21% | `°C` | 20.97 / 27.37 | `[0, 60]` °C |
| 24 | `Total Solids (mg/L)` | `float`/`int` | 2,335 | 99.70% | `mg/L` | 0.8 / 852.0 | `>= 0` |
| 25 | `Amonia N (mgN/L)` | `float` | 2,146 | 91.63% | `mg N/L` | 0.012 / 31.3 | `>= 0` |
| 26 | `Carbonate (mg/L)` | `int`/`float` | 456 | 19.47% | `mg/L` | 0.0 / 222.0 | `>= 0` |
| 27 | `Calcium (mg/L)` | `int`/`float` | 462 | 19.73% | `mg/L` | 0.0 / 576.0 | `>= 0` |
| 28 | `Chloride (mg/L)` | `float`/`int` | 291 | 12.43% | `mg/L` | 4.0 / 5,400.0 | `>= 0` |
| 29 | `Dissolved oxygen (mg/L)` | `float`/`int` | 2,033 | 86.81% | `mg/L` | 2.28 / 28.33 | `[0, 25]` typical; flag `> 15` |
| 30 | `Total Dissolved Solids (mg/L)` | `int`/`float` | 1,032 | 44.06% | `mg/L` | 0.0 / 6,136.0 | `>= 0`; flag `0.0` as possible BDL/missing |
| 31 | `Bicarbonate (mg/L)` | `float`/`int` | 433 | 18.49% | `mg/L` | 0.0 / 1,443.0 | `>= 0` |
| 32 | `Magnesium (mg/L)` | `float`/`int` | 461 | 19.68% | `mg/L` | 0.0 / 554.73 | `>= 0` |
| 33 | `Sodium (mg/L)` | `float`/`int` | 463 | 19.77% | `mg/L` | 0.0 / 2,139.0 | `>= 0` |
| 34 | `Nitrite N+Nitrate N (mgN/L)` | `float` | 2,300 | 98.21% | `mg N/L` | 0.023 / 12.51 | `>= 0` |
| 35 | `Potential of Hydrogen (pH)` | `float`/`int` | 92 | 3.93% | `pH units` | 3.93 / 10.48 | `[0, 14]` |
| 36 | `Sulphate (mg/L)` | `float`/`int` | 512 | 21.86% | `mg/L` | 0.0 / 8,598.0 | `>= 0` |
| 37 | `Total Phosphorus (mgP/L)` | `float`/`int` | 2,337 | 99.79% | `mg P/L` | 0.0 / 0.521 | `>= 0` |
| 38 | `Arsenic (mg/L)` | `int`/`float` | 1,269 | 54.18% | `mg/L` (suspect `µg/L` outliers) | 0.0 / 30.845 | `>= 0`; flag `> 1.0 mg/L` for unit check |
| 39 | `Total Alkalinity (mg/L as CaCO3)` | `float`/`int` | 724 | 30.91% | `mg/L as CaCO3` | 0.0 / 1,353.0 | `>= 0` |
| 40 | `Cadmium (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 6.306 | `>= 0`; flag unit outliers |
| 41 | `Chromium (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 10.208 | `>= 0`; flag unit outliers |
| 42 | `Iron(mg/L)` | `int`/`float` | 1,539 | 65.71% | `mg/L` | 0.0 / 55.965 | `>= 0` |
| 43 | `Hardness Calcium (mgCaCO3/L)` | `float`/`int` | 2,313 | 98.76% | `mg CaCO3/L` | 0.0 / 200.0 | `>= 0` |
| 44 | `Mercury(mg/L)` | `int`/`float` | 2,302 | 98.29% | `mg/L` | 0.0 / 0.52 | `>= 0` |
| 45 | `Hardness_Magnesium (mg/L as CaCO3)` | `float`/`int` | 2,315 | 98.85% | `mg/L as CaCO3` | 16.95 / 171.05 | `>= 0` |
| 46 | `Total Hardness (mgCaCO3/L)` | `int`/`float` | 475 | 20.28% | `mg CaCO3/L` | 0.0 / 3,660.0 | `>= 0` |
| 47 | `Nitrate N (mgN/L)` | `float` | 2,300 | 98.21% | `mg N/L` | 0.24 / 24.96 | `>= 0` |
| 48 | `Nickel (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 28.64 | `>= 0`; flag unit outliers |
| 49 | `Lead (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 22.17 | `>= 0`; flag unit outliers |
| 50 | `Zinc (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 70.27 | `>= 0` |
| 51 | `Sodium Adsorption Ratio (%)` | `float` | 2,323 | 99.19% | dimensionless (labeled `%`) | 0.51 / 3.90 | `>= 0` |
| 52 | `Nitrate (mg/L)` | `float`/`int` | 2,317 | 98.93% | `mg/L` | 0.0 / 32.35 | `>= 0` |
| 53 | `Copper (mg/L)` | `float`/`int` | 2,302 | 98.29% | `mg/L` | 0.0 / 7.70 | `>= 0` |
| 54 | `Electric Conductivity (I 1/4 S/cm)` | `float`/`int` | 311 | 13.28% | `µS/cm` (mojibake) | 40.0 / 10,950.0 | `>= 0`; normalize header to `µS/cm` |
| 55 | `Phosphate(mg/L)` | `float`/`int` | 1,721 | 73.48% | `mg/L` | 0.0 / 31.0 | `>= 0` |
| 56 | `Silica(mg/L)` | `int`/`float` | 993 | 42.40% | `mg/L` | -0.0043 / 117.5 | `>= 0` (flag 40 negative values) |
| 57 | `Uranium(mg/L)` | `int`/`float` | 1,635 | 69.81% | `mg/L` (suspect `µg/L`) | 0.0 / 1,215.72 | `>= 0`; flag `> 1.0 mg/L` for unit check |
| 58 | `Manual Daily Suspended Sediments (g/L)` | `float`/`int` | 2,310 | 98.63% | `g/L` | 0.0 / 2.83 | `>= 0` |
| 59 | `UNNAMED_COL_59` | empty | 2,342 | 100.0% | None | — | Empty trailing column |

---

## 2. Purification Knowledge Dataset (`Karnataka_Water_Purification_Reference_Standards_Audited.csv` — 14 Columns, 90 Rows)

| # | Column Name | Type | Missing | Unique | Description & Validation Rule |
|---:|---|---|---:|---:|---|
| 0 | `Parameter` | `str` | 0 | 90 | Unique contaminant/parameter name; primary key |
| 1 | `Unit_or_Reporting_Basis` | `str` | 0 | 27 | Unit and reporting basis (e.g., `mg/L`, `mg N/L`, `µg/L`) |
| 2 | `Parameter_Role` | `str` | 0 | 51 | Functional classification (heavy metal, microbial, salinity, etc.) |
| 3 | `Drinking_Water_Limit` | `str` | 0 | 61 | BIS IS 10500:2012 Acceptable/Permissible or non-numeric note |
| 4 | `Domestic_Use_Limit` | `str` | 0 | 1 | Explicitly states no validated universal numerical threshold |
| 5 | `Irrigation_Limit_or_Guidance` | `str` | 0 | 29 | FAO / CPCB Class E guidance or explicit absence note |
| 6 | `Aquatic_Life_Limit_or_Guidance` | `str` | 0 | 14 | CPCB Class D criteria or explicit absence note |
| 7 | `Purification_Substances` | `str` | 0 | 60 | Treatment chemicals, adsorbents, resins, or membranes |
| 8 | `Purification_Methods` | `str` | 0 | 65 | Unit processes and treatment trains |
| 9 | `Treatment_Conditions` | `str` | 0 | 16 | Analytical/speciation prerequisites & pilot-test notes |
| 10 | `Treatment_Notes_and_Limitations` | `str` | 0 | — | Safety, residual disposal, and process trade-offs |
| 11 | `Reference_Standard` | `str` | 0 | — | Authoritative citation (BIS IS 10500:2012, CPCB, FAO) |
| 12 | `Validation_Status` | `str` | 0 | 17 | Audit verification status and caveats |
| 13 | `Applicable_Sampling_Point` | `str` | 0 | 7 | Raw source vs. treated/distribution sampling point |
