# Fine-Tuning Dataset Design — AquaSense AI (Phase 7)

**Module**: `backend/app/services/training/dataset_builder.py` (`QADatasetBuilder`)

## 1. Curated Verified Q&A Generation
- Generates Q&A pairs strictly from the 90 verified CSV records (methods/substances, drinking-water criteria/limitations, and domestic-use policy).
- Never invents dosages, contact times, or efficiencies.
- Deduplicates by normalized question (`_norm_q`) and validates traceability to `PUR-001`..`PUR-090`.

## 2. Leakage-Free Splits
- Uses **parameter-grouped splitting** (`grouped_by_source_parameter_no_leakage`, 70% Train / 15% Validation / 15% Test) so no parameter's questions appear in multiple splits.
- Manifest saved to `backend/app/data/training_datasets/qa-v1.0/manifest.json` with `zero_overlap_parameters_across_splits: true` and `zero_duplicate_questions: true`.
- **Limitation**: 90 CSV records yield a small Q&A dataset (~198 examples), which is documented honestly.
