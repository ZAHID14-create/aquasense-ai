"""Public-friendly analytics summaries: Data Availability, Water Quality Concerns, and Key Insights."""

from typing import Any, Dict, List
import pandas as pd

from app.services.analytics.eda_service import EDAService
from app.services.analytics.schema_service import SchemaDiscoveryService
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.assessment.standards_registry import WATER_USE_CATEGORIES
from app.services.data_manager import CentralDataManager
from app.utils.validators import format_parameter_display_name


class PublicAnalyticsInsightsService:
    """Computes human-friendly data availability, standards-based concerns, and plain-language insights."""

    def __init__(self, data_manager: CentralDataManager) -> None:
        self.data_manager = data_manager

    def get_data_availability(self) -> Dict[str, Any]:
        """Return valid/missing counts and percentages for every dynamic measured water-quality parameter."""
        status = self.data_manager.get_data_status()
        cache_key = f"public_availability_gen_{status['cache_generation']}"
        with self.data_manager._lock:
            if cache_key in self.data_manager._query_cache:
                return self.data_manager._query_cache[cache_key]

        schema = SchemaDiscoveryService(self.data_manager).discover_schema()
        stats_res = EDAService(self.data_manager).get_parameter_statistics()
        stats_map = {p["parameter"]: p for p in stats_res["parameters"]}
        total_obs = int(schema["total_observations"])

        items: List[Dict[str, Any]] = []
        for col_meta in schema["columns"]:
            if col_meta["role"] != "numeric_parameter":
                continue
            col_name = col_meta["column"]
            st = stats_map.get(col_name, {})
            valid_cnt = int(col_meta["valid_count"])
            miss_cnt = int(col_meta["missing_count"])
            avail_pct = float(col_meta["valid_pct"])
            miss_pct = float(col_meta["missing_pct"])
            items.append({
                "parameter": col_name,
                "display_name": col_meta.get("display_name") or format_parameter_display_name(col_name),
                "unit": col_meta.get("unit"),
                "total_observations": total_obs,
                "available_count": valid_cnt,
                "missing_count": miss_cnt,
                "availability_pct": avail_pct,
                "missing_pct": miss_pct,
                "zero_count": int(col_meta.get("zero_count", 0)),
                "has_configured_standard": bool(col_meta.get("has_configured_standard")),
                "extreme_skew": bool(st.get("extreme_skew", False)),
                "data_quality_note": st.get("data_quality_note"),
            })

        items.sort(key=lambda x: (-x["available_count"], x["display_name"].lower()))

        payload = {
            "dataset_version": schema["dataset_version"],
            "total_observations": total_obs,
            "total_parameters": len(items),
            "explanation": (
                "Not every monitoring station has measurements for every water-quality parameter. "
                "Missing measurements mean that the parameter was not recorded or is unavailable in the dataset."
            ),
            "items": items,
        }
        with self.data_manager._lock:
            self.data_manager._query_cache[cache_key] = payload
        return payload

    def get_water_quality_concerns(self, category: str = "drinking_water") -> Dict[str, Any]:
        """Aggregate parameter-level exceedance frequencies across all observations using the assessment engine."""
        if category not in WATER_USE_CATEGORIES:
            raise ValueError(f"Unknown water-use category '{category}'.")

        status = self.data_manager.get_data_status()
        cache_key = f"public_concerns_gen_{status['cache_generation']}_{category}"
        with self.data_manager._lock:
            if cache_key in self.data_manager._query_cache:
                return self.data_manager._query_cache[cache_key]

        snap = self.data_manager._require_wq()
        df = snap.dataframe
        n_rows = int(len(df))
        pur_snap = self.data_manager._require_pur()
        pur_df = pur_snap.dataframe
        std_refs = {
            str(r["Parameter"]): str(r["Reference_Standard"])
            for _, r in pur_df.iterrows()
        }

        reg_status = None
        if "Regulatory_Use_Status" in pur_df.columns:
            reg_vals = [str(v).strip() for v in pur_df["Regulatory_Use_Status"].dropna().tolist() if str(v).strip()]
            if reg_vals:
                reg_status = reg_vals[0]
        dom_proxy = None
        if "Domestic_Use_Criteria_Source" in pur_df.columns:
            dom_vals = [str(v).strip() for v in pur_df["Domestic_Use_Criteria_Source"].dropna().tolist() if str(v).strip()]
            if dom_vals:
                dom_proxy = dom_vals[0]

        engine = WaterQualityAssessmentEngine(self.data_manager)
        eval_fn = {
            "drinking_water": lambda m: engine._evaluate_drinking(m, std_refs),
            "domestic_non_drinking": lambda m: engine._evaluate_domestic(m, std_refs, pur_df),
            "agricultural_irrigation": lambda m: engine._evaluate_irrigation(m, std_refs),
            "aquatic_life": lambda m: engine._evaluate_aquatic_life(m, std_refs),
        }[category]

        tallies: Dict[str, Dict[str, Any]] = {}

        for _, row in df.iterrows():
            m = self.data_manager._row_to_record_dict(row, snap.parameter_columns)["measurements"]
            cat_res = eval_fn(m)
            for ev in cat_res.get("parameter_evaluations", []):
                col_name = str(ev["parameter_column"])
                std_param = str(ev["standard_parameter"])
                key = f"{col_name}|{std_param}"
                if key not in tallies:
                    limit_parts = []
                    if ev.get("acceptable_limit"):
                        limit_parts.append(str(ev["acceptable_limit"]))
                    if ev.get("permissible_limit") and ev.get("permissible_limit") != ev.get("acceptable_limit"):
                        limit_parts.append(f"Permissible: {ev['permissible_limit']}")
                    ref_std = str(ev.get("reference_standard") or WATER_USE_CATEGORIES[category]["reference"])
                    prov_str = f"{ref_std}"
                    if limit_parts:
                        prov_str = f"{', '.join(limit_parts)} — {ref_std}"
                    tallies[key] = {
                        "parameter_column": col_name,
                        "parameter": std_param,
                        "display_name": format_parameter_display_name(col_name),
                        "unit": ev.get("unit"),
                        "total_observations": n_rows,
                        "assessed_count": 0,
                        "exceeded_count": 0,
                        "meeting_count": 0,
                        "insufficient_data_count": 0,
                        "unconfigured_count": 0,
                        "criteria_provenance": prov_str,
                        "limit_summary": ", ".join(limit_parts) if limit_parts else WATER_USE_CATEGORIES[category]["reference"],
                    }

                rec_t = tallies[key]
                st = ev.get("status")
                if st == "Exceeds configured criteria":
                    rec_t["assessed_count"] += 1
                    rec_t["exceeded_count"] += 1
                elif st == "Meets configured criteria":
                    rec_t["assessed_count"] += 1
                    rec_t["meeting_count"] += 1
                elif st == "Criteria not configured":
                    rec_t["unconfigured_count"] += 1
                    rec_t["insufficient_data_count"] += 1
                else:
                    rec_t["insufficient_data_count"] += 1

        items: List[Dict[str, Any]] = []
        for t in tallies.values():
            assessed = t["assessed_count"]
            exceeded = t["exceeded_count"]
            items.append({
                **t,
                "exceedance_pct": round((exceeded / assessed) * 100.0, 2) if assessed > 0 else 0.0,
                "assessed_pct": round((assessed / n_rows) * 100.0, 2) if n_rows > 0 else 0.0,
                "criteria_configured": not (assessed == 0 and t["unconfigured_count"] > 0),
            })

        # Rank configured concerns with actual exceedances first by count & exceedance %
        items.sort(key=lambda x: (-x["exceeded_count"], -x["exceedance_pct"], -x["assessed_count"], x["parameter"].lower()))

        payload = {
            "dataset_version": snap.version,
            "purification_dataset_version": pur_snap.version,
            "category": category,
            "category_label": WATER_USE_CATEGORIES[category]["label"],
            "category_reference": WATER_USE_CATEGORIES[category]["reference"],
            "total_observations": n_rows,
            "regulatory_use_status": reg_status,
            "domestic_proxy_disclaimer": dom_proxy if category == "domestic_non_drinking" else None,
            "note": (
                "Exceedance percentages are calculated strictly from assessed observations (exceeded / assessed), "
                "never from unmeasured rows. Missing measurements and unconfigured criteria are counted separately "
                "under Insufficient / Unassessed Data."
            ),
            "items": items,
        }
        with self.data_manager._lock:
            self.data_manager._query_cache[cache_key] = payload
        return payload

    def get_key_insights(self) -> Dict[str, Any]:
        """Generate 4-6 concise plain-language insights dynamically from the active dataset."""
        status = self.data_manager.get_data_status()
        cache_key = f"public_insights_gen_{status['cache_generation']}"
        with self.data_manager._lock:
            if cache_key in self.data_manager._query_cache:
                return self.data_manager._query_cache[cache_key]

        eda = EDAService(self.data_manager)
        dist_data = eda.get_district_distribution()
        wt_data = eda.get_water_type_distribution()
        stats_res = eda.get_parameter_statistics()
        avail_res = self.get_data_availability()
        dw_concerns = self.get_water_quality_concerns("drinking_water")

        total_obs = int(avail_res["total_observations"])
        insights: List[Dict[str, str]] = []

        # 1. Highest Monitoring Coverage
        all_31 = dist_data.get("all_31_districts", [])
        if all_31:
            top_dist = max(all_31, key=lambda d: int(d.get("observation_count", 0)))
            top_cnt = int(top_dist["observation_count"])
            desc1 = f"Observations recorded in {top_dist['district']}."
            insights.append({
                "id": "district-coverage",
                "title": "Highest Monitoring Coverage",
                "metric": f"{top_cnt:,}",
                "description": desc1,
                "tone": "info",
                "text": desc1,
            })

        # 2. Groundwater Records
        wt_map = {item["water_type"]: item for item in wt_data.get("items", [])}
        gw = wt_map.get("Groundwater")
        if gw:
            desc2 = f"Of all {total_obs:,} recorded observations."
            insights.append({
                "id": "water-type-mix",
                "title": "Groundwater Records",
                "metric": f"{gw['share_pct']}%",
                "description": desc2,
                "tone": "teal",
                "text": desc2,
            })

        # 3. Best Recorded Parameter
        avail_items = avail_res.get("items", [])
        low_cov_cnt = sum(1 for a in avail_items if a["missing_pct"] >= 90.0)
        if avail_items:
            top_param = avail_items[0]
            desc3 = f"{top_param['display_name']} measurement availability."
            insights.append({
                "id": "parameter-coverage",
                "title": "Best Recorded Parameter",
                "metric": f"{top_param['availability_pct']}%",
                "description": desc3,
                "tone": "emerald",
                "text": desc3,
            })

        # 4. Average Recorded pH
        ph_stat = next(
            (p for p in stats_res.get("parameters", []) if p["parameter"] == "Potential of Hydrogen (pH)"),
            None,
        )
        if ph_stat and ph_stat.get("status") == "available":
            desc4 = f"Across {ph_stat['valid_count']:,} available measurements."
            insights.append({
                "id": "average-ph",
                "title": "Average Recorded pH",
                "metric": f"{ph_stat['mean']}",
                "description": desc4,
                "tone": "info",
                "text": desc4,
            })

        # 5. Frequent Drinking-Water Exceedances
        assessed_concerns = [
            c for c in dw_concerns.get("items", [])
            if c.get("criteria_configured") and c["exceeded_count"] > 0 and c["assessed_count"] > 0
        ]
        if assessed_concerns:
            top_ex = assessed_concerns[0]
            desc5 = f"{top_ex['exceedance_pct']}% of {top_ex['assessed_count']:,} assessed observations exceeded configured criteria."
            insights.append({
                "id": "frequent-exceedances",
                "title": "Frequent Drinking-Water Exceedances",
                "metric": f"{top_ex['parameter']}",
                "description": desc5,
                "tone": "red",
                "text": desc5,
            })

        # 6. Data Quality (Sparse Parameters)
        if avail_items:
            desc6 = "Parameters have missing values in at least 90% of records."
            insights.append({
                "id": "data-quality-sparsity",
                "title": "Data Quality",
                "metric": f"{low_cov_cnt} / {len(avail_items)}",
                "description": desc6,
                "tone": "amber",
                "text": desc6,
            })

        payload = {
            "dataset_version": avail_res["dataset_version"],
            "total_observations": total_obs,
            "insights": insights[:6],
        }
        with self.data_manager._lock:
            self.data_manager._query_cache[cache_key] = payload
        return payload
