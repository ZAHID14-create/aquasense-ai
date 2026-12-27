"""Intelligent Purification Recommendation Engine (Phase 6)."""

import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.ai.constraint_satisfaction import ConstraintSatisfactionService
from app.services.ai.forward_chaining import ForwardChainingService
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager, _clean_str

NOT_SPECIFIED_MSG = "Not specified in supplied reference — Requires engineering design and laboratory validation"


def _csv_field(row: Any, column: str, default: str = "Not available") -> str:
    val = _clean_str(row.get(column)) if hasattr(row, "get") else None
    return val if val else default


class PurificationRecommendationService:
    """Matches verified water-quality exceedances to the AquaSense AI master purification CSV."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self.assessment_engine = WaterQualityAssessmentEngine(data_manager)
        self.fc_service = ForwardChainingService(data_manager)
        self.csp_service = ConstraintSatisfactionService(data_manager)

    def list_methods_catalog(self) -> Dict[str, Any]:
        snap = self.data_manager._require_pur()
        df = snap.dataframe
        items = [
            {
                "parameter": _csv_field(r, "Parameter", ""),
                "parameter_role": _csv_field(r, "Parameter_Role", ""),
                "unit_or_reporting_basis": _csv_field(r, "Unit_or_Reporting_Basis", ""),
                "purification_methods": _csv_field(r, "Purification_Methods", "NOT CONFIGURED"),
                "purification_substances": _csv_field(r, "Purification_Substances", "NOT CONFIGURED"),
                "treatment_conditions": _csv_field(r, "Treatment_Conditions", "Not specified"),
                "treatment_notes_and_limitations": _csv_field(r, "Treatment_Notes_and_Limitations", "Not specified"),
                "reference_standard": _csv_field(r, "Reference_Standard", "Not specified"),
                "validation_status": _csv_field(r, "Validation_Status", "Not configured"),
                "domestic_use_assessment_status": _csv_field(r, "Domestic_Use_Assessment_Status", "NOT CONFIGURED"),
                "drinking_threshold_conflict_status": _csv_field(r, "Drinking_Threshold_Conflict_Status", ""),
                "master_audit_status": _csv_field(r, "Master_Audit_Status", ""),
            }
            for _, r in df.iterrows()
        ]
        return {"dataset_version": snap.version, "total_methods": len(items), "items": items}

    def recommend(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        water_use_category: str = "drinking_water",
        scale: str = "community",
    ) -> Dict[str, Any]:
        status_info = self.data_manager.get_data_status()
        wq_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "water_quality"), 1)
        pur_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "purification_knowledge"), 1)

        assessment = self.assessment_engine.assess(
            source_id=source_id,
            observation_id=observation_id,
            category_filter=water_use_category,
        )
        cat_res = assessment["categories"][water_use_category]
        fc_res = self.fc_service.run(source_id=assessment["source_id"], observation_id=assessment["observation_id"])
        csp_res = self.csp_service.run(
            source_id=assessment["source_id"],
            observation_id=assessment["observation_id"],
            scale=scale,
        )

        pur_df = self.data_manager._require_pur().dataframe
        pur_map = {str(r["Parameter"]).strip(): r for _, r in pur_df.iterrows()}

        # Build parameter evaluation lookup for measured values & criteria
        eval_map = {e["standard_parameter"]: e for e in cat_res["parameter_evaluations"]}
        insufficient_evidence_params = [
            e["standard_parameter"]
            for e in cat_res["parameter_evaluations"]
            if e["status"] in {"Missing measurement", "Criteria not configured"}
        ]

        recommendations: List[Dict[str, Any]] = []
        for param in cat_res["exceeded_parameters"]:
            csv_row = pur_map.get(param)
            ev = eval_map.get(param, {})
            if csv_row is None:
                continue

            crit_text = ev.get("permissible_limit") or ev.get("acceptable_limit") or "Configured criterion exceeded"
            methods = _csv_field(csv_row, "Purification_Methods", "NOT CONFIGURED")
            substances = _csv_field(csv_row, "Purification_Substances", "NOT CONFIGURED")
            role = _csv_field(csv_row, "Parameter_Role", "Water-quality parameter")
            conditions = _csv_field(csv_row, "Treatment_Conditions", "Not specified in supplied reference")
            limitations = _csv_field(csv_row, "Treatment_Notes_and_Limitations", "Not specified in supplied reference")
            sampling_pt = _csv_field(csv_row, "Applicable_Sampling_Point", "Representative water sample")
            ref_std = _csv_field(csv_row, "Reference_Standard", "Not specified")
            val_status = _csv_field(csv_row, "Validation_Status", "Not configured")

            recommendations.append({
                "target_contaminant": param,
                "measured_value": ev.get("measured_value"),
                "unit": ev.get("unit") or _csv_field(csv_row, "Unit_or_Reporting_Basis", ""),
                "applicable_reference_criterion": crit_text,
                "treatment_method": methods,
                "purification_substance_or_medium": substances,
                "reason_for_recommendation": ev.get("explanation") or f"Measured {param} exceeds {water_use_category} criterion.",
                "treatment_mechanism": f"{role}: managed via {methods}.",
                "operating_conditions": conditions,
                "dosage": NOT_SPECIFIED_MSG,
                "contact_time": NOT_SPECIFIED_MSG,
                "expected_removal_efficiency": NOT_SPECIFIED_MSG,
                "limitations": limitations,
                "safety_considerations": f"Sampling point: {sampling_pt}. {limitations}",
                "reference_information": f"{ref_std} ({val_status})",
                "domestic_use_assessment_status": _csv_field(csv_row, "Domestic_Use_Assessment_Status", "NOT CONFIGURED"),
                "domestic_use_criteria_source": _csv_field(csv_row, "Domestic_Use_Criteria_Source", ""),
                "source_version_difference_flag": _csv_field(csv_row, "Source_Version_Difference_Flag", "NO"),
                "drinking_threshold_conflict_status": _csv_field(csv_row, "Drinking_Threshold_Conflict_Status", ""),
                "master_audit_status": _csv_field(csv_row, "Master_Audit_Status", ""),
                "regulatory_use_status": _csv_field(csv_row, "Regulatory_Use_Status", ""),
                "official_reference_urls_checked": _csv_field(csv_row, "Official_Reference_URLs_Checked", ""),
            })

        # Multi-contaminant compatibility & conflict checks
        conflicts_and_sequences: List[str] = []
        exceeded_set = set(cat_res["exceeded_parameters"])
        if len(exceeded_set) > 1:
            conflicts_and_sequences.append(
                f"Multi-contaminant profile detected ({', '.join(sorted(exceeded_set))}); "
                "combined treatment train requires bench/jar validation for competing ions and pH."
            )
        if "pH" in exceeded_set and len(exceeded_set) > 1:
            conflicts_and_sequences.append(
                "Sequencing note: pH adjustment/neutralization affects coagulation, arsenic adsorption, and chlorination efficacy."
            )
        if ("Thermotolerant (Faecal) Coliform" in exceeded_set or "Total Coliform" in exceeded_set) and "Turbidity" in exceeded_set:
            conflicts_and_sequences.append(
                "Required sequence: Clarify/filter high turbidity before UV or chlorine disinfection."
            )

        rec_key = f"{assessment['source_id']}|{assessment['observation_id']}|{water_use_category}|{scale}|wq{wq_ver}|pur{pur_ver}"
        rec_id = f"REC-{hashlib.sha256(rec_key.encode('utf-8')).hexdigest()[:12].upper()}"

        payload = {
            "recommendation_id": rec_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "water_quality_dataset_version": wq_ver,
            "purification_dataset_version": pur_ver,
            "cache_generation": status_info["cache_generation"],
            "source_id": assessment["source_id"],
            "observation_id": assessment["observation_id"],
            "station": assessment["station"],
            "district": assessment["district"],
            "water_type": assessment["water_type"],
            "intended_water_use": water_use_category,
            "intended_water_use_label": cat_res["category_label"],
            "scale": scale,
            "assessment_status": cat_res["assessment_status"],
            "exceeded_parameters": cat_res["exceeded_parameters"],
            "insufficient_evidence_parameters": insufficient_evidence_params,
            "regulatory_use_status": assessment.get("regulatory_use_status"),
            "domestic_proxy_disclaimer": assessment.get("domestic_proxy_disclaimer"),
            "recommendations": recommendations,
            "compatibility_and_sequencing": {
                "csp_satisfied_constraints": csp_res["result"]["satisfied_constraints"],
                "csp_unsatisfied_constraints": csp_res["result"]["unsatisfied_constraints"],
                "excluded_options": csp_res["result"]["excluded_options"],
                "multi_contaminant_notes": conflicts_and_sequences,
                "forward_chaining_rules_count": fc_res["result"]["triggered_rules_count"],
            },
            "limitations_and_warnings": [
                "Recommendations apply ONLY to the selected water-use category and do not guarantee suitability for any other use.",
                "Dosage, contact time, and removal efficiency are not specified in the supplied reference dataset and require engineering design and laboratory validation.",
                *cat_res["limitations_and_warnings"],
            ],
        }

        with self.data_manager._lock:
            self.data_manager._query_cache[f"rec_{rec_id}"] = payload
        return payload

    def get_cached_recommendation(self, recommendation_id: str) -> Optional[Dict[str, Any]]:
        status_info = self.data_manager.get_data_status()
        with self.data_manager._lock:
            rec = self.data_manager._query_cache.get(f"rec_{recommendation_id}")
            if rec and rec.get("cache_generation") == status_info["cache_generation"]:
                return rec
        return None
