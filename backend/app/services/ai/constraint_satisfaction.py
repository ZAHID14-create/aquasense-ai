"""Algorithm 4: Constraint Satisfaction (CSP) for purification train filtering."""

from typing import Any, Dict, List, Optional

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.data_manager import CentralDataManager


class ConstraintSatisfactionService:
    """Selects feasible treatment options from the purification CSV under hard/soft constraints."""

    MODEL_VERSION = "csp-v1.0.0"

    SPECIALIST_ONLY_PARAMS = {"Arsenic", "Cadmium", "Chromium (total)", "Mercury", "Lead", "Nickel", "Uranium"}

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def run(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        scale: str = "community",
    ) -> Dict[str, Any]:
        engine = WaterQualityAssessmentEngine(self.data_manager)
        assessment = engine.assess(source_id=source_id, observation_id=observation_id)

        # Collect verified exceedances across evaluated categories
        exceeded_params: List[str] = []
        for cat_res in assessment["categories"].values():
            for p in cat_res["exceeded_parameters"]:
                if p not in exceeded_params:
                    exceeded_params.append(p)

        pur_df = self.data_manager._require_pur().dataframe
        pur_map = {str(r["Parameter"]).strip(): r for _, r in pur_df.iterrows()}

        # Check raw turbidity for pre-filtration constraint
        rec = engine._get_target_record(source_id=source_id, observation_id=observation_id)
        turbidity = rec["measurements"].get("Turbidity (NTU)")

        satisfied_constraints: List[str] = []
        unsatisfied_constraints: List[str] = []
        feasible_options: List[Dict[str, Any]] = []
        excluded_options: List[Dict[str, Any]] = []

        if not exceeded_params:
            satisfied_constraints.append("No configured criterion exceedances detected; active contaminant-removal treatment not triggered.")
        else:
            for param in exceeded_params:
                row = pur_map.get(param)
                if row is None:
                    unsatisfied_constraints.append(f"No purification knowledge record found for '{param}'.")
                    continue

                methods = str(row["Purification_Methods"])
                substances = str(row["Purification_Substances"])
                conditions = str(row["Treatment_Conditions"])
                limitations = str(row["Treatment_Notes_and_Limitations"])

                # Constraint 1: Household-scale exclusion for hazardous/specialist contaminants
                if scale == "household" and param in self.SPECIALIST_ONLY_PARAMS:
                    excluded_options.append({
                        "parameter": param,
                        "methods": methods,
                        "reason": f"Excluded at household scale: '{param}' requires specialist design, speciation, and hazardous residual/sludge disposal.",
                    })
                    unsatisfied_constraints.append(f"Household-scale constraint violated for {param} (specialist/hazardous residual management required).")
                    continue

                # Constraint 2: Pre-filtration required before disinfection when turbidity > 1 NTU
                pre_req = []
                if param in {"Thermotolerant (Faecal) Coliform", "Total Coliform"} and (turbidity is None or turbidity > 1.0):
                    pre_req.append("Upstream clarification/filtration required before disinfection (turbidity > 1 NTU or unmeasured).")
                    satisfied_constraints.append("Enforced pre-filtration-before-disinfection sequencing constraint.")

                feasible_options.append({
                    "parameter": param,
                    "purification_methods": methods,
                    "purification_substances": substances,
                    "treatment_conditions": conditions,
                    "prerequisites": pre_req,
                    "limitations": limitations,
                })
                satisfied_constraints.append(f"Matched verified treatment guidance for '{param}' at {scale} scale.")

        return {
            "algorithm": "Constraint Satisfaction",
            "status": "completed",
            "model_version": self.MODEL_VERSION,
            "source_id": assessment["source_id"],
            "observation_id": assessment["observation_id"],
            "result": {
                "scale": scale,
                "exceeded_parameters": exceeded_params,
                "feasible_treatment_options": feasible_options,
                "excluded_options": excluded_options,
                "satisfied_constraints": satisfied_constraints,
                "unsatisfied_constraints": unsatisfied_constraints,
            },
            "evidence_and_explanations": [
                f"Evaluated {len(exceeded_params)} exceeded parameters against purification knowledge CSV at '{scale}' scale."
            ],
            "limitations_and_warnings": [
                "No treatment dosages, contact times, or percentage removal efficiencies are invented; bench/pilot testing is required per Treatment_Conditions."
            ],
        }
