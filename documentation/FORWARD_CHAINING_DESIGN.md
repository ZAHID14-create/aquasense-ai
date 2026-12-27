# Forward Chaining Design — Algorithm 1

**Module**: `app/services/ai/forward_chaining.py` (`ForwardChainingService`, `fc-v1.0.0`)  
**Endpoint**: `POST /api/ai/forward-chaining`

## 1. Inference Flow
1. Retrieves the target source/observation via `CentralDataManager`.
2. Evaluates all **four water-use categories independently** through `WaterQualityAssessmentEngine`.
3. Records every fired compliance rule (`FC-DW-*`, `FC-DOM-UNCONFIGURED`, `FC-IRR-*`, `FC-AQ-*`), preserving the distinction between `Missing measurement`, `Criteria not configured`, `within_permissible_only`, and `Exceeds configured criteria`.
4. Chains exceeded parameters into `Karnataka_Water_Purification_Reference_Standards_Audited.csv` to attach verified `Purification_Methods`, `Purification_Substances`, `Treatment_Conditions`, and `Treatment_Notes_and_Limitations` (`FC-TREAT-*` rules).

## 2. Limitations
- Does not invent dosages, contact times, or unconfigured domestic limits.
- Only evaluates parameters with verified numerical criteria in the supplied CSV.
