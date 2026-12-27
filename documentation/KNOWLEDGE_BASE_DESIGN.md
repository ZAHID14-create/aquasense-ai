# Knowledge Base Design — AquaSense AI (Phase 7)

**Primary Source**: `datasets/purification_knowledge/Karnataka_Water_Purification_Reference_Standards_Audited.csv` (90 rows × 14 columns)

## Record Schema & Preservation
- Each record receives a deterministic identifier (`PUR-001`..`PUR-090`) and a SHA-256 `content_hash` for change detection.
- All original field values (limits, methods, substances, conditions, limitations, sampling point, validation status) are preserved verbatim.
- Domestic non-drinking limits remain explicitly unconfigured (`Criteria not configured`).
- Universal dosages, contact times, and removal percentages are never invented.
