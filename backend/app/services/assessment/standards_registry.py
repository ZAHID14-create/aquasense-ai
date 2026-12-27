"""Verified standards registry mapping dataset columns to CSV reference criteria."""

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class CriterionRule:
    """Structured threshold rule verified directly against the audited CSV."""

    dataset_column: str
    csv_parameter: str
    unit: str
    # Drinking water (BIS IS 10500:2012)
    dw_min: Optional[float] = None
    dw_acceptable_max: Optional[float] = None
    dw_permissible_max: Optional[float] = None
    dw_acceptable_text: Optional[str] = None
    dw_permissible_text: Optional[str] = None
    dw_note: Optional[str] = None
    dw_qualified: bool = False  # e.g. Uranium competing regulatory bases
    # Agricultural irrigation (FAO Paper 29 Rev. 1 / CPCB Class E)
    irr_min: Optional[float] = None
    irr_max: Optional[float] = None  # upper bound for severe / CPCB Class E
    irr_moderate_max: Optional[float] = None
    irr_text: Optional[str] = None
    irr_note: Optional[str] = None
    # Aquatic life (CPCB Class D)
    aq_min: Optional[float] = None
    aq_max: Optional[float] = None
    aq_text: Optional[str] = None
    aq_requires_speciation: bool = False
    aq_note: Optional[str] = None


WATER_USE_CATEGORIES: Dict[str, Dict[str, str]] = {
    "drinking_water": {
        "label": "Drinking Water (includes cooking & food preparation)",
        "reference": "BIS IS 10500:2012 (Second Revision)",
        "description": "Evaluates acceptable and permissible limits separately; does not substitute for laboratory certification.",
    },
    "domestic_non_drinking": {
        "label": "Domestic Non-Drinking Use (bathing, laundry, cleaning floors & utensils)",
        "reference": "Irrigation_Limit_or_Guidance (project-configured proxy; not an official domestic standard)",
        "description": "Evaluated using the dataset's Irrigation_Limit_or_Guidance as a project-configured proxy; not an official household-water standard.",
    },
    "agricultural_irrigation": {
        "label": "Agricultural Irrigation",
        "reference": "FAO Irrigation & Drainage Paper 29 Rev. 1 / CPCB Class E",
        "description": "Context-dependent crop, soil, and irrigation-method guidance.",
    },
    "aquatic_life": {
        "label": "Aquatic Life (Wildlife & Fisheries)",
        "reference": "CPCB Designated Best Use Class D",
        "description": "Surface-water ecological criteria; free ammonia requires pH/temperature speciation.",
    },
}


# Verified mappings from CLE_combined_water_quality_by_d columns to CSV Parameter rows
VERIFIED_CRITERIA_RULES: List[CriterionRule] = [
    CriterionRule(
        dataset_column="Potential of Hydrogen (pH)",
        csv_parameter="pH",
        unit="pH units",
        dw_min=6.5,
        dw_acceptable_max=8.5,
        dw_permissible_max=8.5,
        dw_acceptable_text="6.5–8.5",
        dw_permissible_text="No relaxation (6.5–8.5)",
        irr_min=6.0,
        irr_max=8.5,
        irr_text="CPCB Class E: 6.0–8.5; FAO normal: 6.5–8.4",
        aq_min=6.5,
        aq_max=8.5,
        aq_text="CPCB Class D: 6.5–8.5",
    ),
    CriterionRule(
        dataset_column="Turbidity (NTU)",
        csv_parameter="Turbidity",
        unit="NTU",
        dw_acceptable_max=1.0,
        dw_permissible_max=5.0,
        dw_acceptable_text="≤ 1 NTU",
        dw_permissible_text="≤ 5 NTU",
    ),
    CriterionRule(
        dataset_column="Total Dissolved Solids (mg/L)",
        csv_parameter="Total Dissolved Solids (TDS)",
        unit="mg/L",
        dw_acceptable_max=500.0,
        dw_permissible_max=2000.0,
        dw_acceptable_text="≤ 500 mg/L",
        dw_permissible_text="≤ 2000 mg/L",
        irr_moderate_max=450.0,
        irr_max=2000.0,
        irr_text="FAO: <450 no restriction; 450–2000 slight–moderate; >2000 severe",
    ),
    CriterionRule(
        dataset_column="Total Hardness (mgCaCO3/L)",
        csv_parameter="Total Hardness",
        unit="mg/L as CaCO3",
        dw_acceptable_max=200.0,
        dw_permissible_max=600.0,
        dw_acceptable_text="≤ 200 mg/L",
        dw_permissible_text="≤ 600 mg/L",
    ),
    CriterionRule(
        dataset_column="Total Alkalinity (mg/L as CaCO3)",
        csv_parameter="Total Alkalinity (as CaCO3)",
        unit="mg/L as CaCO3",
        dw_acceptable_max=200.0,
        dw_permissible_max=600.0,
        dw_acceptable_text="≤ 200 mg/L",
        dw_permissible_text="≤ 600 mg/L",
    ),
    CriterionRule(
        dataset_column="Calcium (mg/L)",
        csv_parameter="Calcium",
        unit="mg/L",
        dw_acceptable_max=75.0,
        dw_permissible_max=200.0,
        dw_acceptable_text="≤ 75 mg/L",
        dw_permissible_text="≤ 200 mg/L",
    ),
    CriterionRule(
        dataset_column="Magnesium (mg/L)",
        csv_parameter="Magnesium",
        unit="mg/L",
        dw_acceptable_max=30.0,
        dw_permissible_max=100.0,
        dw_acceptable_text="≤ 30 mg/L",
        dw_permissible_text="≤ 100 mg/L",
    ),
    CriterionRule(
        dataset_column="Chloride (mg/L)",
        csv_parameter="Chloride",
        unit="mg/L",
        dw_acceptable_max=250.0,
        dw_permissible_max=1000.0,
        dw_acceptable_text="≤ 250 mg/L",
        dw_permissible_text="≤ 1000 mg/L",
        irr_moderate_max=142.0,
        irr_max=355.0,
        irr_text="FAO surface: <142 no restriction; 142–355 slight–moderate; >355 severe",
    ),
    CriterionRule(
        dataset_column="Sulphate (mg/L)",
        csv_parameter="Sulphate",
        unit="mg/L",
        dw_acceptable_max=200.0,
        dw_permissible_max=400.0,
        dw_acceptable_text="≤ 200 mg/L",
        dw_permissible_text="≤ 400 mg/L",
    ),
    CriterionRule(
        dataset_column="Nitrate (mg/L)",
        csv_parameter="Nitrate (as NO3)",
        unit="mg/L",
        dw_acceptable_max=45.0,
        dw_permissible_max=45.0,
        dw_acceptable_text="≤ 45 mg/L as NO3",
        dw_permissible_text="No relaxation (≤ 45 mg/L)",
        irr_moderate_max=22.14,  # 5 mg/L N * 62/14
        irr_max=132.86,  # 30 mg/L N * 62/14
        irr_text="FAO nitrate-N converted (NO3 = NO3-N × 62/14): <22.14 no restriction; >132.86 severe",
    ),
    CriterionRule(
        dataset_column="Nitrate N (mgN/L)",
        csv_parameter="Nitrate-N",
        unit="mg N/L",
        dw_acceptable_max=10.16,
        dw_permissible_max=10.16,
        dw_acceptable_text="≤ 10.16 mg N/L (stoichiometric equiv. of 45 mg/L NO3)",
        dw_permissible_text="No relaxation",
        irr_moderate_max=5.0,
        irr_max=30.0,
        irr_text="FAO: <5 mg/L N little effect; 5–30 slight–moderate; >30 severe",
    ),
    CriterionRule(
        dataset_column="Amonia N (mgN/L)",
        csv_parameter="Ammonia-N (total ammonia as N)",
        unit="mg N/L",
        dw_acceptable_max=0.5,
        dw_permissible_max=0.5,
        dw_acceptable_text="≤ 0.5 mg N/L",
        dw_permissible_text="No relaxation",
        aq_max=1.2,
        aq_text="CPCB Class D: free ammonia (as N) ≤ 1.2 mg/L (requires pH/temp speciation)",
        aq_requires_speciation=True,
    ),
    CriterionRule(
        dataset_column="Dissolved oxygen (mg/L)",
        csv_parameter="Dissolved Oxygen",
        unit="mg/L",
        aq_min=4.0,
        aq_text="CPCB Class D: ≥ 4.0 mg/L",
    ),
    CriterionRule(
        dataset_column="Electric Conductivity (I 1/4 S/cm)",
        csv_parameter="Electrical Conductivity (EC)",
        unit="µS/cm",
        irr_moderate_max=700.0,
        irr_max=2250.0,
        irr_text="CPCB Class E: ≤ 2250 µS/cm; FAO ECw <700 no restriction, 700–3000 slight–moderate",
    ),
    CriterionRule(
        dataset_column="Sodium Adsorption Ratio (%)",
        csv_parameter="Sodium Adsorption Ratio (SAR)",
        unit="dimensionless (raw header: %)",
        irr_max=26.0,
        irr_text="CPCB Class E: ≤ 26 (interpret with EC for FAO infiltration)",
    ),
    CriterionRule(
        dataset_column="Iron(mg/L)",
        csv_parameter="Iron",
        unit="mg/L",
        dw_acceptable_max=0.3,
        dw_permissible_max=0.3,
        dw_acceptable_text="≤ 0.3 mg/L",
        dw_permissible_text="No relaxation",
        dw_note="IS 10500 Table 2 note: combined Fe + Mn ≤ 0.3 mg/L.",
        irr_max=5.0,
        irr_text="FAO Table 21: ≤ 5.0 mg/L",
    ),
    CriterionRule(
        dataset_column="Arsenic (mg/L)",
        csv_parameter="Arsenic",
        unit="mg/L",
        dw_acceptable_max=0.01,
        dw_permissible_max=0.05,
        dw_acceptable_text="≤ 0.01 mg/L",
        dw_permissible_text="≤ 0.05 mg/L (only in absence of alternate source)",
        irr_max=0.10,
        irr_text="FAO Table 21: ≤ 0.10 mg/L",
    ),
    CriterionRule(
        dataset_column="Cadmium (mg/L)",
        csv_parameter="Cadmium",
        unit="mg/L",
        dw_acceptable_max=0.003,
        dw_permissible_max=0.003,
        dw_acceptable_text="≤ 0.003 mg/L",
        dw_permissible_text="No relaxation",
        irr_max=0.01,
        irr_text="FAO Table 21: ≤ 0.01 mg/L",
    ),
    CriterionRule(
        dataset_column="Chromium (mg/L)",
        csv_parameter="Chromium (total)",
        unit="mg/L",
        dw_acceptable_max=0.05,
        dw_permissible_max=0.05,
        dw_acceptable_text="≤ 0.05 mg/L",
        dw_permissible_text="No relaxation",
        irr_max=0.10,
        irr_text="FAO Table 21: ≤ 0.10 mg/L",
    ),
    CriterionRule(
        dataset_column="Copper (mg/L)",
        csv_parameter="Copper",
        unit="mg/L",
        dw_acceptable_max=0.05,
        dw_permissible_max=1.5,
        dw_acceptable_text="≤ 0.05 mg/L",
        dw_permissible_text="≤ 1.5 mg/L",
        irr_max=0.20,
        irr_text="FAO Table 21: ≤ 0.20 mg/L",
    ),
    CriterionRule(
        dataset_column="Lead (mg/L)",
        csv_parameter="Lead",
        unit="mg/L",
        dw_acceptable_max=0.01,
        dw_permissible_max=0.01,
        dw_acceptable_text="≤ 0.01 mg/L",
        dw_permissible_text="No relaxation",
        irr_max=5.0,
        irr_text="FAO Table 21: ≤ 5.0 mg/L",
    ),
    CriterionRule(
        dataset_column="Mercury(mg/L)",
        csv_parameter="Mercury",
        unit="mg/L",
        dw_acceptable_max=0.001,
        dw_permissible_max=0.001,
        dw_acceptable_text="≤ 0.001 mg/L",
        dw_permissible_text="No relaxation",
    ),
    CriterionRule(
        dataset_column="Nickel (mg/L)",
        csv_parameter="Nickel",
        unit="mg/L",
        dw_acceptable_max=0.02,
        dw_permissible_max=0.02,
        dw_acceptable_text="≤ 0.02 mg/L",
        dw_permissible_text="No relaxation",
        irr_max=0.20,
        irr_text="FAO Table 21: ≤ 0.20 mg/L",
    ),
    CriterionRule(
        dataset_column="Zinc (mg/L)",
        csv_parameter="Zinc",
        unit="mg/L",
        dw_acceptable_max=5.0,
        dw_permissible_max=15.0,
        dw_acceptable_text="≤ 5 mg/L",
        dw_permissible_text="≤ 15 mg/L",
        irr_max=2.0,
        irr_text="FAO Table 21: ≤ 2.0 mg/L",
    ),
    CriterionRule(
        dataset_column="Fecal Coliform (MPN/100mL)",
        csv_parameter="Thermotolerant (Faecal) Coliform",
        unit="MPN/100 mL",
        dw_acceptable_max=0.0,
        dw_permissible_max=0.0,
        dw_acceptable_text="0 (not detectable in 100 mL)",
        dw_permissible_text="No relaxation",
    ),
    CriterionRule(
        dataset_column="Total Coliform (MPN/100mL)",
        csv_parameter="Total Coliform",
        unit="MPN/100 mL",
        dw_acceptable_max=0.0,
        dw_permissible_max=0.0,
        dw_acceptable_text="0 in treated/distribution water (IS 10500 Table 6)",
        dw_permissible_text="No relaxation (treated/distribution point)",
        dw_note="IS 10500 Table 6 applies to treated water entering/within distribution, not a generic raw-source criterion.",
    ),
    CriterionRule(
        dataset_column="Uranium(mg/L)",
        csv_parameter="Uranium",
        unit="mg/L",
        dw_qualified=True,
        dw_acceptable_text="Qualified: 0.03 mg/L (WHO/USEPA) vs 0.06 mg/L (AERB)",
        dw_permissible_text="Regulatory basis must be selected",
        dw_note="CSV Validation_Status: Qualified — do not use as a single pass/fail threshold until regulatory basis is selected.",
    ),
    CriterionRule(
        dataset_column="Manual Daily Suspended Sediments (g/L)",
        csv_parameter="Manual Daily Suspended Sediments",
        unit="g/L",
        irr_moderate_max=0.05,  # 50 mg/L = 0.05 g/L
        irr_max=0.10,  # 100 mg/L = 0.10 g/L
        irr_text="FAO Table 24 drip-clogging: <0.05 g/L no restriction; 0.05–0.10 slight–moderate; >0.10 severe",
    ),
]
