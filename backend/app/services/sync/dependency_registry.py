"""Dependency registry mapping dataset changes and fields to affected application components."""

from typing import Any, Dict, List, Set

# Fields in water_quality that represent metadata only (do NOT trigger ML model retraining flags)
WQ_METADATA_ONLY_FIELDS: Set[str] = {
    "State",
    "Station",
    "River",
    "Local River",
    "Tehsil",
    "Block",
    "Village",
    "Source_Agency",
    "Sampling_Date",
}

WQ_SPATIAL_FIELDS: Set[str] = {"District", "District LGD Code", "Latitude", "Longitude", "Water_Type", "Source_Agency", "Station"}

DEPENDENCY_REGISTRY: Dict[str, Dict[str, Any]] = {
    "water_quality": {
        "dataset_label": "Karnataka Water Quality Dataset",
        "components": [
            {
                "id": "assessments",
                "label": "Water-Use Assessments",
                "mode": "immediate",
                "order": 1,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "assessment_updated",
            },
            {
                "id": "ai_forward_chaining",
                "label": "Rule Engine: Forward Chaining",
                "mode": "immediate",
                "order": 2,
                "critical": True,
                "component_type": "rule_engine",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "assessment_updated",
            },
            {
                "id": "alternative_rankings",
                "label": "Alternative-Source Rankings",
                "mode": "immediate",
                "order": 3,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality"],
                "sse_event": "alternatives_updated",
            },
            {
                "id": "map_markers",
                "label": "Karnataka Map Markers & Source Inspection",
                "mode": "immediate",
                "order": 4,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality"],
                "sse_event": "map_updated",
            },
            {
                "id": "analytics_eda",
                "label": "Dashboard & EDA Statistics",
                "mode": "immediate",
                "order": 5,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "purification_recommendations",
                "label": "Purification Recommendations",
                "mode": "immediate",
                "order": 6,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "analytics_pca_correlation",
                "label": "Correlation, Feature Engineering, PCA & Outliers",
                "mode": "background",
                "order": 7,
                "critical": False,
                "component_type": "analytics_exploratory",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "ai_bayesian_network",
                "label": "AI Model: Bayesian Network",
                "mode": "immediate",
                "order": 8,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "ai_case_based_reasoning",
                "label": "AI: Case-Based Reasoning",
                "mode": "immediate",
                "order": 9,
                "critical": False,
                "component_type": "reasoning_engine",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "ai_constraint_satisfaction",
                "label": "AI: Constraint Satisfaction",
                "mode": "immediate",
                "order": 10,
                "critical": False,
                "component_type": "constraint_engine",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "ai_genetic_algorithm",
                "label": "AI: Genetic Algorithm",
                "mode": "immediate",
                "order": 11,
                "critical": False,
                "component_type": "optimization_framework",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "ai_isolation_forest",
                "label": "AI Model: Isolation Forest",
                "mode": "background",
                "order": 12,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "ai_kmeans",
                "label": "AI Model: K-Means Clustering",
                "mode": "background",
                "order": 13,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "analytics_updated",
            },
            {
                "id": "ai_random_forest",
                "label": "AI Model: Random Forest",
                "mode": "controlled",
                "order": 14,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "model_training_completed",
            },
            {
                "id": "ai_xgboost",
                "label": "AI Model: XGBoost",
                "mode": "controlled",
                "order": 15,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "model_training_completed",
            },
            {
                "id": "ai_catboost",
                "label": "AI Model: CatBoost (Not Implemented)",
                "mode": "controlled",
                "order": 16,
                "critical": False,
                "component_type": "ml_model",
                "depends_on": ["water_quality"],
                "sse_event": "model_training_completed",
            },
        ],
    },
    "purification_knowledge": {
        "dataset_label": "Karnataka Purification Knowledge Dataset",
        "components": [
            {
                "id": "purification_catalog",
                "label": "Purification Knowledge Tables & Search",
                "mode": "immediate",
                "order": 1,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "assessments",
                "label": "Water-Use Assessments (Criteria Check)",
                "mode": "immediate",
                "order": 2,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "assessment_updated",
            },
            {
                "id": "ai_forward_chaining",
                "label": "Rule Engine: Forward Chaining Treatment Mappings",
                "mode": "immediate",
                "order": 3,
                "critical": True,
                "component_type": "rule_engine",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "purification_recommendations",
                "label": "Purification Recommendations",
                "mode": "immediate",
                "order": 4,
                "critical": True,
                "component_type": "operational_service",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "ai_constraint_satisfaction",
                "label": "AI: Constraint Satisfaction Options",
                "mode": "immediate",
                "order": 5,
                "critical": False,
                "component_type": "constraint_engine",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "ai_genetic_algorithm",
                "label": "AI: Genetic Algorithm Treatment Inputs",
                "mode": "immediate",
                "order": 6,
                "critical": False,
                "component_type": "optimization_framework",
                "depends_on": ["water_quality", "purification_knowledge"],
                "sse_event": "recommendations_updated",
            },
            {
                "id": "rag_knowledge_index",
                "label": "Purification Knowledge Semantic Index (RAG)",
                "mode": "immediate",
                "order": 7,
                "critical": True,
                "component_type": "knowledge_index",
                "depends_on": ["purification_knowledge"],
                "sse_event": "knowledge_index_updated",
            },
        ],
    },
}

OBSOLETE_COMPONENTS: Set[str] = {"chatbot_retrieval", "chatbot_source_context"}


def get_all_component_specs() -> Dict[str, Dict[str, Any]]:
    """Return unique canonical component specifications keyed by component id."""
    specs: Dict[str, Dict[str, Any]] = {}
    for ds_key, meta in DEPENDENCY_REGISTRY.items():
        for comp in meta["components"]:
            cid = comp["id"]
            if cid not in specs:
                specs[cid] = {**comp, "primary_dataset_type": ds_key}
            else:
                merged_deps = list(dict.fromkeys([*specs[cid].get("depends_on", []), *comp.get("depends_on", [])]))
                specs[cid]["depends_on"] = merged_deps
                specs[cid]["critical"] = bool(specs[cid].get("critical")) or bool(comp.get("critical"))
    return specs


def resolve_affected_components(
    dataset_type: str,
    operation: str,
    affected_fields: List[str],
    dynamic_column_meta: Dict[str, Any] | None = None,
) -> List[Dict[str, Any]]:
    """Return ordered list of affected components for a validated dataset change.

    Avoids unnecessary recomputation/retraining for unrelated metadata edits or
    dynamic columns flagged unsuitable for assessment/analytics.
    """
    if dataset_type not in DEPENDENCY_REGISTRY:
        return []

    all_components = DEPENDENCY_REGISTRY[dataset_type]["components"]
    if dataset_type == "purification_knowledge":
        if operation == "add_column" and dynamic_column_meta and not dynamic_column_meta.get("suitable_for_assessment"):
            return [c for c in all_components if c["id"] in {"purification_catalog", "rag_knowledge_index"}]
        return sorted(all_components, key=lambda c: c["order"])

    # Water quality selective dependency filtering
    if operation == "add_column" and dynamic_column_meta:
        suit_assess = bool(dynamic_column_meta.get("suitable_for_assessment"))
        suit_analytics = bool(dynamic_column_meta.get("suitable_for_analytics"))
        if not suit_assess and not suit_analytics:
            return [
                c for c in all_components
                if c["id"] in {"map_markers", "analytics_eda"}
            ]

    if operation in ("edit_record", "batch_edit") and affected_fields:
        field_set = set(affected_fields)
        is_metadata_only = field_set.issubset(WQ_METADATA_ONLY_FIELDS)
        if is_metadata_only:
            # Metadata-only edits do NOT invalidate ML models or PCA
            skip = {
                "analytics_pca_correlation",
                "ai_kmeans",
                "ai_isolation_forest",
                "ai_random_forest",
                "ai_xgboost",
                "ai_catboost",
            }
            return sorted([c for c in all_components if c["id"] not in skip], key=lambda c: c["order"])

    return sorted(all_components, key=lambda c: c["order"])
