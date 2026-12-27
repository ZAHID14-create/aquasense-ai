"""Algorithm 1: Forward Chaining rule-based inference engine."""

from typing import Any, Dict, List, Optional

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager


class ForwardChainingService:
    """Evaluates all four water-use categories independently and chains purification rules."""

    MODEL_VERSION = "fc-v1.0.0"

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager
        self.engine = WaterQualityAssessmentEngine(data_manager)

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        assessment = self.engine.assess(source_id=source_id, observation_id=observation_id)
        pur_df = self.data_manager._require_pur().dataframe

        pur_lookup = {
            str(r["Parameter"]).strip(): {
                "purification_methods": str(r["Purification_Methods"]),
                "purification_substances": str(r["Purification_Substances"]),
                "treatment_conditions": str(r["Treatment_Conditions"]),
                "limitations": str(r["Treatment_Notes_and_Limitations"]),
            }
            for _, r in pur_df.iterrows()
        }

        all_rules: List[Dict[str, Any]] = []
        matched_treatments: List[Dict[str, Any]] = []
        seen_params = set()
        explanations: List[str] = []

        for cat_key, cat_res in assessment["categories"].items():
            explanations.append(
                f"[{cat_res['category_label']}] Status: {cat_res['assessment_status']} "
                f"(assessed={cat_res['parameters_assessed']}/{cat_res['applicable_parameters_total']}, "
                f"missing={cat_res['missing_measurements']}, unconfigured={cat_res['unconfigured_criteria']})."
            )
            all_rules.extend(cat_res["triggered_rules"])
            for param in cat_res["exceeded_parameters"]:
                if param not in seen_params and param in pur_lookup:
                    seen_params.add(param)
                    t_info = pur_lookup[param]
                    matched_treatments.append({
                        "triggered_by_parameter": param,
                        "category": cat_key,
                        **t_info,
                    })
                    all_rules.append({
                        "rule_id": f"FC-TREAT-{param.upper().replace(' ', '_')}",
                        "category": cat_key,
                        "outcome": "treatment_knowledge_matched",
                        "explanation": f"Contaminant '{param}' exceeded criteria; retrieved reference treatment methods from purification CSV.",
                    })

        return {
            "algorithm": "Forward Chaining",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": assessment["source_id"],
            "observation_id": assessment["observation_id"],
            "result": {
                "categories": assessment["categories"],
                "triggered_rules_count": len(all_rules),
                "triggered_rules": all_rules,
                "matched_purification_guidance": matched_treatments,
            },
            "evidence_and_explanations": explanations,
            "limitations_and_warnings": [
                assessment["disclaimer"],
                "Domestic non-drinking criteria are not configured in the supplied dataset and are never substituted with drinking-water limits.",
            ],
        }
