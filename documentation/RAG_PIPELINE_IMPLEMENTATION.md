# RAG Pipeline Implementation — AquaSense AI (Phase 7)

**Modules**: `embeddings.py`, `rag_service.py`

## 1. Pipeline Steps
1. Loads the 90 validated records from `Karnataka_Water_Purification_Reference_Standards_Audited.csv` via `CentralDataManager`.
2. Converts each row into a structured document (`PUR-001`..`PUR-090`) preserving parameter, role, unit, all 4 category limits, substances, methods, conditions, limitations, and reference standard.
3. Generates L2-normalized dense embeddings via `TfidfDenseEmbedder` (excluding common English stopwords).
4. Retrieves `top_k` records using cosine similarity + parameter-name metadata boosting.
5. If no relevant records meet the similarity threshold in General mode, returns:
   `The available purification knowledge does not contain sufficient verified information to answer this question.`
