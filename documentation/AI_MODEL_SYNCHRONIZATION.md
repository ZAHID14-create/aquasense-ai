# AI Model Synchronization — AquaSense AI (Phase 9)

## 1. Eight Selected Algorithms
1. **Forward Chaining**: Re-evaluates rules and treatment mappings immediately on water-quality or purification updates.
2. **Bayesian Network**: Invalidates/refreshes evidence on measurement updates without fabricating probabilities.
3. **Case-Based Reasoning (CBR)**: Refreshes active case collection and removes deleted/superseded records.
4. **Constraint Satisfaction (CSP)**: Refreshes source inputs and purification treatment constraints.
5. **Genetic Algorithm (GA)**: Refreshes inputs while preserving the explicit unavailable status when cost/efficiency tables are absent.
6. **K-Means**: Recomputes exploratory clustering when numerical measurements/features change and updates `model_registry`.
7. **Random Forest**: Marked `requires_retraining` ONLY when relevant measurement features/targets change (never on metadata-only edits).
8. **XGBoost**: Marked `requires_retraining` ONLY when relevant measurement features/targets change.

## 2. Controlled Model Promotion Gate
`SynchronizationCoordinator.run_controlled_model_retraining()` evaluates candidate models against the existing approved model in `model_registry`. If the candidate's test accuracy is lower than the approved model, promotion is rejected (`evaluation_status="rejected_worse"`) and the previous approved model remains active.
