"""API routes for the eight selected AI algorithms and model status."""

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_data_manager, get_sqlite_store, get_sync_coordinator
from app.middleware.rate_limit import rate_limit
from app.schemas.ai import (
    AIAlgorithmResponse,
    BayesianNetworkRequest,
    CBRRequest,
    ConstraintSatisfactionRequest,
    GeneticAlgorithmRequest,
    KMeansRequest,
    SourceOrObservationRequest,
    SupervisedMLRequest,
)
from app.services.ai.bayesian_network import BayesianNetworkService
from app.services.ai.case_based_reasoning import CaseBasedReasoningService
from app.services.ai.constraint_satisfaction import ConstraintSatisfactionService
from app.services.ai.forward_chaining import ForwardChainingService
from app.services.ai.genetic_algorithm import GeneticAlgorithmService
from app.services.ai.isolation_forest import IsolationForestService
from app.services.ai.kmeans_clustering import KMeansClusteringService
from app.services.ai.ml_common import load_all_model_metadata
from app.services.ai.random_forest import RandomForestService
from app.services.ai.xgboost_pipeline import XGBoostService
from app.services.data_manager import CentralDataManager

router = APIRouter(prefix="/ai", tags=["AI Algorithms"])

SELECTED_ALGORITHMS: List[Dict[str, str]] = [
    {"id": "forward_chaining", "name": "Forward Chaining", "group": "Water-quality reasoning", "status": "operational"},
    {"id": "bayesian_network", "name": "Bayesian Network", "group": "Probabilistic and historical analysis", "status": "operational_core_parameters"},
    {"id": "case_based_reasoning", "name": "Case-Based Reasoning", "group": "Probabilistic and historical analysis", "status": "operational_spatial_cases"},
    {"id": "constraint_satisfaction", "name": "Constraint Satisfaction", "group": "Purification optimization", "status": "operational"},
    {"id": "genetic_algorithm", "name": "Genetic Algorithm", "group": "Purification optimization", "status": "requires_external_cost_efficiency_inputs"},
    {"id": "random_forest", "name": "Random Forest", "group": "Machine Learning", "status": "operational_experimental"},
    {"id": "k_means", "name": "K-Means", "group": "Machine Learning", "status": "operational_exploratory"},
    {"id": "xgboost", "name": "XGBoost", "group": "Machine Learning", "status": "operational_experimental"},
]


@router.get("/algorithms")
def list_algorithms() -> Dict[str, Any]:
    """Return the exact eight selected AI algorithms (SHAP is explainability only)."""
    return {
        "count": len(SELECTED_ALGORITHMS),
        "explainability_tool": "SHAP (used for Random Forest & XGBoost; not counted as a 9th algorithm)",
        "algorithms": SELECTED_ALGORITHMS,
    }


@router.get("/model-status")
def get_model_status(
    manager: CentralDataManager = Depends(get_data_manager),
    coordinator: Any = Depends(get_sync_coordinator),
    store: Any = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    """Return saved ML model metadata, registry versions, and staleness status."""
    return {
        "algorithms": SELECTED_ALGORITHMS,
        "saved_ml_metadata": load_all_model_metadata(meta_dir=manager.settings.models_meta_dir_path),
        "model_registry": store.list_model_registry(),
        "rule_engine": {
            "id": "ai_forward_chaining",
            "name": "Forward Chaining",
            "type": "rule_based_reasoning_engine",
            "freshness": coordinator.get_component_freshness("ai_forward_chaining"),
        },
        "freshness": {
            "ai_random_forest": coordinator.get_component_freshness("ai_random_forest"),
            "ai_xgboost": coordinator.get_component_freshness("ai_xgboost"),
            "ai_catboost": coordinator.get_component_freshness("ai_catboost"),
            "ai_kmeans": coordinator.get_component_freshness("ai_kmeans"),
            "ai_isolation_forest": coordinator.get_component_freshness("ai_isolation_forest"),
            "ai_bayesian_network": coordinator.get_component_freshness("ai_bayesian_network"),
            "ai_genetic_algorithm": coordinator.get_component_freshness("ai_genetic_algorithm"),
        },
    }


@router.post("/forward-chaining", response_model=AIAlgorithmResponse)
def run_forward_chaining(
    req: SourceOrObservationRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = ForwardChainingService(manager).run(source_id=req.source_id, observation_id=req.observation_id)
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/bayesian-network", response_model=AIAlgorithmResponse, dependencies=[Depends(rate_limit("ai_heavy", max_requests=10, window_seconds=60))])
def run_bayesian_network(
    req: BayesianNetworkRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = BayesianNetworkService(manager).run(
            source_id=req.source_id,
            observation_id=req.observation_id,
            custom_evidence=req.evidence,
        )
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/case-based-reasoning", response_model=AIAlgorithmResponse)
def run_cbr(
    req: CBRRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = CaseBasedReasoningService(manager).run(
            source_id=req.source_id,
            observation_id=req.observation_id,
            top_k=req.top_k,
            same_water_type_only=req.same_water_type_only,
        )
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/constraint-satisfaction", response_model=AIAlgorithmResponse)
def run_csp(
    req: ConstraintSatisfactionRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = ConstraintSatisfactionService(manager).run(
            source_id=req.source_id,
            observation_id=req.observation_id,
            scale=req.scale,
        )
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/genetic-algorithm", response_model=AIAlgorithmResponse)
def run_ga(
    req: GeneticAlgorithmRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = GeneticAlgorithmService(manager).run(
            source_id=req.source_id,
            observation_id=req.observation_id,
            stage_cost_table=req.stage_cost_table,
            stage_efficiency_table=req.stage_efficiency_table,
            population_size=req.population_size,
            generations=req.generations,
        )
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/random-forest", response_model=AIAlgorithmResponse, dependencies=[Depends(rate_limit("ai_heavy", max_requests=10, window_seconds=60))])
def run_random_forest(
    req: SupervisedMLRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    res = RandomForestService(manager).run(
        target=req.target,
        test_size=req.test_size,
        val_size=req.val_size,
        compute_shap=req.compute_shap,
        source_id=req.source_id,
        observation_id=req.observation_id,
    )
    return AIAlgorithmResponse(**res)


@router.post("/k-means", response_model=AIAlgorithmResponse, dependencies=[Depends(rate_limit("ai_heavy", max_requests=10, window_seconds=60))])
def run_kmeans(
    req: KMeansRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    res = KMeansClusteringService(manager).run(
        water_type_filter=req.water_type_filter,
        k_min=req.k_min,
        k_max=req.k_max,
        selected_k=req.selected_k,
        source_id=req.source_id,
        observation_id=req.observation_id,
    )
    return AIAlgorithmResponse(**res)


@router.post("/xgboost", response_model=AIAlgorithmResponse, dependencies=[Depends(rate_limit("ai_heavy", max_requests=10, window_seconds=60))])
def run_xgboost(
    req: SupervisedMLRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    res = XGBoostService(manager).run(
        target=req.target,
        test_size=req.test_size,
        val_size=req.val_size,
        compute_shap=req.compute_shap,
        source_id=req.source_id,
        observation_id=req.observation_id,
    )
    return AIAlgorithmResponse(**res)


@router.post("/isolation-forest", response_model=AIAlgorithmResponse, dependencies=[Depends(rate_limit("ai_heavy", max_requests=10, window_seconds=60))])
def run_isolation_forest(
    req: SourceOrObservationRequest,
    manager: CentralDataManager = Depends(get_data_manager),
) -> AIAlgorithmResponse:
    try:
        res = IsolationForestService(manager).run(
            source_id=req.source_id,
            observation_id=req.observation_id,
        )
        return AIAlgorithmResponse(**res)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
