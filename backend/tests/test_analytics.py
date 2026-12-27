"""Automated tests for Phase 4 Data Science, EDA, Statistics, PCA, and Analytics APIs."""

from fastapi.testclient import TestClient

from app.main import app


def test_analytics_overview_and_data_quality():
    with TestClient(app) as client:
        r_ov = client.get("/api/analytics/overview")
        assert r_ov.status_code == 200
        ov = r_ov.json()
        assert ov["dataset_version"] == 1
        assert len(ov["workflow_stages"]) == 12
        assert ov["total_observations"] == 2342
        assert "State LGD Code" not in ov["available_parameters"]
        assert "District LGD Code" not in ov["available_parameters"]
        assert "Potential of Hydrogen (pH)" in ov["available_parameters"]

        r_sc = client.get("/api/analytics/schema")
        assert r_sc.status_code == 200
        assert "State LGD Code" not in r_sc.json()["numeric_columns"]

        r_dq = client.get("/api/analytics/data-quality")
        assert r_dq.status_code == 200
        dq = r_dq.json()
        assert dq["exact_duplicate_rows"] == 0
        assert dq["unique_station_names"] == 2311
        assert dq["unique_composite_source_ids"] == 2342
        assert "DistrictName" in dq["empty_columns"]


def test_eda_distributions_and_descriptive_statistics():
    with TestClient(app) as client:
        r_dist = client.get("/api/analytics/district-distribution")
        assert r_dist.status_code == 200
        assert r_dist.json()["represented_districts_count"] == 29
        assert set(r_dist.json()["absent_districts"]) == {"Chikkaballapura", "Vijayanagara"}
        assert len(r_dist.json()["all_31_districts"]) == 31
        all_31_map = {d["district"]: d["observation_count"] for d in r_dist.json()["all_31_districts"]}
        assert all_31_map["Chikkaballapura"] == 0
        assert all_31_map["Vijayanagara"] == 0

        r_wus = client.get("/api/analytics/water-use-summary")
        assert r_wus.status_code == 200
        assert len(r_wus.json()["categories"]) == 4

        assert client.get("/api/analytics/water-type-distribution").status_code == 200
        assert client.get("/api/analytics/agency-distribution").status_code == 200

        # Parameter statistics with filtering & missingness preservation
        r_ps = client.get("/api/analytics/parameter-statistics?water_type=Suspended%20sediments")
        assert r_ps.status_code == 200
        ph_stat = next(p for p in r_ps.json()["parameters"] if p["parameter"] == "Potential of Hydrogen (pH)")
        assert ph_stat["valid_count"] == 0
        assert ph_stat["mean"] == "-"

        # District & source statistics
        assert client.get("/api/analytics/district-statistics?parameter=Potential%20of%20Hydrogen%20(pH)").status_code == 200
        sid = client.get("/api/water-quality/sources?page=1&page_size=1").json()["items"][0]["source_id"]
        assert client.get(f"/api/analytics/source-statistics?source_id={sid}").status_code == 200
        assert client.get("/api/analytics/source-statistics?source_id=INVALID").status_code == 404

        # Distribution histogram & boxplot
        r_h = client.get("/api/analytics/distributions?parameter=Potential%20of%20Hydrogen%20(pH)&water_type=Groundwater")
        assert r_h.status_code == 200
        assert len(r_h.json()["histogram"]) == 12
        assert r_h.json()["boxplot"]["iqr"] > 0

        # Data availability endpoint & Electric Conductivity display normalization + extreme value preservation
        r_av = client.get("/api/analytics/data-availability")
        assert r_av.status_code == 200
        av = r_av.json()
        assert av["total_observations"] == 2342
        assert av["total_parameters"] == 41
        assert len(av["items"]) == 41
        ec_item = next(i for i in av["items"] if i["parameter"] == "Electric Conductivity (I 1/4 S/cm)")
        assert ec_item["display_name"] == "Electric Conductivity (µS/cm)"
        assert ec_item["available_count"] + ec_item["missing_count"] == 2342

        r_all_ps = client.get("/api/analytics/parameter-statistics")
        assert r_all_ps.status_code == 200
        tc_stat = next(p for p in r_all_ps.json()["parameters"] if p["parameter"] == "Total Coliform (MPN/100mL)")
        assert tc_stat["max"] == 2665006000.0
        assert tc_stat["extreme_skew"] is True
        assert tc_stat["data_quality_note"] is not None

        # Water Quality Concerns across all 4 independent categories
        for cat in ("drinking_water", "domestic_non_drinking", "agricultural_irrigation", "aquatic_life"):
            r_c = client.get(f"/api/analytics/water-quality-concerns?category={cat}")
            assert r_c.status_code == 200
            cj = r_c.json()
            assert cj["total_observations"] == 2342
            assert len(cj["items"]) >= 1
            for item in cj["items"]:
                assert item["assessed_count"] + item["insufficient_data_count"] == 2342
                if item["criteria_configured"]:
                    assert item["exceeded_count"] + item["meeting_count"] == item["assessed_count"]
                else:
                    assert item["exceeded_count"] == 0
            if cat == "domestic_non_drinking":
                assert "proxy" in (cj.get("domestic_proxy_disclaimer") or "").lower()

        # Key Water Quality Insights (6 compact dynamic KPI insights)
        r_ins = client.get("/api/analytics/insights")
        assert r_ins.status_code == 200
        ins = r_ins.json()
        assert len(ins["insights"]) == 6
        for x in ins["insights"]:
            assert x["title"]
            assert x["metric"]
            assert x["description"]
        assert any("Bangalore Urban" in x["description"] for x in ins["insights"])


def test_correlation_feature_engineering_and_pca():
    with TestClient(app) as client:
        r_corr = client.get("/api/analytics/correlation?method=spearman&water_type=Groundwater")
        assert r_corr.status_code == 200
        assert len(r_corr.json()["heatmap_pairs"]) > 0

        r_fe = client.get("/api/analytics/feature-engineering")
        assert r_fe.status_code == 200
        assert len(r_fe.json()["feature_dictionary"]) == 5

        r_pca = client.get("/api/analytics/pca?water_type=Groundwater")
        assert r_pca.status_code == 200
        pca_data = r_pca.json()
        assert pca_data["status"] == "completed"
        assert pca_data["complete_case_rows"] == 1580
        assert len(pca_data["explained_variance_ratio"]) == 10


def test_clusters_diagnostics_model_eval_outliers_and_invalid_inputs():
    with TestClient(app) as client:
        r_cl = client.get("/api/analytics/clusters")
        assert r_cl.status_code == 200
        cl = r_cl.json()
        assert "8,598.0" in cl["silhouette_0_9630_diagnosis"]["explanation"]
        assert len(cl["silhouette_0_9630_diagnosis"]["log1p_zscore_comparison"]) == 4

        r_me = client.get("/api/analytics/model-evaluation")
        assert r_me.status_code == 200
        assert {"random_forest", "kmeans", "xgboost"}.issubset(set(r_me.json()["models"].keys()))

        r_out = client.get("/api/analytics/outliers?method=iqr&limit=20")
        assert r_out.status_code == 200
        assert len(r_out.json()["flagged_records"]) > 0

        # Parameter-specific unusual measurements, distribution, and separate regulatory check
        for param_name, expect_reg in [
            ("Potential of Hydrogen (pH)", True),
            ("Turbidity (NTU)", True),
            ("Chloride (mg/L)", True),
            ("Arsenic (mg/L)", True),
            ("Silica(mg/L)", False),
        ]:
            r_pout = client.get(f"/api/analytics/outliers?parameter={param_name}&method=iqr&limit=50")
            assert r_pout.status_code == 200
            pout = r_pout.json()
            assert pout["statistical_summary"]["valid_count"] > 0
            assert len(pout["distribution_bins"]) > 0
            if pout["flagged_records"]:
                assert "water_type" in pout["flagged_records"][0]
            assert pout["regulatory_evaluation"]["configured"] is expect_reg
            if not expect_reg:
                assert pout["regulatory_evaluation"]["message"] == "Regulatory threshold not configured"

        # Invalid parameter must return 400
        assert client.get("/api/analytics/distributions?parameter=NonExistentParam").status_code == 400

        # Dynamic schema discovery & categorical distribution endpoints
        r_sch = client.get("/api/analytics/schema")
        assert r_sch.status_code == 200
        sch = r_sch.json()
        assert sch["total_columns"] == 60
        assert sch["numeric_columns_count"] >= 40
        assert "Water_Type" in sch["categorical_columns"]

        r_cat = client.get("/api/analytics/categorical-distribution?column=Water_Type")
        assert r_cat.status_code == 200
        assert len(r_cat.json()["items"]) >= 3
        assert client.get("/api/analytics/categorical-distribution?column=MissingCol").status_code == 404


def test_dynamic_schema_adapts_to_added_and_removed_columns(tmp_path):
    """Verify schema discovery, statistics, correlation, PCA, and outliers adapt dynamically on an isolated copy."""
    import copy
    from app.config.settings import get_settings
    from app.services.data_manager import CentralDataManager
    from app.services.analytics.schema_service import SchemaDiscoveryService
    from app.services.analytics.eda_service import EDAService
    from app.services.analytics.correlation_pca_service import CorrelationPCAService
    from app.services.analytics.outlier_ml_service import OutlierAndMLAnalyticsService

    mgr = CentralDataManager(get_settings())
    mgr.initialize()
    snap = mgr._require_wq()
    df_mod = snap.dataframe.copy()

    # 1. Add a new numeric parameter column and a new categorical column
    df_mod["Custom Conductivity Index (uS)"] = df_mod["Potential of Hydrogen (pH)"] * 10.0
    df_mod["Custom Zone"] = "Zone-A"
    snap.dataframe = df_mod
    snap.parameter_columns = list(snap.parameter_columns) + ["Custom Conductivity Index (uS)"]
    snap.version = 2

    sch = SchemaDiscoveryService(mgr).discover_schema()
    assert "Custom Conductivity Index (uS)" in sch["numeric_columns"]
    assert "Custom Zone" in sch["categorical_columns"]

    cat_dist = SchemaDiscoveryService(mgr).get_categorical_distribution("Custom Zone")
    assert cat_dist["items"][0]["category"] == "Zone-A"

    stats = EDAService(mgr).get_parameter_statistics(parameter="Custom Conductivity Index (uS)")
    assert stats["parameters"][0]["valid_count"] > 0

    corr = CorrelationPCAService(mgr).get_correlation()
    assert "Custom Conductivity Index (uS)" in corr["features"]

    # 2. Remove a column and verify analytics do not crash
    df_removed = df_mod.drop(columns=["Silica(mg/L)"])
    snap.dataframe = df_removed
    snap.parameter_columns = [c for c in snap.parameter_columns if c != "Silica(mg/L)"]
    snap.version = 3

    sch2 = SchemaDiscoveryService(mgr).discover_schema()
    assert "Silica(mg/L)" not in sch2["numeric_columns"]
    assert OutlierAndMLAnalyticsService(mgr).get_outliers()["dataset_version"] == 3
    assert CorrelationPCAService(mgr).get_pca()["dataset_version"] == 3


def test_dynamic_editing_workflow_updates_analytics_and_restores(tmp_path):
    """End-to-end dynamic update test: add column + row via DataEditingService, verify analytics, then restore."""
    from app.config.settings import get_settings
    from app.main import create_app

    get_settings.cache_clear()
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "analytics_dyn.db")
    settings.working_datasets_dir = str(tmp_path / "working")
    settings.dataset_backup_dir = str(tmp_path / "backups")
    settings.jwt_secret_key = "test-analytics-dyn-secret-key-at-least-32-bytes"
    settings.bootstrap_setup_secret = "dyn-setup-secret"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""

    test_app = create_app()
    with TestClient(test_app) as client:
        client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "dyn-setup-secret",
                "username": "dyn_admin",
                "email": "dyn@test.local",
                "full_name": "Dynamic Admin",
                "password": "AdminPassword#2026!",
            },
        )
        tok = client.post(
            "/api/auth/login",
            json={"username": "dyn_admin", "password": "AdminPassword#2026!"},
        ).json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # Initial overview
        ov0 = client.get("/api/analytics/overview").json()
        assert ov0["dataset_version"] == 1
        assert ov0["total_observations"] == 2342

        # Save initial backup for restoration
        bk_id = client.post("/api/admin/backups", json={"dataset_key": "water_quality", "notes": "pre-test"}, headers=headers).json()["version_id"]

        # Add dynamic numeric column (v1 -> v2)
        r_col = client.post(
            "/api/data-management/water-quality/columns",
            json={
                "expected_version": 1,
                "column_name": "Temp Field Index",
                "description": "Temporary numeric test column",
                "data_type": "float",
                "unit": "idx",
                "parameter_category": "Physicochemical",
            },
            headers=headers,
        )
        assert r_col.status_code == 200
        col_name = r_col.json().get("column", {}).get("column_name", "Temp Field Index")

        # Add temporary observation row (v2 -> v3)
        r_row = client.post(
            "/api/data-management/water-quality/records",
            json={
                "expected_version": 2,
                "district": "Bangalore Urban",
                "water_type": "Groundwater",
                "source_agency": "CGWB",
                "station": "Temp Analytics Station",
                "latitude": 12.97,
                "longitude": 77.59,
                "measurements": {"Potential of Hydrogen (pH)": 7.3},
            },
            headers=headers,
        )
        assert r_row.status_code == 200, r_row.text

        # Analytics reflects v3, 2343 observations, 61 columns, and dynamic column in schema & availability
        ov1 = client.get("/api/analytics/overview").json()
        assert ov1["dataset_version"] == 3
        assert ov1["total_observations"] == 2343
        assert ov1["total_columns"] == 61
        sch1 = client.get("/api/analytics/schema").json()
        assert any(c["column"] == col_name for c in sch1["columns"])
        av1 = client.get("/api/analytics/data-availability").json()
        assert av1["total_observations"] == 2343
        ins1 = client.get("/api/analytics/insights").json()
        assert ins1["total_observations"] == 2343

        # Restore original state (v3 -> v4)
        r_rest = client.post(f"/api/admin/restore/{bk_id}", headers=headers)
        assert r_rest.status_code == 200
        ov2 = client.get("/api/analytics/overview").json()
        assert ov2["total_observations"] == 2342
        assert ov2["total_columns"] == 60
