"""Phase 9 comprehensive tests: automatic synchronization, dependency propagation, outbox reliability, and RBAC."""

import asyncio
from pathlib import Path
from typing import Dict

import pytest
from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.main import create_app


@pytest.fixture()
def phase9_client(tmp_path: Path):
    from app.config.settings import get_settings
    get_settings.cache_clear()
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "phase9_test.db")
    settings.working_datasets_dir = str(tmp_path / "working")
    settings.dataset_backup_dir = str(tmp_path / "backups")
    settings.models_meta_dir = str(tmp_path / "models_meta")
    settings.jwt_secret_key = "test-phase9-secret-key-at-least-32-bytes"
    settings.cookie_secure = False
    settings.bootstrap_setup_secret = "phase9-setup-secret"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""

    app = create_app()
    with TestClient(app) as client:
        # Bootstrap admin
        r = client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "phase9-setup-secret",
                "username": "sync_admin",
                "email": "admin@aquasense.local",
                "full_name": "Sync Admin",
                "password": "AdminPassword#2026!",
            },
        )
        assert r.status_code == 200, r.text

        # Login admin
        adm_login = client.post(
            "/api/auth/login",
            json={"username": "sync_admin", "password": "AdminPassword#2026!"},
        )
        assert adm_login.status_code == 200
        adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}

        # Create editor and public user
        client.post(
            "/api/users",
            headers=adm_headers,
            json={
                "username": "sync_editor",
                "email": "editor@aquasense.local",
                "full_name": "Sync Editor",
                "role": "authorized_editor",
                "password": "EditorPassword#2026!",
            },
        )
        client.post(
            "/api/users",
            headers=adm_headers,
            json={
                "username": "sync_public",
                "email": "public@aquasense.local",
                "full_name": "Sync Public",
                "role": "public_user",
                "password": "PublicPassword#2026!",
            },
        )

        ed_login = client.post(
            "/api/auth/login",
            json={"username": "sync_editor", "password": "EditorPassword#2026!"},
        )
        pub_login = client.post(
            "/api/auth/login",
            json={"username": "sync_public", "password": "PublicPassword#2026!"},
        )
        yield {
            "client": client,
            "app": app,
            "admin": adm_headers,
            "editor": {"Authorization": f"Bearer {ed_login.json()['access_token']}"},
            "public": {"Authorization": f"Bearer {pub_login.json()['access_token']}"},
        }
    get_settings.cache_clear()


def test_phase9_security_and_readonly_sync_endpoints(phase9_client):
    c = phase9_client["client"]
    pub = phase9_client["public"]
    ed = phase9_client["editor"]
    adm = phase9_client["admin"]

    # Public read-only sync endpoints succeed
    assert c.get("/api/sync/status").status_code == 200
    assert c.get("/api/sync/dependencies").status_code == 200
    assert c.get("/api/sync/dataset-versions").status_code == 200
    assert c.get("/api/sync/component-versions").status_code == 200

    # Admin-only endpoints reject unauthenticated, forged headers, public, and editor
    c.cookies.clear()
    assert c.get("/api/sync/failures").status_code == 401
    assert c.get("/api/sync/failures", headers={"X-User-Role": "administrator"}).status_code == 401
    assert c.get("/api/sync/failures", headers=pub).status_code == 403
    # Read-only sync failures allowed for editor & admin; mutation endpoints remain admin-only
    assert c.get("/api/sync/failures", headers=ed).status_code == 200
    assert c.post("/api/sync/recompute/analytics_eda", headers=ed).status_code == 403
    assert c.post("/api/sync/jobs/JOB-FAKE/retry", headers=ed).status_code == 403

    # Admin succeeds
    assert c.get("/api/sync/failures", headers=adm).status_code == 200


def test_phase9_wq_changes_validation_concurrency_and_ml_selective_sync(phase9_client):
    c = phase9_client["client"]
    ed = phase9_client["editor"]
    adm = phase9_client["admin"]

    v0 = c.get("/api/sync/status").json()["water_quality_dataset_version"]

    # 1. Failed validation preserves version & records validation_failed event
    bad_add = c.post(
        "/api/data-management/water-quality/records",
        headers=ed,
        json={
            "expected_version": v0,
            "district": "Bengaluru Urban",
            "water_type": "Groundwater",
            "source_agency": "CGWB",
            "station": "Bad Coords Station",
            "latitude": 50.0,  # Outside Karnataka bounds
            "longitude": 77.59,
            "measurements": {"Potential of Hydrogen (pH)": 7.2},
        },
    )
    assert bad_add.status_code == 422
    assert c.get("/api/sync/status").json()["water_quality_dataset_version"] == v0
    hist = c.get("/api/sync/history").json()
    assert hist[0]["validation_result"] == "failed"

    # 2. Valid WQ record addition propagates to assessment, map, analytics, CBR, BN, K-Means, RF/XGBoost
    add_res = c.post(
        "/api/data-management/water-quality/records",
        headers=ed,
        json={
            "expected_version": v0,
            "district": "Bengaluru Urban",
            "water_type": "Groundwater",
            "source_agency": "CGWB",
            "station": "Phase9 Sync Station",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "measurements": {"Potential of Hydrogen (pH)": 9.3, "Total Dissolved Solids (mg/L)": 1100.0},
        },
    )
    assert add_res.status_code == 200, add_res.text
    v1 = add_res.json()["version"]
    assert v1 == v0 + 1

    # Concurrency conflict rejected
    conflict = c.post(
        "/api/data-management/water-quality/records",
        headers=ed,
        json={
            "expected_version": v0,
            "district": "Bengaluru Urban",
            "water_type": "Groundwater",
            "source_agency": "CGWB",
            "station": "Stale Version Station",
            "latitude": 12.97,
            "longitude": 77.59,
            "measurements": {"Potential of Hydrogen (pH)": 7.0},
        },
    )
    assert conflict.status_code == 409

    # Verify map, assessment, analytics, and recommendations reflect v1
    map_res = c.get("/api/water-quality/map-sources").json()
    assert map_res["dataset_version"] == v1
    assert any(item["station"] == "Phase9 Sync Station" for item in map_res["items"])
    new_source_id = next(i["source_id"] for i in map_res["items"] if i["station"] == "Phase9 Sync Station")

    assess = c.get(f"/api/assessment/source/{new_source_id}").json()
    assert assess["dataset_version"] == v1
    assert assess["categories"]["drinking_water"]["assessment_status"] == "Exceeds configured criteria"

    recs = c.post(
        f"/api/purification/recommendations/source/{new_source_id}",
        json={"water_use_category": "drinking_water", "scale": "community"},
    ).json()
    assert recs["water_quality_dataset_version"] == v1

    alts = c.post(
        f"/api/alternatives/source/{new_source_id}",
        json={"water_use_category": "drinking_water", "max_results": 5},
    ).json()
    assert alts["water_quality_dataset_version"] == v1

    analytics_ov = c.get("/api/analytics/overview").json()
    assert analytics_ov["dataset_version"] == v1
    assert analytics_ov["freshness"]["analytics_eda"]["is_stale"] is False

    # Verify RF & XGBoost marked Stale (NOT blindly retrained)
    model_status = c.get("/api/ai/model-status").json()
    rf_entry = next(m for m in model_status["model_registry"] if m["model_id"] == "random_forest")
    assert rf_entry["evaluation_status"] == "Stale"
    assert rf_entry["deployment_status"] == "Not Deployed"
    reg_ids = {m["model_id"] for m in model_status["model_registry"]}
    assert reg_ids == {
        "random_forest",
        "xgboost",
        "catboost",
        "k_means",
        "isolation_forest",
        "bayesian_network",
        "genetic_algorithm",
    }
    assert "forward_chaining" not in reg_ids
    assert model_status["rule_engine"]["id"] == "ai_forward_chaining"
    assert model_status["rule_engine"]["type"] == "rule_based_reasoning_engine"

    # 3. Edit record sampling_date/metadata only -> verify ML models are NOT in affected jobs
    rec_id = add_res.json()["row_index"]
    meta_edit = c.patch(
        f"/api/data-management/water-quality/records/{rec_id}",
        headers=ed,
        json={"expected_version": v1, "sampling_date": "2026-11-27", "reason": "Verified field date"},
    )
    assert meta_edit.status_code == 200, meta_edit.text
    v2 = meta_edit.json()["version"]
    ev_id = meta_edit.json()["sync_event_id"]
    jobs_for_meta = [j for j in c.get("/api/sync/jobs").json() if j["event_id"] == ev_id]
    assert not any(j["component"] in ("ai_random_forest", "ai_xgboost") for j in jobs_for_meta)

    # 4. Dynamic non-analytics column does NOT trigger ML retraining jobs
    col_res = c.post(
        "/api/data-management/water-quality/columns",
        headers=ed,
        json={
            "expected_version": v2,
            "column_name": "Inspector_Notes_Phase9",
            "description": "Field inspector note",
            "data_type": "string",
            "parameter_category": "metadata",
        },
    )
    assert col_res.status_code == 200
    v3 = col_res.json()["version"]
    col_ev_id = col_res.json()["sync_event_id"]
    col_jobs = [j for j in c.get("/api/sync/jobs").json() if j["event_id"] == col_ev_id]
    assert {j["component"] for j in col_jobs} == {"map_markers", "analytics_eda"}

    # 5. Delete record (admin) removes source from map & CBR
    del_res = c.delete(
        f"/api/data-management/water-quality/records/{rec_id}",
        headers=adm,
        params={"expected_version": v3},
    )
    assert del_res.status_code == 200
    map_after_del = c.get("/api/water-quality/map-sources").json()
    assert not any(i["source_id"] == new_source_id for i in map_after_del["items"])


def test_phase9_purification_rag_sync_and_no_auto_finetuning(phase9_client):
    c = phase9_client["client"]
    ed = phase9_client["editor"]
    adm = phase9_client["admin"]

    pur_v0 = c.get("/api/sync/status").json()["purification_dataset_version"]
    rag_v0 = c.get("/api/chat/knowledge/status").json()["index_version"]

    # Add purification record -> updates RAG index automatically, does NOT auto-fine-tune
    add_pur = c.post(
        "/api/data-management/purification/records",
        headers=ed,
        json={
            "expected_version": pur_v0,
            "parameter": "Phase9 Test Contaminant",
            "parameter_role": "Chemical",
            "unit_or_reporting_basis": "mg/L",
            "drinking_water_limit": "0.05",
            "irrigation_limit_or_guidance": "No numeric irrigation limit",
            "aquatic_life_limit_or_guidance": "No numeric aquatic limit",
            "purification_substances": "Activated Alumina Media",
            "purification_methods": "Adsorption Filtration",
            "treatment_conditions": "pH 6.0-7.5",
            "treatment_notes_and_limitations": "Requires media regeneration.",
            "reference_standard": "BIS IS 10500",
        },
    )
    assert add_pur.status_code == 200, add_pur.text
    pur_v1 = add_pur.json()["version"]
    rec_id = add_pur.json()["record_id"]

    rag_status = c.get("/api/chat/knowledge/status").json()
    assert rag_status["index_version"] > rag_v0
    assert rag_status["purification_dataset_version"] == pur_v1
    train_status = c.get("/api/chat/training/status").json()
    assert train_status["last_training_attempt"] is None
    assert train_status["last_successful_training_time"] is None

    # Edit & delete purification record
    edit_pur = c.patch(
        f"/api/data-management/purification/records/{rec_id}",
        headers=ed,
        json={"expected_version": pur_v1, "updates": {"Purification_Methods": "Updated Adsorption Process"}},
    )
    assert edit_pur.status_code == 200
    pur_v2 = edit_pur.json()["version"]

    del_pur = c.delete(
        f"/api/data-management/purification/records/{rec_id}",
        headers=adm,
        params={"expected_version": pur_v2},
    )
    assert del_pur.status_code == 200

    # Restore backup v1
    backups = c.get("/api/admin/backups", headers=adm, params={"dataset_key": "purification_knowledge"}).json()
    assert len(backups) >= 1
    restore_res = c.post(f"/api/admin/restore/{backups[-1]['version_id']}", headers=adm)
    assert restore_res.status_code == 200
    assert restore_res.json()["sync_event_id"].startswith("EVT-")


def test_phase9_failure_recovery_lkg_stale_and_outbox_idempotency(phase9_client):
    c = phase9_client["client"]
    ed = phase9_client["editor"]
    adm = phase9_client["admin"]
    coord = phase9_client["app"].state.sync_coordinator
    store = phase9_client["app"].state.sqlite_store

    # Inject controlled failure on analytics_eda
    coord.set_failure_hook("analytics_eda", "Simulated EDA computation timeout")
    v0 = c.get("/api/sync/status").json()["water_quality_dataset_version"]

    add_res = c.post(
        "/api/data-management/water-quality/records",
        headers=ed,
        json={
            "expected_version": v0,
            "district": "Mysuru",
            "water_type": "Groundwater",
            "source_agency": "CGWB",
            "station": "LKG Test Station",
            "latitude": 12.2958,
            "longitude": 76.6394,
            "measurements": {"Potential of Hydrogen (pH)": 7.4},
        },
    )
    assert add_res.status_code == 200
    v1 = add_res.json()["version"]

    # analytics_eda should be marked failed & stale, retaining last_known_good_version = v0
    comp_vers = c.get("/api/sync/component-versions").json()
    eda_fresh = comp_vers["freshness"]["analytics_eda"]
    assert eda_fresh["is_stale"] is True
    assert eda_fresh["processing_status"] == "failed"
    assert eda_fresh["last_known_good_version"] == v0
    assert eda_fresh["latest_dataset_version"] == v1

    failures = c.get("/api/sync/failures", headers=adm).json()
    assert len(failures["failed_jobs"]) >= 1
    failed_job_id = failures["failed_jobs"][0]["job_id"]

    # Clear failure hook and retry job as admin
    coord.set_failure_hook("analytics_eda", None)
    retry_res = c.post(f"/api/sync/jobs/{failed_job_id}/retry", headers=adm)
    assert retry_res.status_code == 200
    assert retry_res.json()["status"] == "completed"

    eda_after = c.get("/api/sync/component-versions").json()["freshness"]["analytics_eda"]
    assert eda_after["is_stale"] is False
    assert eda_after["dataset_version_used"] == v1

    # Duplicate event idempotency check
    dup_res = asyncio.run(
        coord.on_dataset_committed(
            dataset_type="water_quality",
            operation="edit_record",
            affected_record_ids=["1"],
            affected_fields=["Station"],
            version_before=v1,
            version_after=v1,
            actor={"id": "adm", "username": "sync_admin"},
            idempotency_key="unique-phase9-dup-key",
        )
    )
    assert dup_res.get("duplicate_ignored") is not True
    dup_res2 = asyncio.run(
        coord.on_dataset_committed(
            dataset_type="water_quality",
            operation="edit_record",
            affected_record_ids=["1"],
            affected_fields=["Station"],
            version_before=v1,
            version_after=v1,
            actor={"id": "adm", "username": "sync_admin"},
            idempotency_key="unique-phase9-dup-key",
        )
    )
    assert dup_res2.get("duplicate_ignored") is True

    # Outbox restart recovery check
    store.record_sync_event(
        event_id="EVT-UNPUBLISHED-OUTBOX",
        dataset_type="water_quality",
        operation="edit_record",
        affected_record_ids=["1"],
        affected_fields=["Station"],
        version_before=v1,
        version_after=v1,
        actor_id="adm",
        actor_username="sync_admin",
        validation_result="passed",
        sync_status="in_progress",
    )
    rec = asyncio.run(coord.recover_pending_work())
    assert rec["recovered_outbox_events"] >= 1


def test_audit_p0_p1_p2_health_checksum_persistence_and_retry_limits(tmp_path: Path):
    from app.config.settings import get_settings
    from app.repositories.sqlite_store import SQLiteStateStore
    from app.services.data_manager import CentralDataManager
    from app.services.sync.coordinator import SynchronizationCoordinator

    get_settings.cache_clear()
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "restart_state.db")
    settings.working_datasets_dir = str(tmp_path / "working")
    settings.dataset_backup_dir = str(tmp_path / "backups")
    settings.models_meta_dir = str(tmp_path / "models_meta")
    settings.bootstrap_setup_secret = "audit-secret"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""

    app = create_app()
    with TestClient(app) as client:
        client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "audit-secret",
                "username": "audit_adm",
                "email": "audit@local",
                "full_name": "Audit Admin",
                "password": "AuditPassword#2026!",
            },
        )
        tok = client.post("/api/auth/login", json={"username": "audit_adm", "password": "AuditPassword#2026!"}).json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        st0 = client.get("/api/sync/status").json()
        comp_ids = {c["component"] for c in st0["components"]}
        # P0: Chatbot-only components removed; Isolation Forest & CatBoost registered
        assert "chatbot_retrieval" not in comp_ids
        assert "chatbot_source_context" not in comp_ids
        assert "ai_isolation_forest" in comp_ids
        assert "ai_catboost" in comp_ids
        cat = next(m for m in st0["models"] if m["model_id"] == "catboost")
        assert cat["evaluation_status"] == "Not Implemented"
        km = next(m for m in st0["models"] if m["model_id"] == "k_means")
        assert km["evaluation_status"] == "Exploratory"
        assert km["metrics"] == {}  # empty before initial K-Means run in fresh models_meta_dir
        assert client.post("/api/sync/recompute/ai_kmeans", headers=hdr).status_code == 200
        km_after = next(m for m in client.get("/api/sync/status").json()["models"] if m["model_id"] == "k_means")
        assert "k" in km_after["metrics"] and "silhouette_score" in km_after["metrics"]

        # P0: Stale critical component degrades overall health (never reports healthy)
        store = app.state.sqlite_store
        store.upsert_component_sync_state(
            component="assessments",
            dataset_type="water_quality",
            current_dataset_version=1,
            last_known_good_version=1,
            config_version="phase9-v2.0",
            status="stale",
            is_stale=True,
            metadata={"stale_reason": "Simulated critical staleness"},
        )
        st_deg = client.get("/api/sync/status").json()
        assert st_deg["overall_status"] == "degraded"
        assert "assessments" in st_deg["stale_components"]

        # Recompute restores genuine current status + health across all operational/AI handlers
        for comp_name in (
            "assessments",
            "map_markers",
            "purification_catalog",
            "purification_recommendations",
            "alternative_rankings",
            "ai_forward_chaining",
            "ai_bayesian_network",
            "ai_genetic_algorithm",
            "ai_isolation_forest",
        ):
            r_fix = client.post(f"/api/sync/recompute/{comp_name}", headers=hdr)
            assert r_fix.status_code == 200, (comp_name, r_fix.text)
            assert r_fix.json()["status"] == "completed", (comp_name, r_fix.json())
        assert client.get("/api/sync/status").json()["overall_status"] == "healthy"

        # Manual recompute of RF routes through sync_events & sync_jobs cleanly
        r_rf = client.post("/api/sync/recompute/ai_random_forest", headers=hdr)
        assert r_rf.status_code == 200
        assert r_rf.json()["job_id"].startswith("JOB-")
        rf_after = next(m for m in client.get("/api/sync/status").json()["models"] if m["model_id"] == "random_forest")
        assert rf_after["evaluation_status"] in {"Validated", "Validation Pending"}

        # CatBoost recompute blocked honestly (409)
        assert client.post("/api/sync/recompute/ai_catboost", headers=hdr).status_code == 409

        # Edit water quality -> advances version to v2 and writes working CSV
        add_r = client.post(
            "/api/data-management/water-quality/records",
            headers=hdr,
            json={
                "expected_version": 1,
                "district": "Mysuru",
                "water_type": "Groundwater",
                "source_agency": "CGWB",
                "station": "Restart Persistence Station",
                "latitude": 12.31,
                "longitude": 76.65,
                "measurements": {"Potential of Hydrogen (pH)": 7.5},
            },
        )
        assert add_r.status_code == 200
        assert add_r.json()["version"] == 2

        # Enforce max_retries limit on failed job
        coord = app.state.sync_coordinator
        coord.set_failure_hook("analytics_eda", "Persistent timeout")
        client.post("/api/sync/recompute/analytics_eda", headers=hdr)
        fail_job = client.get("/api/sync/failures", headers=hdr).json()["failed_jobs"][0]["job_id"]
        # retry_count is already 1 after initial fail; retry twice more up to max_retries=3
        client.post(f"/api/sync/jobs/{fail_job}/retry", headers=hdr)
        client.post(f"/api/sync/jobs/{fail_job}/retry", headers=hdr)
        maxed = client.post(f"/api/sync/jobs/{fail_job}/retry", headers=hdr)
        assert maxed.status_code == 409
        coord.set_failure_hook("analytics_eda", None)

    # P1/P2: Simulate full backend restart -> v2 working dataset & LKG results persist!
    store2 = SQLiteStateStore(settings.sqlite_path)
    dm2 = CentralDataManager(settings=settings, store=store2)
    dm2.initialize()
    assert dm2._require_wq().version == 2
    assert any(dm2._require_wq().dataframe["Station"].astype(str) == "Restart Persistence Station")

    coord2 = SynchronizationCoordinator(dm2, store2)
    coord2.initialize_states()
    assert "assessments" in coord2._lkg_results

    # External dataset checksum mismatch on disk forces staleness detection on startup!
    store2.upsert_component_sync_state(
        component="purification_catalog",
        dataset_type="purification_knowledge",
        current_dataset_version=1,
        last_known_good_version=1,
        config_version="phase9-v2.0",
        status="current",
        is_stale=False,
        metadata={"input_versions": {"purification_knowledge": 1}, "input_checksums": {"purification_knowledge": "outdated-sha256"}},
    )
    coord2.initialize_states()
    st_after = coord2.get_status()
    assert "purification_catalog" in st_after["stale_components"]
    assert st_after["overall_status"] == "degraded"
    get_settings.cache_clear()
