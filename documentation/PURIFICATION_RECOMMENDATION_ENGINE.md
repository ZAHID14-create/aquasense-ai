# Intelligent Purification Recommendation Engine — AquaSense AI (Phase 6)

**Module**: `backend/app/services/purification/recommendation_service.py` (`PurificationRecommendationService`)

## 1. Workflow
1. Accepts a `source_id` or `observation_id`, `water_use_category`, and `scale` (`community` or `household`).
2. Retrieves actual measurements from `CentralDataManager` and evaluates the selected category via `WaterQualityAssessmentEngine`.
3. Identifies parameters exceeding configured criteria and lists parameters with missing measurements or unconfigured criteria (`insufficient_evidence_parameters`).
4. Matches each verified exceedance against `Karnataka_Water_Purification_Reference_Standards_Audited.csv` (90 records × 14 columns).
5. Integrates `ForwardChainingService` and `ConstraintSatisfactionService` for rule traceability and scale/sequencing checks.
6. Explicitly outputs **`Not specified in supplied reference — Requires engineering design and laboratory validation`** for `dosage`, `contact_time`, and `expected_removal_efficiency` rather than fabricating engineering parameters.

## 2. Four-Category Independence
- `domestic_non_drinking` always returns `Criteria not configured` and an empty recommendation list.
- Recommendations for one water-use category are never presented as sufficient for another.
