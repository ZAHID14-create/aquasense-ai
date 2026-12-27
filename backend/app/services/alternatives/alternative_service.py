"""Same-district alternative water-source discovery and ranking service (Phase 6)."""

import math
from typing import Any, Dict, List, Optional

from app.services.alternatives.haversine import haversine_km
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES, WATER_USE_CATEGORIES
from app.services.data_manager import CentralDataManager


NO_ALTERNATIVE_MSG = (
    "No nearby alternative sources meet the configured suitability criteria for this water-use category in the selected district."
)
SUSPICIOUS_SAME_DISTRICT_KM = 150.0


class AlternativeSourceService:
    """Finds and ranks better alternative sources strictly within the selected source's district."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self.assessment_engine = WaterQualityAssessmentEngine(data_manager)

    @staticmethod
    def _has_valid_coords(src_obj: Dict[str, Any]) -> bool:
        lat = src_obj.get("latitude")
        lon = src_obj.get("longitude")
        if not src_obj.get("coordinate_valid") or lat is None or lon is None:
            return False
        try:
            f_lat = float(lat)
            f_lon = float(lon)
        except (TypeError, ValueError):
            return False
        return math.isfinite(f_lat) and math.isfinite(f_lon) and -90.0 <= f_lat <= 90.0 and -180.0 <= f_lon <= 180.0

    @staticmethod
    def _compute_exceedance_severity(cat_eval: Dict[str, Any]) -> float:
        """Sum relative exceedance ratios for a category assessment."""
        severity = 0.0
        for ev in cat_eval["parameter_evaluations"]:
            if ev["status"] != "Exceeds configured criteria" or ev["measured_value"] is None:
                continue
            val = float(ev["measured_value"])
            rule = next((r for r in VERIFIED_CRITERIA_RULES if r.csv_parameter == ev["standard_parameter"]), None)
            if rule is None:
                severity += 1.0
                continue
            if cat_eval["category"] == "drinking_water":
                if rule.dw_permissible_max is not None and val > rule.dw_permissible_max:
                    denom = rule.dw_permissible_max if rule.dw_permissible_max > 0 else 1.0
                    severity += (val - rule.dw_permissible_max) / denom
                elif rule.dw_min is not None and val < rule.dw_min:
                    severity += (rule.dw_min - val) / rule.dw_min
            elif cat_eval["category"] == "agricultural_irrigation":
                if rule.irr_max is not None and val > rule.irr_max:
                    severity += (val - rule.irr_max) / (rule.irr_max or 1.0)
                elif rule.irr_min is not None and val < rule.irr_min:
                    severity += (rule.irr_min - val) / (rule.irr_min or 1.0)
            elif cat_eval["category"] == "aquatic_life":
                if rule.aq_max is not None and val > rule.aq_max:
                    severity += (val - rule.aq_max) / (rule.aq_max or 1.0)
                elif rule.aq_min is not None and val < rule.aq_min:
                    severity += (rule.aq_min - val) / (rule.aq_min or 1.0)
        return round(severity, 3)

    def find_alternatives(
        self,
        source_id: str,
        water_use_category: str = "drinking_water",
        max_results: int = 10,
    ) -> Dict[str, Any]:
        if water_use_category not in WATER_USE_CATEGORIES:
            raise ValueError(f"Unknown water-use category '{water_use_category}'.")

        detail = self.data_manager.get_source_detail(source_id)
        if detail is None:
            raise KeyError(f"Source ID '{source_id}' not found.")

        src = detail["source"]
        district = (src.get("district") or "").strip()
        status_info = self.data_manager.get_data_status()
        wq_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "water_quality"), 1)
        pur_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "purification_knowledge"), 1)

        if not district:
            return {
                "water_quality_dataset_version": wq_ver,
                "purification_dataset_version": pur_ver,
                "water_use_category": water_use_category,
                "selected_source": src,
                "same_district_restricted": True,
                "message": "Selected source has no valid district; same-district alternative discovery cannot be performed.",
                "ranked_alternatives": [],
                "excluded_insufficient_or_incomparable_count": 0,
            }

        sel_assess = self.assessment_engine.assess(source_id=source_id, category_filter=water_use_category)
        sel_cat = sel_assess["categories"][water_use_category]
        sel_obs = detail["observations"][0]
        sel_measured = {k for k, v in sel_obs["measurements"].items() if v is not None}
        sel_severity = self._compute_exceedance_severity(sel_cat)
        sel_ex_count = len(sel_cat["exceeded_parameters"])
        sel_status = sel_cat["assessment_status"]
        sel_has_coords = self._has_valid_coords(src)

        # Retrieve ALL sources strictly within the same district
        all_dist_items, _ = self.data_manager.query_water_sources(district=district, page=1, page_size=5000)
        same_dist_candidates = [
            item for item in all_dist_items
            if (item.get("district") or "").strip().lower() == district.lower() and item["source_id"] != source_id
        ]

        full_sel_assess = self.assessment_engine.assess(source_id=source_id)

        if not sel_has_coords:
            return {
                "water_quality_dataset_version": wq_ver,
                "purification_dataset_version": pur_ver,
                "water_use_category": water_use_category,
                "water_use_category_label": WATER_USE_CATEGORIES[water_use_category]["label"],
                "same_district_restricted": True,
                "district": district,
                "district_boundary_available": False,
                "selected_source": {
                    **src,
                    "assessment_status": sel_status,
                    "exceedance_count": sel_ex_count,
                    "exceeded_parameters": sel_cat["exceeded_parameters"],
                    "severity_score": sel_severity,
                    "parameters_assessed": sel_cat["parameters_assessed"],
                    "applicable_parameters_total": sel_cat["applicable_parameters_total"],
                    "data_completeness_pct": sel_cat["coverage_pct"],
                    "purity_and_impurity": full_sel_assess.get("purity_and_impurity"),
                    "all_category_statuses": {
                        k: v["assessment_status"] for k, v in full_sel_assess["categories"].items()
                    },
                    "parameter_evaluations": sel_cat["parameter_evaluations"],
                    "key_measurements": {
                        k: sel_obs["measurements"].get(k)
                        for k in [
                            "Potential of Hydrogen (pH)",
                            "Total Dissolved Solids (mg/L)",
                            "Chloride (mg/L)",
                            "Total Hardness (mgCaCO3/L)",
                            "Arsenic (mg/L)",
                            "Iron(mg/L)",
                        ]
                    },
                },
                "message": "Selected source lacks valid latitude/longitude coordinates; distance-based ranking cannot be computed.",
                "total_same_district_candidates": len(same_dist_candidates),
                "qualifying_alternatives_count": 0,
                "excluded_insufficient_or_incomparable_count": len(same_dist_candidates),
                "excluded_missing_coordinates_count": len(same_dist_candidates),
                "excluded_reasons": [
                    f"Selected source '{src.get('station')}' has missing or invalid latitude/longitude coordinates."
                ],
                "ranked_alternatives": [],
                "ranking_explanation": (
                    "Ranked strictly within the same district by nearest Haversine distance (km) among sources "
                    "that meet configured criteria (GREEN). Sources lacking valid coordinates are excluded."
                ),
            }

        ranked: List[Dict[str, Any]] = []
        excluded_count = 0
        excluded_missing_coords_count = 0
        excluded_reasons: List[str] = []

        for cand in same_dist_candidates:
            cand_has_coords = self._has_valid_coords(cand)
            if not cand_has_coords:
                excluded_count += 1
                excluded_missing_coords_count += 1
                excluded_reasons.append(
                    f"Excluded '{cand.get('station', cand['source_id'])}': missing or invalid latitude/longitude coordinates."
                )
                continue

            cand_assess = self.assessment_engine.assess(source_id=cand["source_id"], category_filter=water_use_category)
            cand_cat = cand_assess["categories"][water_use_category]
            cand_status = cand_cat["assessment_status"]

            # Strict GREEN suitability filter: ONLY 'Meets configured criteria' is eligible
            if cand_status != "Meets configured criteria":
                excluded_count += 1
                continue

            cand_detail = self.data_manager.get_source_detail(cand["source_id"])
            cand_obs = cand_detail["observations"][0]
            cand_measured = {k for k, v in cand_obs["measurements"].items() if v is not None}
            shared_params = len(sel_measured & cand_measured)

            cand_ex_count = len(cand_cat["exceeded_parameters"])
            cand_severity = self._compute_exceedance_severity(cand_cat)

            dist_km = haversine_km(
                float(src["latitude"]), float(src["longitude"]),
                float(cand["latitude"]), float(cand["longitude"]),
            )
            dist_display = f"{dist_km:.2f} km"
            dist_suspicious = dist_km > SUSPICIOUS_SAME_DISTRICT_KM

            reasons = [
                f"Meets all configured criteria (GREEN) for {WATER_USE_CATEGORIES[water_use_category]['label']}.",
                f"Nearest eligible distance: {dist_km:.2f} km within {district} district.",
            ]

            limitations = [
                "Sampling dates are absent in the supplied dataset; recency could not be evaluated.",
                "Passing configured screening criteria does not constitute laboratory certification or guaranteed potability.",
            ]
            if sel_status == "Insufficient data":
                limitations.append("Selected source has insufficient data; do not assume it is impure or safe.")
            if cand["water_type"] != src["water_type"]:
                limitations.append(f"Different water type ({cand['water_type']} vs {src['water_type']}).")
            if dist_suspicious:
                limitations.append(
                    f"Suspiciously large same-district distance ({dist_km:.2f} km > {SUSPICIOUS_SAME_DISTRICT_KM:.0f} km); verify recorded coordinates."
                )

            ranked.append({
                "source_id": cand["source_id"],
                "station": cand["station"],
                "district": cand["district"],
                "water_type": cand["water_type"],
                "source_agency": cand["source_agency"],
                "latitude": cand.get("latitude"),
                "longitude": cand.get("longitude"),
                "coordinate_valid": cand_has_coords,
                "distance_km": dist_km,
                "distance_display": dist_display,
                "distance_suspicious": dist_suspicious,
                "sampling_date": None,
                "assessment_status": cand_status,
                "exceedance_count": cand_ex_count,
                "exceeded_parameters": cand_cat["exceeded_parameters"],
                "severity_score": cand_severity,
                "parameters_assessed": cand_cat["parameters_assessed"],
                "applicable_parameters_total": cand_cat["applicable_parameters_total"],
                "missing_measurements": cand_cat["missing_measurements"],
                "data_completeness_pct": cand_cat["coverage_pct"],
                "shared_measured_parameters": shared_params,
                "reasons": reasons,
                "limitations": limitations,
                "parameter_evaluations": cand_cat["parameter_evaluations"],
                "key_measurements": {
                    k: cand_obs["measurements"].get(k)
                    for k in [
                        "Potential of Hydrogen (pH)",
                        "Total Dissolved Solids (mg/L)",
                        "Chloride (mg/L)",
                        "Total Hardness (mgCaCO3/L)",
                        "Arsenic (mg/L)",
                        "Iron(mg/L)",
                    ]
                },
            })

        # Primary and decisive ranking factor: ascending geographical distance (km)
        ranked.sort(key=lambda x: (x["distance_km"], x["source_id"]))
        top_ranked = ranked[:max_results]
        for idx, item in enumerate(top_ranked, start=1):
            item["rank"] = idx
            full_cand_assess = self.assessment_engine.assess(source_id=item["source_id"])
            item["purity_and_impurity"] = full_cand_assess.get("purity_and_impurity")
            item["all_category_statuses"] = {
                k: v["assessment_status"] for k, v in full_cand_assess["categories"].items()
            }

        extra_note = (
            f" Domestic basis: {full_sel_assess.get('domestic_proxy_disclaimer')}."
            if water_use_category == "domestic_non_drinking" and full_sel_assess.get("domestic_proxy_disclaimer")
            else ""
        )

        return {
            "water_quality_dataset_version": wq_ver,
            "purification_dataset_version": pur_ver,
            "water_use_category": water_use_category,
            "water_use_category_label": WATER_USE_CATEGORIES[water_use_category]["label"],
            "regulatory_use_status": full_sel_assess.get("regulatory_use_status"),
            "domestic_proxy_disclaimer": full_sel_assess.get("domestic_proxy_disclaimer"),
            "same_district_restricted": True,
            "district": district,
            "district_boundary_available": False,
            "selected_source": {
                **src,
                "assessment_status": sel_status,
                "exceedance_count": sel_ex_count,
                "exceeded_parameters": sel_cat["exceeded_parameters"],
                "severity_score": sel_severity,
                "parameters_assessed": sel_cat["parameters_assessed"],
                "applicable_parameters_total": sel_cat["applicable_parameters_total"],
                "data_completeness_pct": sel_cat["coverage_pct"],
                "purity_and_impurity": full_sel_assess.get("purity_and_impurity"),
                "all_category_statuses": {
                    k: v["assessment_status"] for k, v in full_sel_assess["categories"].items()
                },
                "parameter_evaluations": sel_cat["parameter_evaluations"],
                "key_measurements": {
                    k: sel_obs["measurements"].get(k)
                    for k in [
                        "Potential of Hydrogen (pH)",
                        "Total Dissolved Solids (mg/L)",
                        "Chloride (mg/L)",
                        "Total Hardness (mgCaCO3/L)",
                        "Arsenic (mg/L)",
                        "Iron(mg/L)",
                    ]
                },
            },
            "message": None if top_ranked else NO_ALTERNATIVE_MSG,
            "total_same_district_candidates": len(same_dist_candidates),
            "qualifying_alternatives_count": len(ranked),
            "excluded_insufficient_or_incomparable_count": excluded_count,
            "excluded_missing_coordinates_count": excluded_missing_coords_count,
            "excluded_reasons": excluded_reasons[:10],
            "ranked_alternatives": top_ranked,
            "ranking_explanation": (
                "Filtered strictly within the same district to include ONLY sources meeting configured criteria (GREEN) "
                "for the selected water-use category with valid coordinates, ranked in ascending order of Haversine distance (km)."
                + extra_note
            ),
        }
