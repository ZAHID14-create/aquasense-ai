# Phase 7 API Documentation — AquaSense AI (V2)

Base URL: `http://127.0.0.1:8000/api/chat`

## Chat & Conversations
- `POST /message` — Send a question (General or Selected Source mode), returns grounded answer, `dataset_facts`, `assessment_facts`, `unavailable_information`, `citations`, and versions.
- `POST /conversations` — Create an isolated conversation.
- `GET /conversations` — List conversations.
- `GET /conversations/{conversation_id}` — Retrieve conversation history (`404` if missing).
- `DELETE /conversations/{conversation_id}` — Delete conversation (`404` if missing).

## Knowledge Base (RAG)
- `GET /knowledge/status` — Index version, purification version, embedder version, record count (`90`).
- `POST /knowledge/reindex` — Protected (`X-User-Role: administrator | authorized_editor`, `403` otherwise); rebuilds/syncs index.
- `GET /knowledge/records` — Lists indexed records (`PUR-001`..`PUR-090`) and content hashes.
- `GET /knowledge/versions` — Lists index version history.

## Training & Models
- `GET /training/status` — Hardware/dependency inspection, last training attempt, and RAG index version.
- `POST /training/prepare-dataset` — Protected (`403` without privileged role); builds & validates Train/Val/Test Q&A splits.
- `POST /training/start` — Protected (`403` without privileged role); returns `training_blocked` honestly on CPU-only host without fake checkpoints.
- `GET /training/metrics` — Evaluates RAG on held-out Test split and reports fine-tuned model status.
- `GET /models` & `GET /models/{model_version}` — Lists approved models (`rag-tfidf-v1.0.0`).
