# Phase 3 Test Report — AquaSense AI (V2)

**Date**: 2026-11-27  
**Python Environment**: Python 3.11.9 (`backend/.venv`)  
**Command**: `.\.venv\Scripts\python.exe -m pytest -v`  
**Result**: **15 passed, 0 failed** in `72.85s` (`0:01:12`)

---

## Executed Test Cases

| Suite | Test Name | Status | Scope |
|---|---|---|---|
| `test_ai_algorithms.py` | `test_algorithms_list_has_exact_eight` | PASSED | Verifies exact 8 selected algorithms; SHAP noted as explainability only |
| `test_ai_algorithms.py` | `test_reasoning_probabilistic_cbr_csp_and_ga` | PASSED | Tests Forward Chaining (4 categories), Bayesian Network (`>100` complete cases), CBR, CSP (`household` scale), and GA (`unavailable` without cost/efficiency tables + `completed`/`unavailable` with isolated test tables) |
| `test_ai_algorithms.py` | `test_ml_pipelines_rf_kmeans_xgboost_and_model_status` | PASSED | Tests RF (`water_type`), K-Means (`Groundwater`, 1,580 rows), XGBoost (`chloride_high`), and `/api/ai/model-status` metadata persistence |
| `test_assessment_engine.py` | `test_assessment_categories_and_standards_endpoints` | PASSED | Verifies 4 water-use categories and structured standards catalog |
| `test_assessment_engine.py` | `test_four_independent_assessments_on_real_source_and_observation` | PASSED | Verifies independent assessments, `Criteria not configured` for domestic use, `Insufficient data` for Suspended sediments, and `404` on unknown ID |
| `test_assessment_engine.py` | `test_free_ammonia_speciation_unit` | PASSED | Verifies Emerson et al. (1975) free-ammonia speciation unit calculation |
| `test_api_endpoints.py` | 4 Phase 2 endpoint & security tests | PASSED | System, water quality, purification, data management, and security checks |
| `test_datasets_and_validation.py` | 5 Phase 2 dataset & validation tests | PASSED | Sheet selection, missingness preservation, duplicate detection, coordinates, versioning |
