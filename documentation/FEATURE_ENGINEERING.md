# Feature Engineering — AquaSense AI (Phase 4)

**Module**: `app/services/analytics/correlation_pca_service.py` (`get_feature_engineering_summary`)  
**Endpoint**: `GET /api/analytics/feature-engineering`

## Feature Dictionary

| Feature Name | Source Columns | Units | Transformation & Missing Handling | Validation Rule |
|---|---|---|---|---|
| `valid_parameter_count` | 41 parameter columns | count | Count of non-null numeric measurements | `int` in `[0, 41]` |
| `missingness_ratio` | 41 parameter columns | ratio `[0, 1]` | `1 - (valid_parameter_count / 41)` | `float` in `[0.0, 1.0]` |
| `ca_mg_ratio` | `Calcium (mg/L)`, `Magnesium (mg/L)` | dimensionless | `Ca / Mg` (`null` if missing or `Mg == 0`) | `>= 0` |
| `hardness_alkalinity_ratio` | `Total Hardness`, `Total Alkalinity` | dimensionless | `Hardness / Alkalinity` (`null` if missing or `Alk == 0`) | `>= 0` |
| `computed_sar` | `Sodium`, `Calcium`, `Magnesium` | `(meq/L)^0.5` | `(Na/22.99) / sqrt(((Ca/20.04)+(Mg/12.15))/2)` | `>= 0` |

No future-leakage features are created.
