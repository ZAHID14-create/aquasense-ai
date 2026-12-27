# Chatbot Synchronization & Versioning — AquaSense AI (Phase 7)

## 1. Tracked Versions
- `index_version` (RAG vector index version)
- `purification_dataset_version` (from `CentralDataManager`)
- `water_quality_dataset_version` (from `CentralDataManager`)
- `embedding_model_version` (`tfidf-dense-v1.0.0`)
- `training_dataset_version` (`qa-v1.0`)
- `fine_tuned_model_version` (`none` — `training_blocked`)

## 2. Synchronization & Failure Recovery
- `RAGKnowledgeService.ensure_indexed()` compares `purification_dataset_version` and per-record SHA-256 `content_hash` values to detect added, edited, and deleted records.
- Re-indexing removes deleted records from retrieval and publishes a new `index_version`.
- If indexing fails, the previous last-known-good `_records`, `_record_hashes`, and `_embeddings` are retained intact.
- Updating the RAG index **never** automatically retrains the fine-tuned model.
