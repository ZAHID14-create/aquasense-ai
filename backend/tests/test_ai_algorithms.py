"""Automated tests for all eight AI algorithms and model status."""

from fastapi.testclient import TestClient

from app.main import app


def test_algorithms_list_has_exact_eight():
    with TestClient(app) as client:
        r = client.get("/api/ai/algorithms")
        assert r.status_code == 200
        data = r.json()
        assert data["count"] == 8
        names = [a["name"] for a in data["algorithms"]]
        assert names == [
            "Forward Chaining",
            "Bayesian Network",
            "Case-Based Reasoning",
            "Constraint Satisfaction",
            "Genetic Algorithm",
            "Random Forest",
            "K-Means",
            "XGBoost",
        ]


def test_reasoning_probabilistic_cbr_csp_and_ga():
    with TestClient(app) as client:
        src_id = client.get("/api/water-quality/sources?water_type=Groundwater&page=1&page_size=1").json()["items"][0]["source_id"]

        # 1. Forward Chaining
        r_fc = client.post("/api/ai/forward-chaining", json={"source_id": src_id})
        assert r_fc.status_code == 200
        assert r_fc.json()["status"] == "completed"
        assert len(r_fc.json()["result"]["categories"]) == 4

        # 2. Bayesian Network
        r_bn = client.post("/api/ai/bayesian-network", json={"source_id": src_id})
        assert r_bn.status_code == 200
        assert r_bn.json()["status"] == "completed"
        assert r_bn.json()["result"]["complete_case_rows_used_for_cpt"] > 100

        # 3. Case-Based Reasoning
        r_cbr = client.post("/api/ai/case-based-reasoning", json={"source_id": src_id, "top_k": 5})
        assert r_cbr.status_code == 200
        assert r_cbr.json()["status"] in {"completed", "limited"}

        # 4. Constraint Satisfaction
        r_csp = client.post("/api/ai/constraint-satisfaction", json={"source_id": src_id, "scale": "household"})
        assert r_csp.status_code == 200
        assert r_csp.json()["status"] == "completed"

        # 5. Genetic Algorithm without external cost/efficiency tables -> must return unavailable
        r_ga_unavail = client.post("/api/ai/genetic-algorithm", json={"source_id": src_id})
        assert r_ga_unavail.status_code == 200
        assert r_ga_unavail.json()["status"] == "unavailable"
        assert r_ga_unavail.json()["result"]["optimization_executed"] is False

        # 5b. Genetic Algorithm with isolated synthetic test cost/efficiency inputs
        obs_exceed = client.get("/api/water-quality/records?water_type=Surface%20water&page=1&page_size=1").json()["items"][0]["source_id"]
        r_ga_ok = client.post(
            "/api/ai/genetic-algorithm",
            json={
                "source_id": obs_exceed,
                "stage_cost_table": {"Filtration": 10.0, "RO": 50.0, "Disinfection": 15.0},
                "stage_efficiency_table": {"Filtration": 0.6, "RO": 0.95, "Disinfection": 0.9},
                "population_size": 12,
                "generations": 10,
            },
        )
        assert r_ga_ok.status_code == 200
        assert r_ga_ok.json()["status"] in {"completed", "unavailable"}


def test_ml_pipelines_rf_kmeans_xgboost_and_model_status():
    with TestClient(app) as client:
        # 6. Random Forest
        r_rf = client.post("/api/ai/random-forest", json={"target": "water_type", "compute_shap": True})
        assert r_rf.status_code == 200
        rf_res = r_rf.json()["result"]
        assert "accuracy" in rf_res["test_metrics"]
        assert len(rf_res["feature_importance_gini"]) > 0

        # 7. K-Means
        r_km = client.post("/api/ai/k-means", json={"water_type_filter": "Groundwater", "k_min": 2, "k_max": 4})
        assert r_km.status_code == 200
        km_res = r_km.json()["result"]
        assert km_res["complete_case_rows"] > 100
        assert len(km_res["cluster_profiles"]) == km_res["selected_k"]

        # 8. XGBoost
        r_xgb = client.post("/api/ai/xgboost", json={"target": "chloride_high", "compute_shap": True})
        assert r_xgb.status_code == 200
        xgb_res = r_xgb.json()["result"]
        assert "f1_weighted" in xgb_res["test_metrics"]
        assert len(xgb_res["feature_importance_gain"]) > 0

        # Model status check
        r_ms = client.get("/api/ai/model-status")
        assert r_ms.status_code == 200
        saved = r_ms.json()["saved_ml_metadata"]
        assert {"random_forest", "kmeans", "xgboost"}.issubset(set(saved.keys()))


def test_global_source_specific_ml_and_surface_water_cbr():
    with TestClient(app) as client:
        r_gw = client.get("/api/water-quality/sources?water_type=Groundwater&page=1&page_size=1")
        assert r_gw.status_code == 200
        gw_source = r_gw.json()["items"][0]

        r_sw = client.get("/api/water-quality/sources?search=SANKEY%20TANK&page=1&page_size=5")
        assert r_sw.status_code == 200
        sankey_source = next(
            item for item in r_sw.json()["items"] if "SANKEY TANK" in str(item["station"]).upper()
        )

        # Surface water CBR (SANKEY TANK) should return comparable cases and structured parameter comparisons
        r_cbr = client.post(
            "/api/ai/case-based-reasoning",
            json={"source_id": sankey_source["source_id"], "top_k": 5, "same_water_type": True},
        )
        assert r_cbr.status_code == 200
        cbr_res = r_cbr.json()["result"]
        assert len(cbr_res["similar_cases"]) > 0
        assert len(cbr_res["similar_cases"][0]["parameter_comparisons"]) > 0

        # Random Forest source_prediction for both Groundwater and Surface water
        for src in (gw_source, sankey_source):
            r_rf = client.post(
                "/api/ai/random-forest",
                json={"target": "water_type", "compute_shap": True, "source_id": src["source_id"]},
            )
            assert r_rf.status_code == 200
            pred = r_rf.json()["result"]["source_prediction"]
            assert pred["station"] == src["station"]
            assert "predicted_class" in pred
            assert pred["available_features_count"] > 0

        # XGBoost source_prediction for both Groundwater and Surface water
        for src in (gw_source, sankey_source):
            r_xgb = client.post(
                "/api/ai/xgboost",
                json={"target": "chloride_high", "compute_shap": True, "source_id": src["source_id"]},
            )
            assert r_xgb.status_code == 200
            pred = r_xgb.json()["result"]["source_prediction"]
            assert pred["station"] == src["station"]
            assert "predicted_class" in pred

        # K-Means source_cluster_assignment: Groundwater assigns a cluster; Surface water reports insufficient_data honestly
        r_km_gw = client.post(
            "/api/ai/k-means",
            json={"water_type_filter": "Groundwater", "k_min": 2, "k_max": 4, "source_id": gw_source["source_id"]},
        )
        assert r_km_gw.status_code == 200
        km_gw = r_km_gw.json()["result"]["source_cluster_assignment"]
        assert km_gw["station"] == gw_source["station"]
        assert km_gw["assignment_status"] == "assigned"
        assert "assigned_cluster_id" in km_gw
        assert len(km_gw["parameter_comparisons"]) > 0

        r_km_sw = client.post(
            "/api/ai/k-means",
            json={"water_type_filter": "Groundwater", "k_min": 2, "k_max": 4, "source_id": sankey_source["source_id"]},
        )
        assert r_km_sw.status_code == 200
        km_sw = r_km_sw.json()["result"]["source_cluster_assignment"]
        assert km_sw["station"] == sankey_source["station"]
        assert km_sw["assignment_status"] == "insufficient_data"
