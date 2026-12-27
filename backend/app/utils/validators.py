"""Validation helpers for missingness, coordinates, dates, units, and anomalies."""

import math
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

KNOWN_DISTRICTS_COUNT_EXPECTED = 31
VALID_WATER_TYPES = {"Groundwater", "Surface water", "Suspended sediments"}
VALID_AGENCIES = {"CGWB", "CPCB", "CWC"}

# Metadata columns in CLE_combined_water_quality_by_d (columns 0-17)
METADATA_COLUMNS = {
    "State",
    "District",
    "DistrictName",
    "District LGD Code",
    "State LGD Code",
    "Water_Type",
    "Source_Agency",
    "Station",
    "River",
    "Local River",
    "Agency",
    "Tehsil",
    "Block",
    "Village",
    "Basin",
    "Tributary",
    "Latitude",
    "Longitude",
}

# Unit display normalization without altering raw column keys
UNIT_DISPLAY_OVERRIDES = {
    "Electric Conductivity (I 1/4 S/cm)": "µS/cm",
    "Electric Conductivity (mS/cm)": "mS/cm (flagged: values resemble µS/cm)",
    "Sodium Adsorption Ratio (%)": "dimensionless (raw header: %)",
    "Temperature (oC)": "°C",
}

PARAMETER_DISPLAY_NAME_OVERRIDES = {
    "Electric Conductivity (I 1/4 S/cm)": "Electric Conductivity (µS/cm)",
    "Temperature (oC)": "Temperature (°C)",
}


def format_parameter_display_name(col_name: str) -> str:
    """Return user-friendly parameter display name fixing encoding artifacts without modifying raw keys."""
    if col_name in PARAMETER_DISPLAY_NAME_OVERRIDES:
        return PARAMETER_DISPLAY_NAME_OVERRIDES[col_name]
    if "(I 1/4 S/cm)" in col_name:
        return col_name.replace("(I 1/4 S/cm)", "(µS/cm)")
    if "(oC)" in col_name:
        return col_name.replace("(oC)", "(°C)")
    return col_name


def is_missing_value(value: Any) -> bool:
    """Return True if value represents missing/null data; never treat 0 as missing."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"", "na", "n/a", "null", "none", "nan"}
    return False


def to_clean_float(value: Any) -> Optional[float]:
    """Convert value to finite float or None if missing/non-numeric."""
    if is_missing_value(value):
        return None
    if isinstance(value, bool):
        return None
    try:
        f = float(value)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except (TypeError, ValueError):
        return None


def validate_coordinates(
    latitude: Any,
    longitude: Any,
    lat_min: float = 11.5,
    lat_max: float = 18.6,
    lon_min: float = 74.0,
    lon_max: float = 78.6,
) -> Tuple[bool, Optional[str]]:
    """Validate coordinate presence, numeric type, and Karnataka bounding box."""
    lat = to_clean_float(latitude)
    lon = to_clean_float(longitude)
    if lat is None or lon is None:
        return False, "missing_or_non_numeric_coordinates"
    if not (lat_min <= lat <= lat_max and lon_min <= lon <= lon_max):
        return False, f"outside_karnataka_bounds ({lat}, {lon})"
    return True, None


def validate_date_value(value: Any, allow_future: bool = False) -> Tuple[bool, Optional[str], Optional[str]]:
    """Validate future dated observation records without fabricating dates."""
    if is_missing_value(value):
        return False, None, "missing_date"
    parsed: Optional[date] = None
    if isinstance(value, datetime):
        parsed = value.date()
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        s = value.strip()
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                parsed = datetime.strptime(s, fmt).date()
                break
            except ValueError:
                continue
    if parsed is None:
        return False, None, "invalid_date_format"
    if not allow_future and parsed > date.today():
        return False, parsed.isoformat(), "future_date_not_allowed"
    return True, parsed.isoformat(), None


def extract_unit_from_column(col_name: str) -> Optional[str]:
    """Extract measurement unit from parameter column name."""
    if col_name in UNIT_DISPLAY_OVERRIDES:
        return UNIT_DISPLAY_OVERRIDES[col_name]
    m = re.search(r"\(([^)]+)\)\s*$", col_name)
    return m.group(1).strip() if m else None


def detect_row_anomalies(row_dict: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Flag suspicious values and unit inconsistencies without modifying measurements."""
    flags: List[Dict[str, Any]] = []

    ec_ms = to_clean_float(row_dict.get("Electric Conductivity (mS/cm)"))
    if ec_ms is not None and ec_ms > 50.0:
        flags.append({
            "column": "Electric Conductivity (mS/cm)",
            "value": ec_ms,
            "flag": "possible_us_cm_unit_mismatch",
            "detail": "Value > 50 under mS/cm header; numerically resembles µS/cm.",
        })

    ph = to_clean_float(row_dict.get("Potential of Hydrogen (pH)"))
    if ph is not None and not (0.0 <= ph <= 14.0):
        flags.append({
            "column": "Potential of Hydrogen (pH)",
            "value": ph,
            "flag": "out_of_ph_range",
            "detail": "pH outside [0, 14].",
        })

    silica = to_clean_float(row_dict.get("Silica(mg/L)"))
    if silica is not None and silica < 0.0:
        flags.append({
            "column": "Silica(mg/L)",
            "value": silica,
            "flag": "negative_value",
            "detail": "Negative concentration reported.",
        })

    for col in ("Arsenic (mg/L)", "Uranium(mg/L)"):
        val = to_clean_float(row_dict.get(col))
        if val is not None and val > 1.0:
            flags.append({
                "column": col,
                "value": val,
                "flag": "possible_ug_l_unit_mismatch",
                "detail": "Value > 1.0 mg/L; verify whether reported in µg/L.",
            })

    fc = to_clean_float(row_dict.get("Fecal Coliform (MPN/100mL)"))
    tc = to_clean_float(row_dict.get("Total Coliform (MPN/100mL)"))
    if fc is not None and tc is not None and tc < fc:
        flags.append({
            "column": "Total Coliform (MPN/100mL)",
            "value": tc,
            "flag": "coliform_inversion",
            "detail": f"Total Coliform ({tc}) < Fecal Coliform ({fc}).",
        })

    return flags


REQUIRED_WQ_COLUMNS = {"District", "Water_Type", "Source_Agency", "Station", "Latitude", "Longitude"}
REQUIRED_PUR_COLUMNS = {
    "Parameter",
    "Unit_or_Reporting_Basis",
    "Parameter_Role",
    "Drinking_Water_Limit",
    "Purification_Substances",
    "Purification_Methods",
    "Treatment_Conditions",
    "Treatment_Notes_and_Limitations",
    "Reference_Standard",
}
NON_NEGATIVE_PARAM_HINTS = (
    "mg/L", "mgCaCO3/L", "NTU", "MPN", "S/cm", "µg/L", "ug/L", "Conductivity",
    "Hardness", "Alkalinity", "Oxygen", "Coliform", "Dissolved Solids",
)


def has_formula_injection(value: Any) -> bool:
    """Detect spreadsheet formula-injection prefixes on non-numeric strings."""
    if not isinstance(value, str):
        return False
    s = value.lstrip()
    if not s or s in {"-", "--"}:
        return False
    if s[0] in ("=", "@", "\t", "\r"):
        return True
    if s[0] in ("+", "-") and to_clean_float(s) is None and len(s) > 1:
        return True
    return False


def sanitize_spreadsheet_export_value(value: Any) -> Any:
    """Neutralize formula prefixes on exported string cells while keeping numbers raw."""
    if isinstance(value, str) and has_formula_injection(value):
        return f"'{value}"
    return value


def validate_wq_cell_value(
    col_name: str,
    raw_val: Any,
    param_columns: List[str],
    col_meta: Optional[Dict[str, Any]] = None,
    lat_min: float = 11.5,
    lat_max: float = 18.6,
    lon_min: float = 74.0,
    lon_max: float = 78.6,
) -> Tuple[bool, Any, Optional[str]]:
    """Validate and coerce an edited or imported water-quality spreadsheet cell."""
    if has_formula_injection(raw_val):
        return False, None, f"Formula-injection prefix rejected in column '{col_name}'."

    if is_missing_value(raw_val):
        if col_name in REQUIRED_WQ_COLUMNS:
            return False, None, f"Required column '{col_name}' cannot be empty."
        return True, None, None

    if col_name == "Latitude":
        f = to_clean_float(raw_val)
        if f is None or not (lat_min <= f <= lat_max):
            return False, None, f"Latitude {raw_val!r} must be within [{lat_min}, {lat_max}]."
        return True, f, None

    if col_name == "Longitude":
        f = to_clean_float(raw_val)
        if f is None or not (lon_min <= f <= lon_max):
            return False, None, f"Longitude {raw_val!r} must be within [{lon_min}, {lon_max}]."
        return True, f, None

    if col_name == "Water_Type":
        s = str(raw_val).strip()
        if s not in VALID_WATER_TYPES:
            return False, None, f"Invalid Water_Type '{s}'; expected one of {sorted(VALID_WATER_TYPES)}."
        return True, s, None

    if col_name in {"District LGD Code", "State LGD Code"}:
        f = to_clean_float(raw_val)
        if f is None or not float(f).is_integer() or int(f) < 0:
            return False, None, f"Invalid integer code '{raw_val}' for '{col_name}'."
        return True, int(f), None

    is_numeric_col = col_name in param_columns or (
        col_meta is not None and col_meta.get("data_type") in {"float", "int"}
    )
    if is_numeric_col:
        f = to_clean_float(raw_val)
        if f is None:
            return False, None, f"Column '{col_name}' requires a finite numeric measurement (received {raw_val!r})."
        if col_meta and col_meta.get("data_type") == "int" and not float(f).is_integer():
            return False, None, f"Column '{col_name}' requires an integer value."
        if col_name == "Potential of Hydrogen (pH)" and not (0.0 <= f <= 14.0):
            return False, None, f"pH value {f} is outside valid range [0, 14]."
        if any(h.lower() in col_name.lower() for h in NON_NEGATIVE_PARAM_HINTS) and f < 0.0:
            return False, None, f"Negative measurement {f} rejected for '{col_name}'."
        return True, (int(f) if (col_meta and col_meta.get("data_type") == "int") else f), None

    return True, str(raw_val).strip(), None


def validate_pur_cell_value(col_name: str, raw_val: Any) -> Tuple[bool, str, Optional[str]]:
    """Validate an edited or imported purification-knowledge spreadsheet cell."""
    if has_formula_injection(raw_val):
        return False, "", f"Formula-injection prefix rejected in column '{col_name}'."
    if is_missing_value(raw_val):
        if col_name in REQUIRED_PUR_COLUMNS:
            return False, "", f"Required purification field '{col_name}' cannot be empty."
        return True, "Not specified", None
    return True, str(raw_val).strip(), None
