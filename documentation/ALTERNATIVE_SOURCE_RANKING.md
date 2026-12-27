# Alternative Water-Source Ranking — AquaSense AI (Phase 6)

**Module**: `backend/app/services/alternatives/alternative_service.py` (`AlternativeSourceService`)

## 1. Absolute Same-District Restriction
- Only sources strictly matching `selected_source.district` are evaluated. Nearby districts are never substituted.
- If a source has no valid district, same-district discovery is refused with an explicit message.

## 2. Ranking Criteria & Guardrails
For the selected `water_use_category`:
1. **Category Status**: `Meets configured criteria` prioritized over `Exceeds configured criteria`.
2. **Exceedance Count & Severity**: Fewer verified exceedances and lower relative exceedance severity (`sum((val - limit) / limit)`).
3. **Comparability & Completeness**: Candidates with `Insufficient data`, `Criteria not configured`, or `< 2` shared measured parameters are **excluded** so missing data can never improve a purity ranking.
4. **Geographic Distance**: Shorter Haversine distance (`distance_km`) breaks ties.
5. **Sampling Dates**: `sampling_date` is `null` (`sampling_date_available: false`); dates are never invented.
6. **No-Better-Alternative Output**: When no qualifying better source exists in the district (e.g., `Yadgir` with `n=1` source), returns:
   `No sufficiently comparable and demonstrably better alternative source found in this district.`
