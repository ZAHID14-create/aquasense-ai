# RAG Automatic Synchronization — AquaSense AI (Phase 9)

## 1. Incremental Knowledge-Base Sync
When `purification_knowledge` changes (record add, edit, delete, or backup restore):
1. `SynchronizationCoordinator` schedules `rag_knowledge_index` and `chatbot_retrieval`.
2. `RAGKnowledgeService.ensure_indexed(force=True)` computes SHA-256 `content_hash` per record, detects added/updated/deleted records, re-embeds, removes deleted records, and atomically publishes a new `index_version`.
3. On indexing failure, the previous last-known-good `_records`, `_record_hashes`, and `_embeddings` remain intact, and `knowledge_index_failed` is emitted via SSE.

## 2. Strict Separation from Fine-Tuning
- RAG index updates **never** trigger automatic language-model fine-tuning.
- `fine_tuned_model_version` remains `none` (`training_blocked` without external base weights) while the RAG assistant continues operating seamlessly.
