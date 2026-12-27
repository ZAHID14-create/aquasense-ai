# AI Purification Assistant Architecture — AquaSense AI (Phase 7)

## 1. Separation of Concerns
The **AquaSense AI Purification Assistant** cleanly separates:
1. **Production RAG Pipeline** (`backend/app/services/chatbot/`):
   - `embeddings.py`: Abstract `EmbeddingProvider` interface + `TfidfDenseEmbedder` (`tfidf-dense-v1.0.0`).
   - `rag_service.py`: Versioned vector index, incremental sync, metadata-boosted retrieval, prompt-injection sanitization, and grounded response synthesis.
   - `conversation_service.py`: Isolated conversation history management.
2. **Separate Supervised Fine-Tuning Experiment** (`backend/app/services/training/`):
   - `dataset_builder.py`: Curated, verified Q&A dataset with parameter-grouped Train/Validation/Test splits.
   - `fine_tuning_service.py`: Hardware/dependency pre-flight (`11.23 GB RAM`, `no GPU`, `torch/transformers/peft` absent → returns `training_blocked` honestly) + held-out RAG evaluation.
3. **Frontend Interface** (`frontend/src/components/AssistantPage.tsx`):
   - Supports **General Mode** and **Selected Source Mode**, four independent water-use categories, expandable citations, and conversation history.
