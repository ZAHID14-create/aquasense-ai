"""Stable composite source identity generation without inventing missing fields."""

import hashlib
from typing import Optional


def _norm_text(value: Optional[object]) -> str:
    if value is None:
        return ""
    s = str(value).strip()
    if s.lower() in {"", "nan", "none", "null", "na", "n/a"}:
        return ""
    return " ".join(s.upper().split())


def _norm_coord(value: Optional[object]) -> str:
    if value is None:
        return ""
    try:
        f = float(value)
        if f != f:  # NaN check
            return ""
        return f"{f:.5f}"
    except (TypeError, ValueError):
        return ""


def build_composite_source_id(
    district_lgd_code: Optional[object],
    district: Optional[object],
    water_type: Optional[object],
    source_agency: Optional[object],
    station: Optional[object],
    latitude: Optional[object],
    longitude: Optional[object],
) -> str:
    """Build a deterministic composite source ID from available physical attributes.

    Station name alone is never used because repeated station names (e.g., Begur,
    Gopalapura, GOTTIGERE LAKE) exist across different districts and coordinates.
    Missing fields remain empty rather than being fabricated.
    """
    lgd = _norm_text(district_lgd_code)
    dist = _norm_text(district)
    wt = _norm_text(water_type)
    agency = _norm_text(source_agency)
    st = _norm_text(station)
    lat = _norm_coord(latitude)
    lon = _norm_coord(longitude)

    canonical = "|".join([lgd, dist, wt, agency, st, lat, lon])
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12].upper()

    wt_prefix = {
        "GROUNDWATER": "GW",
        "SURFACE WATER": "SW",
        "SUSPENDED SEDIMENTS": "SS",
    }.get(wt, "UNK")

    return f"KA-{wt_prefix}-{digest}"
