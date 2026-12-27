"""Centralized Data Integration Layer for all eight AI algorithms."""

from typing import Any, Dict, List, Optional

from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.assessment.standards_registry import VERIFIED_CRITERIA_RULES
from app.services.data_manager import CentralDataManager
from app.utils.validators import extract_unit_from_column

_RULES_BY_COLUMN = {r.dataset_column: r for r in VERIFIED_CRITERIA_RULES}


class AIDataIntegrationService:
    """Provides consistent, dataset-backed source measurements and purification standards to all AI algorithms."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def build_source_context(
        self,
        source_id: Optional[str] = None,
        observation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        engine = WaterQualityAssessmentEngine(self.data_manager)
        target_rec = engine._get_target_record(source_id=source_id, observation_id=observation_id)
        sid = target_rec["source_id"]
        measurements: Dict[str, Optional[float]] = target_rec["measurements"]

        available_measurements: Dict[str, float] = {
            k: float(v) for k, v in measurements.items() if v is not None
        }
        missing_parameters: List[str] = [k for k, v in measurements.items() if v is None]

        # Map available measurements to purification reference metadata
        pur_snap = self.data_manager._require_pur()
        pur_by_param = {
            str(r["Parameter"]).strip().lower(): r
            for r in pur_snap.dataframe.to_dict(orient="records")
        }

        mapped_parameters: List[Dict[str, Any]] = []
        unconfigured_parameters: List[str] = []
        for col, val in available_measurements.items():
            rule = _RULES_BY_COLUMN.get(col)
            pur_row = pur_by_param.get(rule.csv_parameter.lower()) if rule else None
            unit = extract_unit_from_column(col) or (rule.unit if rule else None)
            if rule is None:
                unconfigured_parameters.append(col)
            mapped_parameters.append({
                "dataset_column": col,
                "measured_value": val,
                "unit": unit,
                "has_configured_standard": rule is not None,
                "standard_parameter": rule.csv_parameter if rule else None,
                "parameter_role": str(pur_row["Parameter_Role"]) if pur_row else None,
            })

        status_info = self.data_manager.get_data_status()
        wq_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "water_quality"), 1)
        pur_ver = next((d["version"] for d in status_info["datasets"] if d["dataset_key"] == "purification_knowledge"), 1)

        return {
            "source_id": sid,
            "observation_id": target_rec["row_index"],
            "station": target_rec.get("station"),
            "district": target_rec.get("district"),
            "water_type": target_rec.get("water_type"),
            "source_agency": target_rec.get("source_agency"),
            "water_quality_dataset_version": wq_ver,
            "purification_dataset_version": pur_ver,
            "available_measurements": available_measurements,
            "missing_parameters": missing_parameters,
            "unconfigured_parameters": unconfigured_parameters,
            "mapped_parameters": mapped_parameters,
        }
