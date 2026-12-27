"""Four-category independent water-quality assessment engine."""

import math
from typing import Any, Dict, List, Optional, Tuple

from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES, WATER_USE_CATEGORIES, CriterionRule
from app.services.data_manager import CentralDataManager


def compute_free_ammonia_mg_n(total_ammonia_n: float, ph: float, temp_c: Optional[float]) -> Tuple[float, bool]:
    """Compute un-ionized free ammonia (NH3-N) via Emerson et al. (1975).

    Returns (free_ammonia_mg_n, used_default_25c).
    """
    used_default = temp_c is None
    t_c = 25.0 if temp_c is None else temp_c
    t_k = t_c + 273.15
    pka = 0.09018 + (2729.92 / t_k)
    fraction_nh3 = 1.0 / (1.0 + (10.0 ** (pka - ph)))
    return total_ammonia_n * fraction_nh3, used_default


class WaterQualityAssessmentEngine:
    """Evaluates a water source or observation across the 4 independent water-use categories."""

    MIN_ASSESSED_FOR_SUFFICIENCY = 3

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def _get_target_record(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if observation_id is not None:
            items, _ = self.data_manager.query_water_quality_records(page=1, page_size=1)
            snap = self.data_manager._require_wq()
            sub = snap.dataframe.loc[snap.dataframe["_row_index"] == observation_id]
            if sub.empty:
                raise KeyError(f"Observation ID {observation_id} not found.")
            return self.data_manager._row_to_record_dict(sub.iloc[0], snap.parameter_columns)

        if source_id is not None:
            detail = self.data_manager.get_source_detail(source_id)
            if detail is None or not detail["observations"]:
                raise KeyError(f"Source ID '{source_id}' not found.")
            return detail["observations"][0]

        raise ValueError("Either source_id or observation_id must be provided.")

    @staticmethod
    def _build_unverified_arsenic_zero_eval(
        rule: CriterionRule,
        val: float,
        ref: str,
        acceptable_limit: Optional[str],
        permissible_limit: Optional[str],
    ) -> Dict[str, Any]:
        return {
            "parameter_column": rule.dataset_column,
            "standard_parameter": rule.csv_parameter,
            "measured_value": val,
            "unit": rule.unit,
            "status": "Qualified / Requires verification",
            "acceptable_limit": acceptable_limit,
            "permissible_limit": permissible_limit,
            "within_acceptable": None,
            "within_permissible": None,
            "explanation": (
                "Recorded value is 0 mg/L; the dataset does not specify whether 0 reflects true absence, "
                "below-detection-limit (BDL) substitution, or missing-value encoding. Laboratory verification "
                "is required rather than treating as confirmed compliance."
            ),
            "reference_standard": ref,
        }

    def _evaluate_drinking(self, measurements: Dict[str, Optional[float]], std_refs: Dict[str, str]) -> Dict[str, Any]:
        applicable = [r for r in VERIFIED_CRITERIA_RULES if r.dw_acceptable_max is not None or r.dw_min is not None or r.dw_qualified]
        evals: List[Dict[str, Any]] = []
        rules_fired: List[Dict[str, Any]] = []
        exceeded: List[str] = []
        assessed = 0
        missing = 0
        unconfigured = 0
        warnings: List[str] = [
            "Automated screening only; does not claim laboratory certification or guaranteed potability."
        ]

        for rule in applicable:
            val = measurements.get(rule.dataset_column)
            ref = std_refs.get(rule.csv_parameter, "BIS IS 10500:2012")
            if val is None:
                missing += 1
                evals.append({
                    "parameter_column": rule.dataset_column,
                    "standard_parameter": rule.csv_parameter,
                    "measured_value": None,
                    "unit": rule.unit,
                    "status": "Missing measurement",
                    "acceptable_limit": rule.dw_acceptable_text,
                    "permissible_limit": rule.dw_permissible_text,
                    "within_acceptable": None,
                    "within_permissible": None,
                    "explanation": "Measurement missing in dataset; not imputed.",
                    "reference_standard": ref,
                })
                continue

            if rule.dataset_column == "Arsenic (mg/L)" and val == 0.0:
                unconfigured += 1
                evals.append(
                    self._build_unverified_arsenic_zero_eval(
                        rule, val, ref, rule.dw_acceptable_text, rule.dw_permissible_text
                    )
                )
                arsenic_warn = (
                    "Arsenic is recorded as 0 mg/L; because detection limits and agency zero-encoding "
                    "conventions are unverified in the dataset, it is not treated as confirmed compliance."
                )
                if arsenic_warn not in warnings:
                    warnings.append(arsenic_warn)
                continue

            if rule.dw_qualified:
                unconfigured += 1
                evals.append({
                    "parameter_column": rule.dataset_column,
                    "standard_parameter": rule.csv_parameter,
                    "measured_value": val,
                    "unit": rule.unit,
                    "status": "Criteria not configured",
                    "acceptable_limit": rule.dw_acceptable_text,
                    "permissible_limit": rule.dw_permissible_text,
                    "within_acceptable": None,
                    "within_permissible": None,
                    "explanation": rule.dw_note or "Qualified regulatory basis; single pass/fail threshold not applied.",
                    "reference_standard": ref,
                })
                continue

            assessed += 1
            within_acc = True
            within_perm = True
            if rule.dw_min is not None and val < rule.dw_min:
                within_acc = False
                within_perm = False
            if rule.dw_acceptable_max is not None and val > rule.dw_acceptable_max:
                within_acc = False
            if rule.dw_permissible_max is not None and val > rule.dw_permissible_max:
                within_perm = False

            if not within_perm:
                status = "Exceeds configured criteria"
                exceeded.append(rule.csv_parameter)
                expl = f"Measured {val} {rule.unit} exceeds permissible limit ({rule.dw_permissible_text})."
                rules_fired.append({
                    "rule_id": f"FC-DW-{rule.csv_parameter.upper().replace(' ', '_')}",
                    "category": "drinking_water",
                    "parameter": rule.csv_parameter,
                    "outcome": "exceeds_permissible",
                    "explanation": expl,
                })
            elif not within_acc:
                status = "Meets configured criteria"
                expl = f"Measured {val} {rule.unit} exceeds acceptable limit ({rule.dw_acceptable_text}) but is within permissible limit ({rule.dw_permissible_text})."
                rules_fired.append({
                    "rule_id": f"FC-DW-{rule.csv_parameter.upper().replace(' ', '_')}-CAUTION",
                    "category": "drinking_water",
                    "parameter": rule.csv_parameter,
                    "outcome": "within_permissible_only",
                    "explanation": expl,
                })
            else:
                status = "Meets configured criteria"
                expl = f"Measured {val} {rule.unit} meets acceptable limit ({rule.dw_acceptable_text})."

            if rule.dw_note:
                expl = f"{expl} Note: {rule.dw_note}"

            evals.append({
                "parameter_column": rule.dataset_column,
                "standard_parameter": rule.csv_parameter,
                "measured_value": val,
                "unit": rule.unit,
                "status": status,
                "acceptable_limit": rule.dw_acceptable_text,
                "permissible_limit": rule.dw_permissible_text,
                "within_acceptable": within_acc,
                "within_permissible": within_perm,
                "explanation": expl,
                "reference_standard": ref,
            })

        if exceeded:
            overall = "Exceeds configured criteria"
        elif assessed < self.MIN_ASSESSED_FOR_SUFFICIENCY:
            overall = "Insufficient data"
            warnings.append(f"Only {assessed} drinking-water parameters measured; insufficient to declare compliance.")
        else:
            overall = "Meets configured criteria"
            if missing > 0:
                warnings.append(f"{missing} applicable drinking-water parameters are unmeasured; passing available parameters does not guarantee potability.")

        total_app = len(applicable)
        return {
            "category": "drinking_water",
            "category_label": WATER_USE_CATEGORIES["drinking_water"]["label"],
            "assessment_status": overall,
            "parameters_assessed": assessed,
            "applicable_parameters_total": total_app,
            "missing_measurements": missing,
            "unconfigured_criteria": unconfigured,
            "coverage_pct": round((assessed / total_app * 100.0), 2) if total_app else 0.0,
            "exceeded_parameters": exceeded,
            "parameter_evaluations": evals,
            "triggered_rules": rules_fired,
            "limitations_and_warnings": warnings,
        }

    def _evaluate_irrigation_basis(
        self,
        measurements: Dict[str, Optional[float]],
        std_refs: Dict[str, str],
        *,
        category: str,
        rule_prefix: str,
        outcome_label: str,
        is_domestic_proxy: bool = False,
    ) -> Dict[str, Any]:
        applicable = [r for r in VERIFIED_CRITERIA_RULES if r.irr_max is not None or r.irr_min is not None]
        evals: List[Dict[str, Any]] = []
        rules_fired: List[Dict[str, Any]] = []
        exceeded: List[str] = []
        assessed = 0
        missing = 0
        unconfigured = 0
        warnings: List[str] = (
            [
                "Project-configured domestic proxy: uses Irrigation_Limit_or_Guidance as a proxy criterion; NOT an official government domestic-use or household-water standard.",
                "DRAFT FOR TECHNICAL/REGULATORY REVIEW — NOT CERTIFIED; do not use as sole basis for public-health or regulatory pass/fail decisions.",
            ]
            if is_domestic_proxy
            else [
                "Irrigation guidance depends on crop tolerance, soil drainage, and irrigation method (surface vs. sprinkler/drip)."
            ]
        )

        for rule in applicable:
            val = measurements.get(rule.dataset_column)
            base_ref = std_refs.get(rule.csv_parameter, "FAO Paper 29 Rev. 1 / CPCB Class E")
            ref = f"{base_ref} [Project-configured irrigation proxy]" if is_domestic_proxy else base_ref
            if val is None:
                missing += 1
                evals.append({
                    "parameter_column": rule.dataset_column,
                    "standard_parameter": rule.csv_parameter,
                    "measured_value": None,
                    "unit": rule.unit,
                    "status": "Missing measurement",
                    "acceptable_limit": rule.irr_text,
                    "permissible_limit": None,
                    "within_acceptable": None,
                    "within_permissible": None,
                    "explanation": "Measurement missing in dataset; not imputed.",
                    "reference_standard": ref,
                })
                continue

            if rule.dataset_column == "Arsenic (mg/L)" and val == 0.0:
                unconfigured += 1
                evals.append(
                    self._build_unverified_arsenic_zero_eval(rule, val, ref, rule.irr_text, None)
                )
                arsenic_warn = (
                    "Arsenic is recorded as 0 mg/L; because detection limits and agency zero-encoding "
                    "conventions are unverified in the dataset, it is not treated as confirmed compliance."
                )
                if arsenic_warn not in warnings:
                    warnings.append(arsenic_warn)
                continue

            assessed += 1
            failed = False
            if rule.irr_min is not None and val < rule.irr_min:
                failed = True
            if rule.irr_max is not None and val > rule.irr_max:
                failed = True

            basis_noun = "project-configured domestic proxy (irrigation guidance)" if is_domestic_proxy else "irrigation guidance"
            if failed:
                exceeded.append(rule.csv_parameter)
                status = "Exceeds configured criteria"
                expl = f"Measured {val} {rule.unit} exceeds {basis_noun} ({rule.irr_text})."
                rules_fired.append({
                    "rule_id": f"{rule_prefix}-{rule.csv_parameter.upper().replace(' ', '_')}",
                    "category": category,
                    "parameter": rule.csv_parameter,
                    "outcome": outcome_label,
                    "explanation": expl,
                })
            else:
                status = "Meets configured criteria"
                expl = f"Measured {val} {rule.unit} is within {basis_noun} ({rule.irr_text})."

            evals.append({
                "parameter_column": rule.dataset_column,
                "standard_parameter": rule.csv_parameter,
                "measured_value": val,
                "unit": rule.unit,
                "status": status,
                "acceptable_limit": rule.irr_text,
                "permissible_limit": None,
                "within_acceptable": not failed,
                "within_permissible": not failed,
                "explanation": expl,
                "reference_standard": ref,
            })

        if exceeded:
            overall = "Exceeds configured criteria"
        elif assessed < 2:
            overall = "Insufficient data"
            warnings.append(f"Only {assessed} relevant parameters measured; insufficient for classification.")
        else:
            overall = "Meets configured criteria"

        total_app = len(applicable)
        return {
            "category": category,
            "category_label": WATER_USE_CATEGORIES[category]["label"],
            "assessment_status": overall,
            "parameters_assessed": assessed,
            "applicable_parameters_total": total_app,
            "missing_measurements": missing,
            "unconfigured_criteria": unconfigured,
            "coverage_pct": round((assessed / total_app * 100.0), 2) if total_app else 0.0,
            "exceeded_parameters": exceeded,
            "parameter_evaluations": evals,
            "triggered_rules": rules_fired,
            "limitations_and_warnings": warnings,
        }

    def _evaluate_domestic(
        self,
        measurements: Optional[Dict[str, Optional[float]]] = None,
        std_refs: Optional[Dict[str, str]] = None,
        pur_df: Any = None,
    ) -> Dict[str, Any]:
        proxy_active = False
        if pur_df is not None and "Domestic_Use_Criteria_Source" in pur_df.columns:
            src_series = pur_df["Domestic_Use_Criteria_Source"].astype(str).str.lower()
            proxy_active = bool(src_series.str.contains("irrigation_limit_or_guidance|proxy", na=False).any())

        if proxy_active and measurements is not None:
            return self._evaluate_irrigation_basis(
                measurements,
                std_refs or {},
                category="domestic_non_drinking",
                rule_prefix="FC-DOM",
                outcome_label="exceeds_domestic_proxy_limit",
                is_domestic_proxy=True,
            )

        return {
            "category": "domestic_non_drinking",
            "category_label": WATER_USE_CATEGORIES["domestic_non_drinking"]["label"],
            "assessment_status": "Criteria not configured",
            "parameters_assessed": 0,
            "applicable_parameters_total": 0,
            "missing_measurements": 0,
            "unconfigured_criteria": 90,
            "coverage_pct": 0.0,
            "exceeded_parameters": [],
            "parameter_evaluations": [],
            "triggered_rules": [{
                "rule_id": "FC-DOM-UNCONFIGURED",
                "category": "domestic_non_drinking",
                "outcome": "criteria_not_configured",
                "explanation": "No validated universal numerical household-water threshold is established in the supplied CSV for bathing, laundry, or cleaning.",
            }],
            "limitations_and_warnings": [
                "Criteria not configured. Do not substitute drinking-water or outdoor-bathing limits for domestic non-drinking use."
            ],
        }

    def _evaluate_irrigation(self, measurements: Dict[str, Optional[float]], std_refs: Dict[str, str]) -> Dict[str, Any]:
        return self._evaluate_irrigation_basis(
            measurements,
            std_refs,
            category="agricultural_irrigation",
            rule_prefix="FC-IRR",
            outcome_label="exceeds_irrigation_limit",
            is_domestic_proxy=False,
        )

    def _evaluate_aquatic_life(self, measurements: Dict[str, Optional[float]], std_refs: Dict[str, str]) -> Dict[str, Any]:
        applicable = [r for r in VERIFIED_CRITERIA_RULES if r.aq_min is not None or r.aq_max is not None]
        evals: List[Dict[str, Any]] = []
        rules_fired: List[Dict[str, Any]] = []
        exceeded: List[str] = []
        assessed = 0
        missing = 0
        warnings: List[str] = [
            "CPCB Class D (propagation of wildlife & fisheries) configures numeric limits for only a small parameter subset (DO, pH, free ammonia)."
        ]

        ph_val = measurements.get("Potential of Hydrogen (pH)")
        temp_val = measurements.get("Temperature (oC)")

        for rule in applicable:
            val = measurements.get(rule.dataset_column)
            ref = std_refs.get(rule.csv_parameter, "CPCB Class D")
            if val is None:
                missing += 1
                evals.append({
                    "parameter_column": rule.dataset_column,
                    "standard_parameter": rule.csv_parameter,
                    "measured_value": None,
                    "unit": rule.unit,
                    "status": "Missing measurement",
                    "acceptable_limit": rule.aq_text,
                    "permissible_limit": None,
                    "within_acceptable": None,
                    "within_permissible": None,
                    "explanation": "Measurement missing in dataset; not imputed.",
                    "reference_standard": ref,
                })
                continue

            if rule.aq_requires_speciation:
                if ph_val is None:
                    missing += 1
                    evals.append({
                        "parameter_column": rule.dataset_column,
                        "standard_parameter": rule.csv_parameter,
                        "measured_value": val,
                        "unit": rule.unit,
                        "status": "Missing measurement",
                        "acceptable_limit": rule.aq_text,
                        "permissible_limit": None,
                        "within_acceptable": None,
                        "within_permissible": None,
                        "explanation": "Total ammonia-N present, but pH is missing; cannot speciate free ammonia (never compare total ammonia-N directly with 1.2 mg/L).",
                        "reference_standard": ref,
                    })
                    continue
                free_nh3, used_def_t = compute_free_ammonia_mg_n(val, ph_val, temp_val)
                assessed += 1
                failed = free_nh3 > rule.aq_max
                t_note = "assuming 25°C (Temperature missing)" if used_def_t else f"at {temp_val}°C"
                if failed:
                    exceeded.append("Free Ammonia (as N)")
                    status = "Exceeds configured criteria"
                    expl = f"Speciated free ammonia = {free_nh3:.4f} mg/L ({t_note}, pH={ph_val}) exceeds CPCB Class D ≤ 1.2 mg/L."
                    rules_fired.append({
                        "rule_id": "FC-AQ-FREE_AMMONIA",
                        "category": "aquatic_life",
                        "parameter": "Free Ammonia (as N)",
                        "outcome": "exceeds_cpcb_class_d",
                        "explanation": expl,
                    })
                else:
                    status = "Meets configured criteria"
                    expl = f"Speciated free ammonia = {free_nh3:.4f} mg/L ({t_note}, pH={ph_val}) meets CPCB Class D ≤ 1.2 mg/L."
                evals.append({
                    "parameter_column": rule.dataset_column,
                    "standard_parameter": rule.csv_parameter,
                    "measured_value": round(free_nh3, 4),
                    "unit": "mg/L free NH3-N (speciated)",
                    "status": status,
                    "acceptable_limit": rule.aq_text,
                    "permissible_limit": None,
                    "within_acceptable": not failed,
                    "within_permissible": not failed,
                    "explanation": expl,
                    "reference_standard": ref,
                })
                continue

            assessed += 1
            failed = False
            if rule.aq_min is not None and val < rule.aq_min:
                failed = True
            if rule.aq_max is not None and val > rule.aq_max:
                failed = True

            if failed:
                exceeded.append(rule.csv_parameter)
                status = "Exceeds configured criteria"
                expl = f"Measured {val} {rule.unit} violates CPCB Class D ({rule.aq_text})."
                rules_fired.append({
                    "rule_id": f"FC-AQ-{rule.csv_parameter.upper().replace(' ', '_')}",
                    "category": "aquatic_life",
                    "parameter": rule.csv_parameter,
                    "outcome": "exceeds_cpcb_class_d",
                    "explanation": expl,
                })
            else:
                status = "Meets configured criteria"
                expl = f"Measured {val} {rule.unit} meets CPCB Class D ({rule.aq_text})."

            evals.append({
                "parameter_column": rule.dataset_column,
                "standard_parameter": rule.csv_parameter,
                "measured_value": val,
                "unit": rule.unit,
                "status": status,
                "acceptable_limit": rule.aq_text,
                "permissible_limit": None,
                "within_acceptable": not failed,
                "within_permissible": not failed,
                "explanation": expl,
                "reference_standard": ref,
            })

        if exceeded:
            overall = "Exceeds configured criteria"
        elif assessed < 2:
            overall = "Insufficient data"
            warnings.append("Fewer than 2 aquatic-life parameters measured (e.g., Dissolved Oxygen is typically unmeasured for groundwater).")
        else:
            overall = "Meets configured criteria"

        total_app = len(applicable)
        return {
            "category": "aquatic_life",
            "category_label": WATER_USE_CATEGORIES["aquatic_life"]["label"],
            "assessment_status": overall,
            "parameters_assessed": assessed,
            "applicable_parameters_total": total_app,
            "missing_measurements": missing,
            "unconfigured_criteria": 0,
            "coverage_pct": round((assessed / total_app * 100.0), 2) if total_app else 0.0,
            "exceeded_parameters": exceeded,
            "parameter_evaluations": evals,
            "triggered_rules": rules_fired,
            "limitations_and_warnings": warnings,
        }

    CRITICAL_HEALTH_PARAMETERS = {
        "Total Coliform",
        "Thermotolerant (Faecal) Coliform",
        "Arsenic",
        "Fluoride",
        "Nitrate",
        "Lead",
        "Cadmium",
        "Chromium",
        "Uranium",
        "Iron",
    }

    def _compute_purity_and_score(
        self,
        categories: Dict[str, Dict[str, Any]],
        measurements: Dict[str, Optional[float]],
        pur_roles: Dict[str, str],
        basis_category: str = "drinking_water",
    ) -> Dict[str, Any]:
        """Compute two distinct measures: (A) criteria-pass % and (B) severity-weighted 0-100 score."""
        cat = categories.get(basis_category) or categories.get("drinking_water")
        if cat is None:
            return {
                "score_status": "Insufficient Data",
                "basis_category": basis_category,
                "water_quality_score": None,
                "purity_pct": None,
                "impurity_pct": None,
                "criteria_passed_pct": None,
                "passed_count": 0,
                "failed_count": 0,
                "unassessed_count": 0,
                "assessed_count": 0,
                "critical_exceedance_capped": False,
                "scoring_method_note": "Severity-weighted screening score (0-100); not an official government Water Quality Index.",
                "criteria_pass_note": "Percentage of applicable criteria satisfied (excluding missing and unconfigured criteria); not an actual chemical purity measurement.",
            }

        evals = cat.get("parameter_evaluations", [])
        passed_count = sum(1 for e in evals if e.get("status") == "Meets configured criteria")
        failed_count = sum(1 for e in evals if e.get("status") == "Exceeds configured criteria")
        unassessed_count = sum(
            1 for e in evals if e.get("status") not in {"Meets configured criteria", "Exceeds configured criteria"}
        )
        assessed_count = passed_count + failed_count
        criteria_passed_pct = round((passed_count / assessed_count) * 100.0, 1) if assessed_count > 0 else None

        if assessed_count < self.MIN_ASSESSED_FOR_SUFFICIENCY:
            return {
                "score_status": "Insufficient Data",
                "basis_category": basis_category,
                "water_quality_score": None,
                "purity_pct": None,
                "impurity_pct": None,
                "criteria_passed_pct": criteria_passed_pct,
                "passed_count": passed_count,
                "failed_count": failed_count,
                "unassessed_count": unassessed_count,
                "assessed_count": assessed_count,
                "critical_exceedance_capped": False,
                "scoring_method_note": "Insufficient assessed parameters (minimum 3 required) to compute a reliable 0-100 score.",
                "criteria_pass_note": "Percentage of applicable criteria satisfied (excluding missing and unconfigured criteria); not an actual chemical purity measurement.",
            }

        weighted_sum = 0.0
        total_weight = 0.0
        critical_failed = False

        for ev in evals:
            st = ev.get("status")
            if st not in {"Meets configured criteria", "Exceeds configured criteria"}:
                continue
            std_param = ev.get("standard_parameter", "")
            role = pur_roles.get(std_param, "").lower()
            is_critical = std_param in self.CRITICAL_HEALTH_PARAMETERS or any(
                kw in role for kw in ("microbiolog", "toxic", "heavy metal", "radioactive")
            )
            weight = 3.0 if is_critical else (1.5 if any(kw in role for kw in ("salinity", "organic", "nutrient", "major")) else 1.0)
            rule = next((r for r in VERIFIED_CRITERIA_RULES if r.csv_parameter == std_param), None)
            val = ev.get("measured_value")

            sub_score = 100.0
            if st == "Meets configured criteria":
                if (
                    basis_category == "drinking_water"
                    and rule is not None
                    and val is not None
                    and ev.get("within_acceptable") is False
                    and rule.dw_acceptable_max is not None
                    and rule.dw_permissible_max is not None
                    and rule.dw_permissible_max > rule.dw_acceptable_max
                ):
                    frac = (float(val) - rule.dw_acceptable_max) / (rule.dw_permissible_max - rule.dw_acceptable_max)
                    sub_score = max(60.0, 80.0 - 20.0 * min(1.0, max(0.0, frac)))
                else:
                    sub_score = 100.0
            else:
                if is_critical:
                    critical_failed = True
                ratio = 1.0
                if rule is not None and val is not None:
                    f_val = float(val)
                    if basis_category == "drinking_water":
                        if rule.dw_permissible_max is not None and f_val > rule.dw_permissible_max:
                            denom = rule.dw_permissible_max if rule.dw_permissible_max > 0 else 1.0
                            ratio = (f_val - rule.dw_permissible_max) / denom
                        elif rule.dw_min is not None and f_val < rule.dw_min:
                            ratio = (rule.dw_min - f_val) / max(rule.dw_min, 1e-9)
                    elif basis_category == "agricultural_irrigation":
                        if rule.irr_max is not None and f_val > rule.irr_max:
                            ratio = (f_val - rule.irr_max) / max(rule.irr_max, 1e-9)
                        elif rule.irr_min is not None and f_val < rule.irr_min:
                            ratio = (rule.irr_min - f_val) / max(rule.irr_min, 1e-9)
                    elif basis_category == "aquatic_life":
                        if rule.aq_max is not None and f_val > rule.aq_max:
                            ratio = (f_val - rule.aq_max) / max(rule.aq_max, 1e-9)
                        elif rule.aq_min is not None and f_val < rule.aq_min:
                            ratio = (rule.aq_min - f_val) / max(rule.aq_min, 1e-9)
                sub_score = max(0.0, 50.0 * math.exp(-0.8 * max(0.0, ratio)))

            weighted_sum += weight * sub_score
            total_weight += weight

        raw_score = (weighted_sum / total_weight) if total_weight > 0 else 0.0
        capped = False
        if critical_failed and raw_score > 49.0:
            raw_score = 49.0
            capped = True

        score = round(min(100.0, max(0.0, raw_score)), 1)
        impurity = round(100.0 - score, 1)

        return {
            "score_status": "Computed",
            "basis_category": basis_category,
            "water_quality_score": score,
            "purity_pct": score,
            "impurity_pct": impurity,
            "criteria_passed_pct": criteria_passed_pct,
            "passed_count": passed_count,
            "failed_count": failed_count,
            "unassessed_count": unassessed_count,
            "assessed_count": assessed_count,
            "critical_exceedance_capped": capped,
            "scoring_method_note": (
                "Severity-weighted screening score (0-100) derived from configured standards and parameter roles; "
                "critical health/microbiological exceedances cap the score at 49.0. Not an official government WQI."
            ),
            "criteria_pass_note": "Percentage of applicable criteria satisfied (excluding missing and unconfigured criteria); not an actual chemical purity measurement.",
        }

    def assess(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
        category_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        rec = self._get_target_record(source_id=source_id, observation_id=observation_id)
        measurements = rec["measurements"]

        pur_snap = self.data_manager._require_pur()
        std_refs = {
            str(r["Parameter"]): str(r["Reference_Standard"])
            for _, r in pur_snap.dataframe.iterrows()
        }
        pur_roles = {
            str(r["Parameter"]): str(r["Parameter_Role"])
            for _, r in pur_snap.dataframe.iterrows()
        }

        all_cats = {
            "drinking_water": self._evaluate_drinking,
            "domestic_non_drinking": lambda m, s: self._evaluate_domestic(m, s, pur_snap.dataframe),
            "agricultural_irrigation": self._evaluate_irrigation,
            "aquatic_life": self._evaluate_aquatic_life,
        }

        if category_filter:
            if category_filter not in all_cats:
                raise ValueError(f"Unknown water-use category '{category_filter}'.")
            selected = {category_filter: all_cats[category_filter](measurements, std_refs)}
            basis = category_filter
        else:
            selected = {k: fn(measurements, std_refs) for k, fn in all_cats.items()}
            basis = "drinking_water"

        purity_and_impurity = self._compute_purity_and_score(
            selected,
            measurements,
            pur_roles,
            basis_category=basis,
        )

        reg_status = None
        if "Regulatory_Use_Status" in pur_snap.dataframe.columns:
            reg_vals = [str(v).strip() for v in pur_snap.dataframe["Regulatory_Use_Status"].dropna().tolist() if str(v).strip()]
            if reg_vals:
                reg_status = reg_vals[0]

        dom_proxy = None
        if "Domestic_Use_Criteria_Source" in pur_snap.dataframe.columns:
            dom_vals = [str(v).strip() for v in pur_snap.dataframe["Domestic_Use_Criteria_Source"].dropna().tolist() if str(v).strip()]
            if dom_vals:
                dom_proxy = dom_vals[0]

        return {
            "source_id": rec["source_id"],
            "observation_id": rec["row_index"],
            "station": rec.get("station"),
            "district": rec.get("district"),
            "water_type": rec.get("water_type"),
            "source_agency": rec.get("source_agency"),
            "sampling_date_available": False,
            "purity_and_impurity": purity_and_impurity,
            "categories": selected,
            "regulatory_use_status": reg_status,
            "domestic_proxy_disclaimer": dom_proxy,
            "disclaimer": "Assessment reflects automated screening against verified reference thresholds in the supplied dataset; it does not constitute laboratory certification or guaranteed potability.",
        }

    def build_map_sources_payload(self) -> Dict[str, Any]:
        """Build and cache bulk map-ready source records with all 4 category statuses."""
        status = self.data_manager.get_data_status()
        cache_key = f"map_sources_gen_{status['cache_generation']}"
        with self.data_manager._lock:
            if cache_key in self.data_manager._query_cache:
                return self.data_manager._query_cache[cache_key]

        snap = self.data_manager._require_wq()
        df = snap.dataframe
        pur_snap = self.data_manager._require_pur()
        std_refs = {
            str(r["Parameter"]): str(r["Reference_Standard"])
            for _, r in pur_snap.dataframe.iterrows()
        }

        grouped = df.groupby("_source_id", sort=False)
        items: List[Dict[str, Any]] = []
        excluded_invalid_coords = 0
        coord_pairs = set()

        for sid, grp in grouped:
            first = grp.iloc[0]
            if not bool(first["_coord_valid"]):
                excluded_invalid_coords += 1
                continue

            lat = float(first["Latitude"])
            lon = float(first["Longitude"])
            coord_pairs.add((round(lat, 5), round(lon, 5)))

            rec_dict = self.data_manager._row_to_record_dict(first, snap.parameter_columns)
            m = rec_dict["measurements"]
            dw_status = self._evaluate_drinking(m, std_refs)["assessment_status"]
            dom_status = self._evaluate_domestic(m, std_refs, pur_snap.dataframe)["assessment_status"]
            irr_status = self._evaluate_irrigation(m, std_refs)["assessment_status"]
            aq_status = self._evaluate_aquatic_life(m, std_refs)["assessment_status"]

            items.append({
                "source_id": str(sid),
                "station": str(first["Station"]).strip(),
                "district": str(first["District"]).strip(),
                "water_type": str(first["Water_Type"]).strip(),
                "source_agency": str(first["Source_Agency"]).strip(),
                "latitude": lat,
                "longitude": lon,
                "observation_count": int(len(grp)),
                "measured_parameters_count": int(grp["_measured_param_count"].max()),
                "category_statuses": {
                    "drinking_water": dw_status,
                    "domestic_non_drinking": dom_status,
                    "agricultural_irrigation": irr_status,
                    "aquatic_life": aq_status,
                },
            })

        payload = {
            "dataset_version": snap.version,
            "cache_generation": status["cache_generation"],
            "last_sync_at": status["last_sync_at"],
            "total_observations": int(len(df)),
            "unique_station_names": int(df["Station"].astype(str).str.strip().nunique()),
            "unique_composite_sources": int(df["_source_id"].nunique()),
            "unique_coordinate_pairs": len(coord_pairs),
            "excluded_invalid_coordinates_count": excluded_invalid_coords,
            "map_sources_count": len(items),
            "items": items,
        }
        with self.data_manager._lock:
            self.data_manager._query_cache[cache_key] = payload
        return payload
