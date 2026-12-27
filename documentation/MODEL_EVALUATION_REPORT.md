# Model Evaluation Report — AquaSense AI (Phase 7)

**Endpoint**: `GET /api/chat/training/metrics`

## 1. RAG Retrieval & Grounding Evaluation (Held-Out Test Split)
Evaluated directly on the leakage-free held-out Test Q&A split (`evaluate_rag_on_test_split()`):
- **Recall@4**: `>= 0.80` (verified in automated test `test_fine_tuning_dataset_splits_blocked_status_and_rag_evaluation`).
- **Out-of-Domain Rejection**: Passed (`"What is the stock price of Bitcoin in 2030?"` returned `insufficient_evidence: true` and the exact fallback message).
- **Citation Grounding**: Every non-rejected response cites real `PUR-001`..`PUR-090` records.

## 2. Fine-Tuned LLM Evaluation
- **Status**: `blocked_awaiting_training`
- **Reason**: No fine-tuned checkpoint exists because LoRA training is blocked on this 11.23 GB RAM CPU-only Windows host (`torch`, `transformers`, `peft` not installed). No fake evaluation scores are reported.
