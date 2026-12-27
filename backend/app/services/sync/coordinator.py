"""Centralized Synchronization Coordinator for AquaSense AI (Phase 9 + Audit P0-P2 Hardening)."""

import asyncio
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from app.repositories.sqlite_store import SQLiteStateStore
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
from app.services.alternatives.alternative_service import AlternativeSourceService
from app.services.analytics.correlation_pca_service import CorrelationPCAService
from app.services.analytics.data_quality_service import DataQualityService
from app.services.analytics.eda_service import EDAService
from app.services.analytics.outlier_ml_service import OutlierAndMLAnalyticsService
from app.services.assessment.engine import WaterQualityAssessmentEngine
from app.services.chatbot.rag_service import RAGKnowledgeService
from app.services.data_manager import CentralDataManager
from app.services.purification.recommendation_service import PurificationRecommendationService
from app.services.sync.dependency_registry import (
    DEPENDENCY_REGISTRY,
    OBSOLETE_COMPONENTS,
    get_all_component_specs,
    resolve_affected_components,
)
from app.utils.logging_config import get_logger

logger = get_logger("sync_coordinator")

CONFIG_VERSION = "phase9-v2.0"

CORE_MODEL_IDS: Tuple[str, ...] = (
    "random_forest",
    "xgboost",
    "catboost",
    "k_means",
    "isolation_forest",
    "bayesian_network",
    "genetic_algorithm",
)


class SynchronizationCoordinator:
    """Orchestrates change detection, durable outbox events, dependency jobs, cache invalidation, and recovery."""

    def __init__(
        self,
        data_manager: CentralDataManager,
        store: SQLiteStateStore,
        rag_service: Optional[RAGKnowledgeService] = None,
    ) -> None:
        self.data_manager = data_manager
        self.store = store
        self.rag_service = rag_service or RAGKnowledgeService(data_manager)
        self._lock = threading.RLock()
        self._lkg_results: Dict[str, Dict[str, Any]] = {}
        self._failure_hooks: Dict[str, str] = {}
        self._background_tasks: Set[asyncio.Task[Any]] = set()

    def set_failure_hook(self, component: str, message: Optional[str]) -> None:
        """Register or clear a controlled failure hook for testing last-known-good & retry."""
        if message is None:
            self._failure_hooks.pop(component, None)
        else:
            self._failure_hooks[component] = message

    def _dataset_versions(self) -> Dict[str, int]:
        return {
            "water_quality": int(self.data_manager._require_wq().version),
            "purification_knowledge": int(self.data_manager._require_pur().version),
        }

    def _dataset_checksums(self) -> Dict[str, str]:
        return {
            "water_quality": str(self.data_manager._require_wq().checksum_sha256),
            "purification_knowledge": str(self.data_manager._require_pur().checksum_sha256),
        }

    def _build_input_snapshot(self, depends_on: List[str]) -> Dict[str, Any]:
        versions = self._dataset_versions()
        checksums = self._dataset_checksums()
        return {
            "input_versions": {ds: versions[ds] for ds in depends_on if ds in versions},
            "input_checksums": {ds: checksums[ds] for ds in depends_on if ds in checksums},
        }

    @staticmethod
    def _extract_kmeans_metrics(km_meta: Dict[str, Any]) -> Dict[str, Any]:
        if not km_meta:
            return {}
        selected_k = km_meta.get("selected_k")
        k_eval = km_meta.get("k_evaluation") or []
        best = next((item for item in k_eval if item.get("k") == selected_k), k_eval[0] if k_eval else {})
        out: Dict[str, Any] = {}
        if selected_k is not None:
            out["k"] = selected_k
        if "complete_case_rows" in km_meta:
            out["complete_case_rows"] = km_meta["complete_case_rows"]
        if "silhouette_score" in best:
            out["silhouette_score"] = best["silhouette_score"]
        if "davies_bouldin_index" in best:
            out["davies_bouldin_index"] = best["davies_bouldin_index"]
        return out

    def _check_component_staleness(
        self,
        state: Dict[str, Any],
        spec: Optional[Dict[str, Any]],
        versions: Dict[str, int],
        checksums: Dict[str, str],
    ) -> Tuple[bool, Optional[str]]:
        cid = state["component"]
        if cid == "ai_catboost" or state["status"] == "not_implemented":
            return False, None

        if state["status"] in ("failed", "stale", "pending"):
            return True, state.get("error_message") or f"Component status is '{state['status']}'."

        if bool(state.get("is_stale")):
            return True, "Marked stale in state store."

        ds_key = state["dataset_type"]
        latest_ver = versions.get(ds_key, 1)
        used_ver = int(state["current_dataset_version"])
        if used_ver < latest_ver:
            return True, f"Used {ds_key} v{used_ver} < active v{latest_ver}."

        depends_on = (spec or {}).get("depends_on", [ds_key])
        meta = state.get("metadata") or {}
        stored_versions = meta.get("input_versions") or {}
        stored_checksums = meta.get("input_checksums") or {}

        for dep in depends_on:
            if dep not in stored_checksums:
                return True, f"Missing verified SHA-256 input checksum for '{dep}'."
            if stored_checksums.get(dep) != checksums.get(dep):
                return True, f"Input SHA-256 checksum changed for '{dep}'."
            if int(stored_versions.get(dep, -1)) != int(versions.get(dep, 0)):
                return True, f"Input dataset '{dep}' updated (recorded v{stored_versions.get(dep)} vs active v{versions.get(dep)})."

        if cid == "rag_knowledge_index":
            rag_stat = self.rag_service.get_status()
            if rag_stat.get("last_error"):
                return True, str(rag_stat["last_error"])
            if int(rag_stat.get("purification_dataset_version", 0)) != int(versions.get("purification_knowledge", 1)):
                return True, "RAG index dataset version out of sync with active purification dataset."

        return False, None

    def initialize_states(self) -> None:
        """Seed/align component sync states, hydrate LKG results, remove obsolete components, and seed 7 core models."""
        versions = self._dataset_versions()
        checksums = self._dataset_checksums()

        # Remove obsolete chatbot-only component rows if present from prior phases
        self.store.delete_component_sync_states(sorted(OBSOLETE_COMPONENTS))

        # Ensure RAG semantic knowledge index is initialized
        self.rag_service.ensure_indexed(force=False)

        specs = get_all_component_specs()
        for cid, spec in specs.items():
            ds_key = spec["primary_dataset_type"]
            ver = versions[ds_key]
            existing = self.store.get_component_sync_state(cid)
            snap_inputs = self._build_input_snapshot(spec.get("depends_on", [ds_key]))

            if existing is None:
                if cid == "ai_catboost":
                    self.store.upsert_component_sync_state(
                        component=cid,
                        dataset_type=ds_key,
                        current_dataset_version=0,
                        last_known_good_version=0,
                        config_version=CONFIG_VERSION,
                        status="not_implemented",
                        is_stale=False,
                        metadata={
                            "label": spec["label"],
                            "mode": spec["mode"],
                            "critical": spec["critical"],
                            "component_type": spec["component_type"],
                            "depends_on": spec["depends_on"],
                        },
                    )
                else:
                    self.store.upsert_component_sync_state(
                        component=cid,
                        dataset_type=ds_key,
                        current_dataset_version=ver,
                        last_known_good_version=ver,
                        config_version=CONFIG_VERSION,
                        status="current",
                        is_stale=False,
                        metadata={
                            "label": spec["label"],
                            "mode": spec["mode"],
                            "critical": spec["critical"],
                            "component_type": spec["component_type"],
                            "depends_on": spec["depends_on"],
                            **snap_inputs,
                        },
                    )
            else:
                if existing.get("lkg_result"):
                    self._lkg_results[cid] = existing["lkg_result"]

                if cid == "ai_catboost":
                    if existing["status"] != "not_implemented" or existing["is_stale"]:
                        self.store.upsert_component_sync_state(
                            component=cid,
                            dataset_type=ds_key,
                            current_dataset_version=0,
                            last_known_good_version=0,
                            config_version=CONFIG_VERSION,
                            status="not_implemented",
                            is_stale=False,
                            metadata={
                                **(existing.get("metadata") or {}),
                                "label": spec["label"],
                                "critical": False,
                                "component_type": spec["component_type"],
                            },
                        )
                    continue

                is_stale, reason = self._check_component_staleness(existing, spec, versions, checksums)
                if is_stale and (not existing["is_stale"] or existing["status"] == "current"):
                    self.store.upsert_component_sync_state(
                        component=cid,
                        dataset_type=existing["dataset_type"],
                        current_dataset_version=int(existing["current_dataset_version"]),
                        last_known_good_version=int(existing["last_known_good_version"]),
                        config_version=CONFIG_VERSION,
                        status="stale",
                        is_stale=True,
                        error_message=existing.get("error_message"),
                        metadata={
                            **(existing.get("metadata") or {}),
                            "label": spec["label"],
                            "critical": spec["critical"],
                            "component_type": spec["component_type"],
                            "depends_on": spec["depends_on"],
                            "stale_reason": reason,
                        },
                    )

        self._sync_initial_model_registry(versions["water_quality"])

    def _sync_initial_model_registry(self, wq_ver: int) -> None:
        """Seed or normalize the 7 core ML/computational models honestly (excluding rule-based Forward Chaining)."""
        saved_meta = load_all_model_metadata(meta_dir=self.data_manager.settings.models_meta_dir_path)

        rf_meta = saved_meta.get("random_forest", {})
        xgb_meta = saved_meta.get("xgboost", {})
        km_meta = saved_meta.get("kmeans", {})

        rf_train_ver = int(rf_meta.get("training_dataset_version", wq_ver))
        xgb_train_ver = int(xgb_meta.get("training_dataset_version", wq_ver))
        km_train_ver = int(km_meta.get("training_dataset_version", wq_ver))

        baselines: List[Dict[str, Any]] = [
            {
                "model_id": "random_forest",
                "input_dataset_version": wq_ver,
                "feature_config_version": "core-physicochemical-v1",
                "training_dataset_version": rf_train_ver,
                "model_version": str(rf_meta.get("version", "rf-v1.0.0")),
                "training_date": str(rf_meta.get("saved_at", datetime.now(timezone.utc).isoformat())),
                "evaluation_status": "Stale" if rf_train_ver < wq_ver else "Validation Pending",
                "deployment_status": "Not Deployed",
                "metrics": rf_meta.get("test_metrics", {}),
                "notes": "Experimental classifier (target=water_type); no serialized production artifact deployed.",
            },
            {
                "model_id": "xgboost",
                "input_dataset_version": wq_ver,
                "feature_config_version": "core-physicochemical-v1",
                "training_dataset_version": xgb_train_ver,
                "model_version": str(xgb_meta.get("version", "xgb-v1.0.0")),
                "training_date": str(xgb_meta.get("saved_at", datetime.now(timezone.utc).isoformat())),
                "evaluation_status": "Stale" if xgb_train_ver < wq_ver else "Validation Pending",
                "deployment_status": "Not Deployed",
                "metrics": xgb_meta.get("test_metrics", {}),
                "notes": f"Experimental classifier (target={xgb_meta.get('target', 'chloride_high')}); no serialized production artifact deployed.",
            },
            {
                "model_id": "catboost",
                "input_dataset_version": wq_ver,
                "feature_config_version": "none",
                "training_dataset_version": 0,
                "model_version": "not-implemented",
                "training_date": datetime.now(timezone.utc).isoformat(),
                "evaluation_status": "Not Implemented",
                "deployment_status": "Not Deployed",
                "metrics": {},
                "notes": "CatBoost pipeline is not implemented in this codebase or requirements.",
            },
            {
                "model_id": "k_means",
                "input_dataset_version": wq_ver,
                "feature_config_version": "core-physicochemical-v1",
                "training_dataset_version": km_train_ver,
                "model_version": str(km_meta.get("version", "kmeans-v1.0.0")),
                "training_date": str(km_meta.get("saved_at", datetime.now(timezone.utc).isoformat())),
                "evaluation_status": "Exploratory",
                "deployment_status": "Not Deployed",
                "metrics": self._extract_kmeans_metrics(km_meta),
                "notes": "Exploratory Groundwater clustering; evaluated via Silhouette & Davies-Bouldin.",
            },
            {
                "model_id": "isolation_forest",
                "input_dataset_version": wq_ver,
                "feature_config_version": "core-physicochemical-v1",
                "training_dataset_version": wq_ver,
                "model_version": IsolationForestService.MODEL_VERSION,
                "training_date": datetime.now(timezone.utc).isoformat(),
                "evaluation_status": "Exploratory",
                "deployment_status": "Not Deployed",
                "metrics": {},
                "notes": "Exploratory multivariate anomaly detector (on-demand isolation trees); awaiting recomputation telemetry.",
            },
            {
                "model_id": "bayesian_network",
                "input_dataset_version": wq_ver,
                "feature_config_version": "core-discretized-v1",
                "training_dataset_version": wq_ver,
                "model_version": BayesianNetworkService.MODEL_VERSION,
                "training_date": datetime.now(timezone.utc).isoformat(),
                "evaluation_status": "Validation Pending",
                "deployment_status": "Not Deployed",
                "metrics": {},
                "notes": "Probabilistic CPT model (pgmpy/BDeu); awaiting held-out probabilistic validation.",
            },
            {
                "model_id": "genetic_algorithm",
                "input_dataset_version": wq_ver,
                "feature_config_version": "csp-stage-tables-v1",
                "training_dataset_version": 0,
                "model_version": GeneticAlgorithmService.MODEL_VERSION,
                "training_date": datetime.now(timezone.utc).isoformat(),
                "evaluation_status": "Validation Pending",
                "deployment_status": "Not Deployed",
                "metrics": {"optimization_executed": False},
                "notes": "Optimization framework implemented; quantitative cost and removal-efficiency inputs missing in reference CSV.",
            },
        ]

        for entry in baselines:
            existing = self.store.get_model_registry_entry(entry["model_id"])
            if existing is None:
                self.store.upsert_model_registry(**entry)
            elif existing.get("notes") == "Initialized from validated baseline metadata.":
                # Upgrade unverified legacy baseline seed records cleanly
                self.store.upsert_model_registry(**entry, previous_approved_version=existing.get("previous_approved_version"))

    async def recover_pending_work(self) -> Dict[str, Any]:
        """Recover unpublished outbox events and interrupted jobs after backend restart."""
        unpublished = self.store.list_unpublished_outbox_events()
        requeued_jobs = 0
        published_events = 0

        for ev in unpublished:
            await self._publish_sse(
                "dataset_updated",
                {
                    "event_id": ev["event_id"],
                    "dataset": ev["dataset_type"],
                    "version": ev["version_after"],
                    "operation": ev["operation"],
                    "recovered": True,
                },
            )
            self.store.mark_sync_event_published(ev["event_id"])
            published_events += 1

        for status_name in ("queued", "running"):
            for job in self.store.list_sync_jobs(limit=100, status=status_name):
                await self._execute_job(job)
                self._finalize_event_status(job["event_id"])
                requeued_jobs += 1

        return {"recovered_outbox_events": published_events, "recovered_jobs": requeued_jobs}

    async def record_validation_failure(
        self,
        *,
        dataset_type: str,
        operation: str,
        affected_record_ids: List[str],
        affected_fields: List[str],
        current_version: int,
        actor: Optional[Dict[str, Any]],
        error_message: str,
    ) -> Dict[str, Any]:
        """Record a failed validation without incrementing version or publishing partial data."""
        event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
        ev = self.store.record_sync_event(
            event_id=event_id,
            dataset_type=dataset_type,
            operation=operation,
            affected_record_ids=affected_record_ids,
            affected_fields=affected_fields,
            version_before=current_version,
            version_after=current_version,
            actor_id=actor.get("id") if actor else None,
            actor_username=actor.get("username") if actor else None,
            validation_result="failed",
            validation_error=error_message,
            sync_status="failed",
        )
        await self._publish_sse(
            "dataset_validation_failed",
            {
                "event_id": event_id,
                "dataset": dataset_type,
                "dataset_version": current_version,
                "affected_component": dataset_type,
                "processing_status": "failed",
                "error": error_message,
            },
        )
        return ev

    async def on_dataset_committed(
        self,
        *,
        dataset_type: str,
        operation: str,
        affected_record_ids: List[str],
        affected_fields: List[str],
        version_before: int,
        version_after: int,
        actor: Optional[Dict[str, Any]],
        dynamic_column_meta: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        run_background: bool = False,
    ) -> Dict[str, Any]:
        """Transactional publication handler: records outbox event, computes dependency jobs, and broadcasts SSE."""
        event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
        ev = self.store.record_sync_event(
            event_id=event_id,
            dataset_type=dataset_type,
            operation=operation,
            affected_record_ids=affected_record_ids,
            affected_fields=affected_fields,
            version_before=version_before,
            version_after=version_after,
            actor_id=actor.get("id") if actor else None,
            actor_username=actor.get("username") if actor else None,
            validation_result="passed",
            sync_status="in_progress",
            idempotency_key=idempotency_key,
        )
        if ev.get("duplicate"):
            return {"event": ev, "jobs": [], "duplicate_ignored": True}

        await self._publish_sse(
            "dataset_validation_completed",
            {
                "event_id": ev["event_id"],
                "dataset": dataset_type,
                "dataset_version": version_after,
                "affected_component": dataset_type,
                "processing_status": "validated",
            },
        )
        await self._publish_sse(
            "dataset_updated",
            {
                "event_id": ev["event_id"],
                "dataset": dataset_type,
                "version": version_after,
                "dataset_version": version_after,
                "operation": operation,
                "affected_component": dataset_type,
                "processing_status": "committed",
            },
        )
        self.store.mark_sync_event_published(ev["event_id"])

        affected = [
            c
            for c in resolve_affected_components(
                dataset_type=dataset_type,
                operation=operation,
                affected_fields=affected_fields,
                dynamic_column_meta=dynamic_column_meta,
            )
            if c["id"] != "ai_catboost"  # Do not queue jobs for Not Implemented model
        ]

        specs = get_all_component_specs()
        jobs: List[Dict[str, Any]] = []
        for comp in affected:
            cid = comp["id"]
            spec = specs.get(cid, comp)
            prev = self.store.get_component_sync_state(cid)
            prev_ds = prev["dataset_type"] if prev else dataset_type
            lkg_ver = int(prev["last_known_good_version"]) if (prev and prev_ds == dataset_type) else version_before
            self.store.upsert_component_sync_state(
                component=cid,
                dataset_type=prev_ds if (prev and "purification_knowledge" in spec.get("depends_on", []) and "water_quality" in spec.get("depends_on", [])) else dataset_type,
                current_dataset_version=int(prev["current_dataset_version"]) if prev else lkg_ver,
                last_known_good_version=lkg_ver,
                config_version=CONFIG_VERSION,
                status="pending",
                is_stale=True,
                metadata={
                    **(prev.get("metadata") or {} if prev else {}),
                    "label": spec.get("label", comp["label"]),
                    "mode": comp["mode"],
                    "critical": spec.get("critical", False),
                    "component_type": spec.get("component_type", "operational_service"),
                    "depends_on": spec.get("depends_on", [dataset_type]),
                    "target_dataset": dataset_type,
                    "target_version": version_after,
                },
            )
            job = self.store.create_sync_job(
                job_id=f"JOB-{uuid.uuid4().hex[:10].upper()}",
                event_id=ev["event_id"],
                component=cid,
                dataset_type=dataset_type,
                target_version=version_after,
                idempotency_key=f"{ev['event_id']}:{cid}:{version_after}",
            )
            jobs.append(job)

        immediate_jobs = [j for j, c in zip(jobs, affected) if c["mode"] != "background"]
        bg_jobs = [j for j, c in zip(jobs, affected) if c["mode"] == "background"]

        for j in immediate_jobs:
            await self._execute_job(j, manual_recompute=False)

        if bg_jobs:
            if run_background:
                task = asyncio.create_task(self._run_background_jobs(ev["event_id"], bg_jobs))
                self._background_tasks.add(task)
                task.add_done_callback(self._on_background_done)
            else:
                await self._run_background_jobs(ev["event_id"], bg_jobs)

        self._finalize_event_status(ev["event_id"])
        return {"event": ev, "jobs": self.store.list_sync_jobs_for_event(ev["event_id"])}

    def _on_background_done(self, task: asyncio.Task[Any]) -> None:
        self._background_tasks.discard(task)
        exc = task.exception() if not task.cancelled() else None
        if exc is not None:
            logger.error("Background synchronization task failed: %s", exc)

    async def _run_background_jobs(self, event_id: str, bg_jobs: List[Dict[str, Any]]) -> None:
        for j in bg_jobs:
            await self._execute_job(j, manual_recompute=False)
        self._finalize_event_status(event_id)

    def _finalize_event_status(self, event_id: str, _jobs: Optional[List[Dict[str, Any]]] = None) -> None:
        all_jobs = self.store.list_sync_jobs_for_event(event_id)
        if not all_jobs:
            return
        statuses = {j["status"] for j in all_jobs}
        if "failed" in statuses:
            final_status = "partial_failure" if "completed" in statuses else "failed"
        elif "queued" in statuses or "running" in statuses:
            final_status = "in_progress"
        else:
            final_status = "completed"
        self.store.update_sync_event_status(event_id, final_status)

    async def _execute_job(self, job: Dict[str, Any], *, manual_recompute: bool = False) -> Dict[str, Any]:
        """Idempotently execute a single component synchronization job with persisted LKG preservation."""
        latest_job = self.store.get_sync_job(job["job_id"]) or job
        if latest_job["status"] == "completed":
            return latest_job

        cid = latest_job["component"]
        target_ver = int(latest_job["target_version"])
        ds_type = latest_job["dataset_type"]
        now = datetime.now(timezone.utc).isoformat()
        self.store.update_sync_job(latest_job["job_id"], status="running", started_at=now)

        specs = get_all_component_specs()
        spec = specs.get(cid, {})
        prev_state = self.store.get_component_sync_state(cid)
        lkg_ver = int(prev_state["last_known_good_version"]) if prev_state else max(1, target_ver - 1)
        prev_meta = (prev_state.get("metadata") or {}) if prev_state else {}

        try:
            if cid in self._failure_hooks:
                raise RuntimeError(self._failure_hooks[cid])

            result_meta = self._compute_component(cid, ds_type, target_ver, manual_recompute=manual_recompute)
            input_snap = self._build_input_snapshot(spec.get("depends_on", [ds_type]))

            lkg_payload = {
                "dataset_version_used": target_ver,
                "config_version": CONFIG_VERSION,
                "calculation_timestamp": datetime.now(timezone.utc).isoformat(),
                "processing_status": "current",
                "is_stale": False,
                "data": result_meta,
            }
            self._lkg_results[cid] = lkg_payload

            new_meta = {
                **prev_meta,
                "label": spec.get("label", cid),
                "mode": spec.get("mode", "immediate"),
                "critical": spec.get("critical", False),
                "component_type": spec.get("component_type", "operational_service"),
                "depends_on": spec.get("depends_on", [ds_type]),
                **input_snap,
                **result_meta,
            }
            new_meta.pop("stale_reason", None)

            primary_ds = spec.get("primary_dataset_type", ds_type)
            primary_ver = int(input_snap["input_versions"].get(primary_ds, target_ver))

            self.store.upsert_component_sync_state(
                component=cid,
                dataset_type=primary_ds,
                current_dataset_version=primary_ver,
                last_known_good_version=primary_ver,
                config_version=CONFIG_VERSION,
                status="current",
                is_stale=False,
                error_message=None,
                metadata=new_meta,
                lkg_result=lkg_payload,
            )
            done = self.store.update_sync_job(
                latest_job["job_id"],
                status="completed",
                error_message=None,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            sse_name = self._sse_for_component(cid)
            await self._publish_sse(
                sse_name,
                {
                    "event_id": latest_job["event_id"],
                    "job_id": latest_job["job_id"],
                    "dataset": ds_type,
                    "dataset_version": target_ver,
                    "affected_component": cid,
                    "processing_status": "completed",
                    "metadata": result_meta,
                },
            )
            return done or latest_job

        except Exception as exc:
            err = str(exc)
            logger.error("Sync job %s (%s) failed: %s", latest_job["job_id"], cid, err)
            failed_job = self.store.update_sync_job(
                latest_job["job_id"],
                status="failed",
                error_message=err,
                increment_retry=True,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            fail_meta = {
                **prev_meta,
                "label": spec.get("label", cid),
                "critical": spec.get("critical", False),
                "component_type": spec.get("component_type", "operational_service"),
                "depends_on": spec.get("depends_on", [ds_type]),
                "target_version": target_ver,
                "last_known_good_version": lkg_ver,
            }
            self.store.upsert_component_sync_state(
                component=cid,
                dataset_type=prev_state["dataset_type"] if prev_state else ds_type,
                current_dataset_version=lkg_ver,
                last_known_good_version=lkg_ver,
                config_version=CONFIG_VERSION,
                status="failed",
                is_stale=True,
                error_message=err,
                metadata=fail_meta,
            )
            fail_sse = "knowledge_index_failed" if cid == "rag_knowledge_index" else "synchronization_failed"
            await self._publish_sse(
                fail_sse,
                {
                    "event_id": latest_job["event_id"],
                    "job_id": latest_job["job_id"],
                    "dataset": ds_type,
                    "dataset_version": lkg_ver,
                    "latest_dataset_version": target_ver,
                    "affected_component": cid,
                    "processing_status": "failed",
                    "error": err,
                },
            )
            return failed_job or latest_job

    def _compute_component(
        self,
        component: str,
        dataset_type: str,
        target_ver: int,
        *,
        manual_recompute: bool = False,
    ) -> Dict[str, Any]:
        """Execute genuine component recomputation / verification (zero no-ops)."""
        self.data_manager.invalidate_caches()

        if component == "rag_knowledge_index":
            res = self.rag_service.ensure_indexed(force=True)
            if res.get("error"):
                raise RuntimeError(str(res["error"]))
            return {
                "index_version": res.get("index_version"),
                "purification_dataset_version": target_ver,
                "fine_tuning_triggered": False,
            }

        if component == "assessments":
            ms = WaterQualityAssessmentEngine(self.data_manager).build_map_sources_payload()
            sample = WaterQualityAssessmentEngine(self.data_manager).assess(observation_id=0)
            return {
                "sources_assessed": ms.get("map_sources_count", 0),
                "categories_evaluated": len(sample.get("categories", {})),
                "dataset_version": ms.get("dataset_version"),
            }

        if component == "map_markers":
            ms = WaterQualityAssessmentEngine(self.data_manager).build_map_sources_payload()
            return {"map_sources_count": ms.get("map_sources_count", 0), "dataset_version": ms.get("dataset_version")}

        if component == "purification_catalog":
            cat = PurificationRecommendationService(self.data_manager).list_methods_catalog()
            return {"total_methods": cat.get("total_methods", 0), "purification_version": cat.get("dataset_version")}

        if component == "purification_recommendations":
            svc = PurificationRecommendationService(self.data_manager)
            cat = svc.list_methods_catalog()
            rec = svc.recommend(observation_id=0, water_use_category="drinking_water", scale="community")
            return {
                "catalog_methods": cat.get("total_methods", 0),
                "sample_recommendation_id": rec.get("recommendation_id"),
            }

        if component == "alternative_rankings":
            first_sid = str(self.data_manager._require_wq().dataframe["_source_id"].iloc[0])
            alt = AlternativeSourceService(self.data_manager).find_alternatives(
                source_id=first_sid,
                water_use_category="drinking_water",
                max_results=3,
            )
            return {"eligible_alternatives_checked": len(alt.get("alternatives", []))}

        if component == "analytics_eda":
            dq = DataQualityService(self.data_manager).get_report()
            dist = EDAService(self.data_manager).get_district_distribution()
            return {"total_rows": dq["total_rows"], "districts": len(dist.get("districts", []))}

        if component == "analytics_pca_correlation":
            corr = CorrelationPCAService(self.data_manager).get_correlation(method="spearman")
            pca = CorrelationPCAService(self.data_manager).get_pca()
            out = OutlierAndMLAnalyticsService(self.data_manager).get_outliers()
            return {
                "correlation_params": len(corr.get("parameters", [])),
                "pca_components": len(pca.get("components", [])),
                "outlier_rows": len(out.get("items", out.get("flagged_records", []))),
            }

        if component == "ai_forward_chaining":
            fc = ForwardChainingService(self.data_manager).run(observation_id=0)
            return {
                "engine_type": "rule_engine",
                "rules_triggered": fc["result"]["triggered_rules_count"],
                "matched_treatments": len(fc["result"]["matched_purification_guidance"]),
            }

        if component == "ai_case_based_reasoning":
            cbr = CaseBasedReasoningService(self.data_manager).run(observation_id=0, top_k=3)
            return {"status": cbr["status"], "candidates_evaluated": cbr["result"].get("candidates_evaluated", 0)}

        if component == "ai_constraint_satisfaction":
            csp = ConstraintSatisfactionService(self.data_manager).run(observation_id=0, scale="community")
            return {"status": csp["status"], "feasible_count": len(csp["result"].get("feasible_treatment_options", []))}

        if component == "ai_bayesian_network":
            bn = BayesianNetworkService(self.data_manager).run(observation_id=0)
            metrics = {
                "trained_rows": bn["result"].get("complete_case_rows_used_for_cpt"),
                "inference_backend": bn["result"].get("inference_backend"),
                "edges_count": len(bn["result"].get("network_edges", [])),
            }
            self.store.upsert_model_registry(
                model_id="bayesian_network",
                input_dataset_version=target_ver,
                feature_config_version="core-discretized-v1",
                training_dataset_version=target_ver,
                model_version=BayesianNetworkService.MODEL_VERSION,
                training_date=datetime.now(timezone.utc).isoformat(),
                evaluation_status="Validation Pending",
                deployment_status="Not Deployed",
                metrics=metrics,
                notes="Recomputed CPTs on active dataset; held-out probabilistic validation pending.",
            )
            return metrics

        if component == "ai_genetic_algorithm":
            ga = GeneticAlgorithmService(self.data_manager).run(observation_id=0)
            metrics = {
                "optimization_executed": bool(ga["result"].get("optimization_executed")),
                "required_inputs_missing": ga["result"].get("required_inputs_missing", []),
            }
            self.store.upsert_model_registry(
                model_id="genetic_algorithm",
                input_dataset_version=target_ver,
                feature_config_version="csp-stage-tables-v1",
                training_dataset_version=0,
                model_version=GeneticAlgorithmService.MODEL_VERSION,
                training_date=datetime.now(timezone.utc).isoformat(),
                evaluation_status="Validation Pending",
                deployment_status="Not Deployed",
                metrics=metrics,
                notes="Framework checked against CSP candidates; external quantitative stage cost/efficiency tables unavailable.",
            )
            return metrics

        if component == "ai_isolation_forest":
            if_res = IsolationForestService(self.data_manager).run(observation_id=0)
            metrics = {
                "status": if_res.get("status"),
                "features_evaluated": if_res.get("result", {}).get("features_evaluated", 0),
                "sample_anomaly_score": if_res.get("result", {}).get("anomaly_score"),
            }
            self.store.upsert_model_registry(
                model_id="isolation_forest",
                input_dataset_version=target_ver,
                feature_config_version="core-physicochemical-v1",
                training_dataset_version=target_ver,
                model_version=IsolationForestService.MODEL_VERSION,
                training_date=datetime.now(timezone.utc).isoformat(),
                evaluation_status="Exploratory",
                deployment_status="Not Deployed",
                metrics=metrics,
                notes="Exploratory isolation forest trees evaluated on active dataset.",
            )
            return metrics

        if component == "ai_kmeans":
            km = KMeansClusteringService(self.data_manager).run(selected_k=3)
            km_meta = load_all_model_metadata(meta_dir=self.data_manager.settings.models_meta_dir_path).get("kmeans", {})
            metrics = self._extract_kmeans_metrics(km_meta)
            self.store.upsert_model_registry(
                model_id="k_means",
                input_dataset_version=target_ver,
                feature_config_version="core-physicochemical-v1",
                training_dataset_version=target_ver,
                model_version=f"kmeans-v{target_ver}",
                training_date=datetime.now(timezone.utc).isoformat(),
                evaluation_status="Exploratory",
                deployment_status="Not Deployed",
                metrics=metrics,
                notes="Recomputed exploratory Groundwater clustering on validated dataset.",
            )
            return {"k": 3, "dataset_version": target_ver, **metrics}

        if component == "ai_catboost":
            self.store.upsert_model_registry(
                model_id="catboost",
                input_dataset_version=target_ver,
                feature_config_version="none",
                training_dataset_version=0,
                model_version="not-implemented",
                training_date=datetime.now(timezone.utc).isoformat(),
                evaluation_status="Not Implemented",
                deployment_status="Not Deployed",
                metrics={},
                notes="CatBoost is not implemented in this codebase.",
            )
            raise NotImplementedError("CatBoost is not implemented in AquaSense AI.")

        if component in ("ai_random_forest", "ai_xgboost"):
            model_id = component.replace("ai_", "")
            if manual_recompute:
                default_target = "chloride_high" if model_id == "xgboost" else "water_type"
                retrain_res = self.run_controlled_model_retraining(model_id, target=default_target)
                return {
                    "model_id": model_id,
                    "target": default_target,
                    "promoted": retrain_res["promoted"],
                    "evaluation_status": retrain_res["registry"]["evaluation_status"],
                }

            # Automatic dataset edit trigger: NEVER auto-retrain; mark Stale honestly
            existing = self.store.get_model_registry_entry(model_id)
            if existing:
                self.store.upsert_model_registry(
                    model_id=model_id,
                    input_dataset_version=target_ver,
                    feature_config_version=existing["feature_config_version"],
                    training_dataset_version=existing["training_dataset_version"],
                    model_version=existing["model_version"],
                    training_date=existing["training_date"],
                    evaluation_status="Stale",
                    deployment_status=existing["deployment_status"],
                    metrics=existing["metrics"],
                    previous_approved_version=existing.get("previous_approved_version"),
                    notes=f"Input dataset advanced to v{target_ver}; awaiting controlled retraining & validation.",
                )
            return {"model_id": model_id, "evaluation_status": "Stale", "auto_retrained": False}

        raise KeyError(f"Unsupported sync component '{component}'.")

    def run_controlled_model_retraining(self, model_id: str, target: Optional[str] = None) -> Dict[str, Any]:
        """Controlled model training + validation gate; retains previous version if worse."""
        wq_ver = self._dataset_versions()["water_quality"]
        existing = self.store.get_model_registry_entry(model_id)
        prev_acc = float((existing or {}).get("metrics", {}).get("accuracy", 0.0) or 0.0)
        prev_ver = (existing or {}).get("model_version")

        resolved_target = target or ("chloride_high" if model_id == "xgboost" else "water_type")
        if model_id == "random_forest":
            res = RandomForestService(self.data_manager).run(target=resolved_target)
        elif model_id == "xgboost":
            res = XGBoostService(self.data_manager).run(target=resolved_target)
        else:
            raise ValueError(f"Controlled supervised retraining not applicable to '{model_id}'.")

        new_metrics = res.get("results", res.get("result", {})).get("test_metrics", {})
        new_acc = float(new_metrics.get("accuracy", 0.0) or 0.0)
        candidate_ver = f"{model_id}-v{wq_ver}.{int(datetime.now(timezone.utc).timestamp()) % 10000}"

        if existing and prev_acc > 0 and new_acc < prev_acc and existing.get("training_dataset_version", 0) > 0:
            entry = self.store.upsert_model_registry(
                model_id=model_id,
                input_dataset_version=wq_ver,
                feature_config_version="core-physicochemical-v1",
                training_dataset_version=existing["training_dataset_version"],
                model_version=prev_ver or candidate_ver,
                training_date=existing["training_date"],
                evaluation_status="Validation Pending",
                deployment_status="Not Deployed",
                metrics=existing["metrics"],
                previous_approved_version=prev_ver,
                notes=f"Candidate {candidate_ver} ({resolved_target}) accuracy {new_acc:.4f} < {prev_acc:.4f}; retained {prev_ver}.",
            )
            return {"promoted": False, "candidate_metrics": new_metrics, "registry": entry}

        entry = self.store.upsert_model_registry(
            model_id=model_id,
            input_dataset_version=wq_ver,
            feature_config_version="core-physicochemical-v1",
            training_dataset_version=wq_ver,
            model_version=candidate_ver,
            training_date=datetime.now(timezone.utc).isoformat(),
            evaluation_status="Validated",
            deployment_status="Not Deployed",
            metrics=new_metrics,
            previous_approved_version=prev_ver,
            notes=f"Validated {candidate_ver} (target={resolved_target}) on dataset v{wq_ver}; metrics persisted.",
        )
        return {"promoted": True, "candidate_metrics": new_metrics, "registry": entry}

    async def retry_job(self, job_id: str) -> Dict[str, Any]:
        job = self.store.get_sync_job(job_id)
        if not job:
            raise KeyError(f"Sync job '{job_id}' not found.")
        if int(job["retry_count"]) >= int(job["max_retries"]):
            raise ValueError(
                f"Sync job '{job_id}' reached maximum retry limit ({job['retry_count']}/{job['max_retries']})."
            )
        self.store.update_sync_job(job_id, status="queued", error_message=None)
        updated = await self._execute_job(self.store.get_sync_job(job_id) or job, manual_recompute=False)
        self._finalize_event_status(job["event_id"])
        return updated

    async def recompute_component(self, component: str) -> Dict[str, Any]:
        """Route ALL manual recomputations through sync_events & sync_jobs cleanly."""
        state = self.store.get_component_sync_state(component)
        if not state:
            raise KeyError(f"Unknown component '{component}'.")
        if component == "ai_catboost" or state["status"] == "not_implemented":
            raise ValueError(f"Component '{component}' is Not Implemented and cannot be recomputed.")

        specs = get_all_component_specs()
        spec = specs.get(component, {})
        ds_type = spec.get("primary_dataset_type", state["dataset_type"])
        target_ver = self._dataset_versions()[ds_type]

        event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
        self.store.record_sync_event(
            event_id=event_id,
            dataset_type=ds_type,
            operation="manual_recompute",
            affected_record_ids=[],
            affected_fields=[],
            version_before=int(state["current_dataset_version"]),
            version_after=target_ver,
            actor_id="admin",
            actor_username="administrator",
            validation_result="passed",
            sync_status="in_progress",
        )
        job = self.store.create_sync_job(
            job_id=f"JOB-{uuid.uuid4().hex[:10].upper()}",
            event_id=event_id,
            component=component,
            dataset_type=ds_type,
            target_version=target_ver,
            idempotency_key=f"{event_id}:{component}:{target_ver}",
        )
        done = await self._execute_job(job, manual_recompute=True)
        self._finalize_event_status(event_id)
        self.store.mark_sync_event_published(event_id)
        return done

    def get_component_freshness(self, component: str) -> Dict[str, Any]:
        """Return version, timestamp, and checksum-verified staleness indicator for a component."""
        state = self.store.get_component_sync_state(component)
        ds_status = self.data_manager.get_data_status()
        versions = self._dataset_versions()
        checksums = self._dataset_checksums()
        spec = get_all_component_specs().get(component)
        if not state:
            return {
                "dataset_version_used": versions["water_quality"],
                "latest_dataset_version": versions["water_quality"],
                "config_version": CONFIG_VERSION,
                "calculation_timestamp": ds_status["last_sync_at"],
                "processing_status": "current",
                "is_stale": False,
            }
        ds_key = state["dataset_type"]
        latest_ver = versions.get(ds_key, versions["water_quality"])
        used_ver = int(state["current_dataset_version"])
        is_stale, reason = self._check_component_staleness(state, spec, versions, checksums)
        return {
            "dataset_version_used": used_ver,
            "latest_dataset_version": latest_ver,
            "last_known_good_version": int(state["last_known_good_version"]),
            "config_version": state["config_version"],
            "calculation_timestamp": state["calculation_timestamp"],
            "processing_status": state["status"],
            "is_stale": is_stale,
            "stale_reason": reason,
            "critical": bool(spec["critical"]) if spec else False,
            "component_type": spec["component_type"] if spec else "unknown",
            "depends_on": spec["depends_on"] if spec else [ds_key],
            "error_message": state.get("error_message"),
        }

    def get_status(self) -> Dict[str, Any]:
        ds_status = self.data_manager.get_data_status()
        versions = self._dataset_versions()
        checksums = self._dataset_checksums()
        components = self.store.list_component_sync_states()
        jobs = self.store.list_sync_jobs(limit=500)
        events = self.store.list_sync_events(limit=20)
        rag_status = self.rag_service.get_status()
        specs = get_all_component_specs()

        pending_jobs = [j for j in jobs if j["status"] in ("queued", "running")]
        failed_jobs = [j for j in jobs if j["status"] == "failed"]
        retry_total = sum(int(j.get("retry_count", 0)) for j in jobs)

        stale_components: List[str] = []
        critical_issues: List[str] = []
        non_critical_warnings: List[str] = []

        if not self.data_manager.is_ready:
            critical_issues.append("Primary datasets are not loaded or failed validation.")
        if rag_status.get("last_error"):
            critical_issues.append(f"RAG knowledge index error: {rag_status['last_error']}")
        elif int(rag_status.get("purification_dataset_version", 0)) != versions["purification_knowledge"]:
            critical_issues.append("RAG knowledge index version does not match active purification dataset.")

        enriched_components: List[Dict[str, Any]] = []
        for comp in components:
            cid = comp["component"]
            spec = specs.get(cid)
            is_stale, reason = self._check_component_staleness(comp, spec, versions, checksums)
            comp_copy = {**comp, "is_stale": is_stale}
            if is_stale:
                stale_components.append(cid)
                msg = f"{cid}: {reason or comp['status']}"
                if spec and spec.get("critical"):
                    critical_issues.append(msg)
                else:
                    non_critical_warnings.append(msg)
            elif comp["status"] == "not_implemented":
                non_critical_warnings.append(f"{cid}: Not Implemented")
            enriched_components.append(comp_copy)

        if failed_jobs:
            critical_issues.extend(f"Failed sync job {j['job_id']} ({j['component']})" for j in failed_jobs[:5])

        overall = "healthy"
        if failed_jobs or critical_issues:
            overall = "degraded"
        elif pending_jobs:
            overall = "syncing"

        last_success = next((e["timestamp"] for e in events if e["sync_status"] == "completed"), ds_status["last_sync_at"])
        last_attempt = events[0]["timestamp"] if events else ds_status["last_sync_at"]
        fc_state = next((c for c in enriched_components if c["component"] == "ai_forward_chaining"), None)

        return {
            "overall_status": overall,
            "water_quality_dataset_version": versions["water_quality"],
            "purification_dataset_version": versions["purification_knowledge"],
            "water_quality_checksum_sha256": checksums["water_quality"],
            "purification_checksum_sha256": checksums["purification_knowledge"],
            "rag_index_version": rag_status["index_version"],
            "last_successful_update": last_success,
            "last_attempted_update": last_attempt,
            "pending_jobs_count": len(pending_jobs),
            "failed_jobs_count": len(failed_jobs),
            "total_retries": retry_total,
            "stale_components": stale_components,
            "critical_issues": critical_issues,
            "non_critical_warnings": non_critical_warnings,
            "rule_engine": fc_state,
            "components": enriched_components,
            "models": self.store.list_model_registry(),
        }

    @staticmethod
    def _sse_for_component(component: str) -> str:
        mapping = {
            "assessments": "assessment_updated",
            "ai_forward_chaining": "assessment_updated",
            "map_markers": "map_updated",
            "purification_recommendations": "recommendations_updated",
            "purification_catalog": "recommendations_updated",
            "ai_constraint_satisfaction": "recommendations_updated",
            "ai_genetic_algorithm": "recommendations_updated",
            "alternative_rankings": "alternatives_updated",
            "analytics_eda": "analytics_updated",
            "analytics_pca_correlation": "analytics_updated",
            "ai_bayesian_network": "analytics_updated",
            "ai_case_based_reasoning": "analytics_updated",
            "ai_isolation_forest": "analytics_updated",
            "ai_kmeans": "analytics_updated",
            "ai_random_forest": "model_training_completed",
            "ai_xgboost": "model_training_completed",
            "ai_catboost": "model_training_completed",
            "rag_knowledge_index": "knowledge_index_updated",
        }
        return mapping.get(component, "synchronization_completed")

    async def _publish_sse(self, event_type: str, payload: Dict[str, Any]) -> None:
        safe_payload = {k: v for k, v in payload.items() if k not in {"password", "password_hash", "token", "secret"}}
        await self.data_manager.event_bus.publish(event_type, safe_payload)
