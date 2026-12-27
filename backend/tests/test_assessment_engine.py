"""Automated tests for the four-category water-quality assessment engine."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.assessment.engine import compute_free_ammonia_mg_n


def test_assessment_categories_and_standards_endpoints():
    with TestClient(app) as client:
        r_cat = client.get("/api/assessment/categories")
        assert r_cat.status_code == 200
        cats = r_cat.json()
        assert set(cats.keys()) == {
            "drinking_water",
            "domestic_non_drinking",
            "agricultural_irrigation",
            "aquatic_life",
        }

        r_std = client.get("/api/assessment/standards")
        assert r_std.status_code == 200
        assert len(r_std.json()) >= 25


def test_four_independent_assessments_on_real_source_and_observation():
    with TestClient(app) as client:
        # Pick a Groundwater source and a Suspended sediments observation
        src_id = client.get("/api/water-quality/sources?water_type=Groundwater&page=1&page_size=1").json()["items"][0]["source_id"]

        r_assess = client.post(f"/api/assessment/source/{src_id}")
        assert r_assess.status_code == 200
        data = r_assess.json()
        assert set(data["categories"].keys()) == {
            "drinking_water",
            "domestic_non_drinking",
            "agricultural_irrigation",
            "aquatic_life",
        }
        # Domestic non-drinking uses the project-configured irrigation proxy (matching agricultural_irrigation)
        dom = data["categories"]["domestic_non_drinking"]
        irr = data["categories"]["agricultural_irrigation"]
        assert dom["assessment_status"] == irr["assessment_status"]
        assert dom["applicable_parameters_total"] == irr["applicable_parameters_total"]
        assert "proxy" in (data.get("domestic_proxy_disclaimer") or "").lower()
        assert "DRAFT" in (data.get("regulatory_use_status") or "")

        # Drinking water must distinguish acceptable vs permissible and report coverage
        dw = data["categories"]["drinking_water"]
        assert dw["applicable_parameters_total"] > 0
        assert dw["parameters_assessed"] + dw["missing_measurements"] + dw["unconfigured_criteria"] == dw["applicable_parameters_total"]

        # GET endpoint also works
        assert client.get(f"/api/assessment/source/{src_id}").status_code == 200

        # Suspended sediments row has <= 3 params -> must return Insufficient data for drinking water
        ss_obs = client.get("/api/water-quality/records?water_type=Suspended%20sediments&page=1&page_size=1").json()["items"][0]["row_index"]
        r_ss = client.post(f"/api/assessment/observation/{ss_obs}")
        assert r_ss.status_code == 200
        assert r_ss.json()["categories"]["drinking_water"]["assessment_status"] == "Insufficient data"

        # 404 on unknown source
        assert client.post("/api/assessment/source/KA-GW-UNKNOWN").status_code == 404


def test_free_ammonia_speciation_unit():
    # At pH 8.5, 25C, ~15% of total ammonia-N is un-ionized NH3-N
    nh3, used_def = compute_free_ammonia_mg_n(total_ammonia_n=10.0, ph=8.5, temp_c=None)
    assert used_def is True
    assert 1.0 < nh3 < 2.5


def test_arsenic_zero_communicates_uncertainty_not_confirmed_compliance():
    with TestClient(app) as client:
        # Malleswaram (CGWB) has Arsenic (mg/L) == 0.0 in the active dataset
        items = client.get("/api/water-quality/sources?search=Malleswaram&page=1&page_size=10").json()["items"]
        cgwb_src = next(i for i in items if i["source_agency"] == "CGWB" and "MALLESWARAM" in i["station"].upper())
        r = client.post(f"/api/assessment/source/{cgwb_src['source_id']}")
        assert r.status_code == 200
        dw = r.json()["categories"]["drinking_water"]
        arsenic_ev = next(e for e in dw["parameter_evaluations"] if e["parameter_column"] == "Arsenic (mg/L)")
        assert arsenic_ev["measured_value"] == 0.0
        assert arsenic_ev["status"] == "Qualified / Requires verification"
        assert arsenic_ev["within_acceptable"] is None
        assert arsenic_ev["within_permissible"] is None
        assert "detection" in arsenic_ev["explanation"].lower()
