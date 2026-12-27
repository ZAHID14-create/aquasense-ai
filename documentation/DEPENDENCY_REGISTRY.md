# Dependency Registry — AquaSense AI (Phase 9)

**Module**: `backend/app/services/sync/dependency_registry.py`

## 1. Water-Quality Dataset Dependencies
- **Immediate**: `assessments`, `map_markers`, `purification_recommendations`, `alternative_rankings`, `analytics_eda`, `ai_forward_chaining`, `ai_bayesian_network`, `ai_case_based_reasoning`, `ai_constraint_satisfaction`, `ai_genetic_algorithm`, `chatbot_source_context`.
- **Background**: `analytics_pca_correlation`, `ai_kmeans`.
- **Controlled**: `ai_random_forest`, `ai_xgboost` (marked `requires_retraining` on measurement/feature changes; **skipped** on metadata-only edits or non-analytics dynamic columns).

## 2. Purification Knowledge Dataset Dependencies
- **Immediate**: `purification_catalog`, `assessments`, `purification_recommendations`, `ai_forward_chaining`, `ai_constraint_satisfaction`, `ai_genetic_algorithm`, `rag_knowledge_index`, `chatbot_retrieval`.

## 3. Selective Invalidation
`resolve_affected_components()` inspects `operation`, `affected_fields`, and `dynamic_column_meta` so metadata-only edits (`Sampling_Date`, `Station`, etc.) or non-assessment/non-analytics dynamic columns do not trigger unnecessary PCA, K-Means, or ML model retraining flags.
