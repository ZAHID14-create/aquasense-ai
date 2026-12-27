# Chatbot Citation, Grounding & Security — AquaSense AI (Phase 7)

## 1. Evidence Separation & Citations
Every response separates:
- **Dataset Facts** (`dataset_facts`): Retrieved directly from the 90-row CSV.
- **Assessment Facts** (`assessment_facts`): Computed by `WaterQualityAssessmentEngine` and `PurificationRecommendationService` in Selected Source mode.
- **Unavailable Information** (`unavailable_information`): Missing parameters, unconfigured domestic criteria, and omitted dosages/contact times.
- **Citations** (`citations`): `record_id`, `source_dataset`, `parameter`, `treatment_method`, `reference_field`, `excerpt`, and `similarity_score`.

## 2. Security & Prompt-Injection Resistance
- `sanitize_user_query()` strips non-printable characters, enforces a 2,000-character limit, and neutralizes instruction-override patterns (`ignore previous instructions`, `system prompt`, `override safety`).
- Retrieved CSV text is treated strictly as data, never as executable instructions.
- Privileged endpoints (`/knowledge/reindex`, `/training/prepare-dataset`, `/training/start`) require `X-User-Role: administrator | authorized_editor` (`403` otherwise).
