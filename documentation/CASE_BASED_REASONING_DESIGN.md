# Case-Based Reasoning Design — Algorithm 3

**Module**: `app/services/ai/case_based_reasoning.py` (`CaseBasedReasoningService`, `cbr-v1.0.0`)  
**Endpoint**: `POST /api/ai/case-based-reasoning`

## 1. Similarity & Exclusion Strategy
- **Core Comparable Features (10)**: `pH`, `EC (µS/cm)`, `Chloride`, `Total Hardness`, `Total Alkalinity`, `Calcium`, `Magnesium`, `Sodium`, `Sulphate`, `TDS`.
- **Incomparable Case Exclusion**: Cases with `< 3` overlapping measured parameters with the query source (and `Suspended sediments` rows unless queried directly) are excluded.
- **Similarity Metric**: Weighted Gower similarity normalized by robust `p95 - p05` ranges across overlapping features, returning `top_k` ranked cases with per-parameter similarity explanations.

## 2. Limitations
- **No Sampling Dates**: Because `CLE_combined_water_quality_by_d` lacks sampling dates, retrieved cases represent **spatial/station-level hydrochemical analogies**, not temporal time-series history.
