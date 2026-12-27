"""Automated tests for Phase 6 Purification Recommendations & Alternative Water Sources."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.alternatives.haversine import haversine_km


def test_haversine_distance_calculation():
    # Bangalore (12.9716, 77.5946) to Mysore (12.2958, 76.6394) ~ 127-129 km
    d = haversine_km(12.9716, 77.5946, 12.2958, 76.6394)
    assert 125.0 <= d <= 132.0
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0


def test_purification_recommendations_and_methods_endpoints():
    with TestClient(app) as client:
        r_m = client.get("/api/purification/methods")
        assert r_m.status_code == 200
        assert r_m.json()["total_methods"] == 90

        # Find a source that exceeds drinking_water criteria
        map_items = client.get("/api/water-quality/map-sources").json()["items"]
        exceeded_src = next(i for i in map_items if i["category_statuses"]["drinking_water"] == "Exceeds configured criteria")
        sid = exceeded_src["source_id"]

        r_rec = client.post(
            f"/api/purification/recommendations/source/{sid}",
            json={"water_use_category": "drinking_water", "scale": "household"},
        )
        assert r_rec.status_code == 200
        rec = r_rec.json()
        assert rec["source_id"] == sid
        assert len(rec["recommendations"]) >= 1
        first_item = rec["recommendations"][0]
        assert "Not specified in supplied reference" in first_item["dosage"]
        assert "Not specified in supplied reference" in first_item["contact_time"]
        assert "Not specified in supplied reference" in first_item["expected_removal_efficiency"]

        # Retrieve cached recommendation by ID
        rec_id = rec["recommendation_id"]
        r_get = client.get(f"/api/purification/recommendations/{rec_id}")
        assert r_get.status_code == 200
        assert r_get.json()["recommendation_id"] == rec_id

        # Domestic non-drinking evaluates independently using project-configured irrigation proxy
        r_irr = client.post(
            f"/api/purification/recommendations/source/{sid}",
            json={"water_use_category": "agricultural_irrigation", "scale": "community"},
        )
        r_dom = client.post(
            f"/api/purification/recommendations/source/{sid}",
            json={"water_use_category": "domestic_non_drinking", "scale": "community"},
        )
        assert r_dom.status_code == 200
        assert r_dom.json()["assessment_status"] == r_irr.json()["assessment_status"]
        assert "proxy" in (r_dom.json().get("domestic_proxy_disclaimer") or "").lower()

        # Observation recommendation & 404 handling
        assert client.post("/api/purification/recommendations/observation/0").status_code == 200
        assert client.post("/api/purification/recommendations/source/KA-GW-MISSING").status_code == 404


def test_alternative_sources_same_district_and_no_better_alternative():
    with TestClient(app) as client:
        assert client.get("/api/alternatives/categories").status_code == 200

        map_items = client.get("/api/water-quality/map-sources").json()["items"]
        blru_exceeded = next(
            i for i in map_items
            if i["district"] == "Bangalore Urban" and i["category_statuses"]["drinking_water"] == "Exceeds configured criteria"
        )
        r_alt = client.post(
            f"/api/alternatives/source/{blru_exceeded['source_id']}",
            json={"water_use_category": "drinking_water", "max_results": 5},
        )
        assert r_alt.status_code == 200
        alt_data = r_alt.json()
        assert alt_data["same_district_restricted"] is True
        assert alt_data["district"] == "Bangalore Urban"
        # Every ranked alternative must strictly belong to Bangalore Urban, meet criteria (GREEN), and be sorted by nearest distance
        prev_dist = -1.0
        for idx, cand in enumerate(alt_data["ranked_alternatives"], start=1):
            assert cand["rank"] == idx
            assert cand["district"] == "Bangalore Urban"
            assert cand["assessment_status"] == "Meets configured criteria"
            assert cand["distance_km"] is not None and cand["distance_km"] >= prev_dist
            prev_dist = cand["distance_km"]
            assert cand["sampling_date"] is None

        # Map & comparison endpoints
        assert client.get(f"/api/alternatives/source/{blru_exceeded['source_id']}/map").status_code == 200
        assert client.get(f"/api/alternatives/source/{blru_exceeded['source_id']}/comparison").status_code == 200

        # Yadgir has only 1 source -> must return explicit no-alternative message
        yadgir_src = next(i for i in map_items if i["district"] == "Yadgir")
        r_yad = client.post(
            f"/api/alternatives/source/{yadgir_src['source_id']}",
            json={"water_use_category": "drinking_water"},
        )
        assert r_yad.status_code == 200
        assert r_yad.json()["ranked_alternatives"] == []
        assert (
            r_yad.json()["message"]
            == "No nearby alternative sources meet the configured suitability criteria for this water-use category in the selected district."
        )

        # Domestic Non-Drinking, Agricultural Irrigation, & Aquatic Life categories work independently
        for cat in ("domestic_non_drinking", "agricultural_irrigation", "aquatic_life"):
            r_cat = client.post(
                f"/api/alternatives/source/{blru_exceeded['source_id']}",
                json={"water_use_category": cat, "max_results": 5},
            )
            assert r_cat.status_code == 200
            for c in r_cat.json()["ranked_alternatives"]:
                assert c["district"] == "Bangalore Urban"
                assert c["source_id"] != blru_exceeded["source_id"]

        # Insufficient-data source -> independently assessed candidates with limitation note
        insuff = next(
            (i for i in map_items if i["category_statuses"]["drinking_water"] == "Insufficient data"),
            None,
        )
        if insuff is not None:
            r_ins = client.post(
                f"/api/alternatives/source/{insuff['source_id']}",
                json={"water_use_category": "drinking_water", "max_results": 5},
            )
            assert r_ins.status_code == 200
            for c in r_ins.json()["ranked_alternatives"]:
                assert c["district"] == insuff["district"]
                assert any("insufficient data" in lim.lower() for lim in c["limitations"])

        # Missing coordinates & suspicious distance unit check via service
        from app.services.alternatives.alternative_service import AlternativeSourceService

        assert AlternativeSourceService._has_valid_coords({"coordinate_valid": False, "latitude": None, "longitude": None}) is False
        assert AlternativeSourceService._has_valid_coords({"coordinate_valid": True, "latitude": 12.97, "longitude": 77.59}) is True
        # Two points > 150 km apart (Bangalore to Belgaum ~425 km)
        assert haversine_km(12.9716, 77.5946, 15.8497, 74.4977) > 150.0


def test_sankey_tank_distance_first_and_green_only_filtering():
    with TestClient(app) as client:
        r_sw = client.get("/api/water-quality/sources?search=SANKEY%20TANK&page=1&page_size=5")
        assert r_sw.status_code == 200
        sankey = next(
            item for item in r_sw.json()["items"] if "SANKEY TANK" in str(item["station"]).upper()
        )
        assert sankey["district"] == "Bangalore Urban"
        sid = sankey["source_id"]

        eligible_by_cat = {}
        for cat in ("drinking_water", "domestic_non_drinking", "agricultural_irrigation", "aquatic_life"):
            r_alt = client.post(
                f"/api/alternatives/source/{sid}",
                json={"water_use_category": cat, "max_results": 10},
            )
            assert r_alt.status_code == 200
            alt_json = r_alt.json()
            cands = alt_json["ranked_alternatives"]
            eligible_by_cat[cat] = [c["source_id"] for c in cands]

            # Strict Bangalore Urban + GREEN only + ascending distance + excluded SANKEY TANK
            dists = [c["distance_km"] for c in cands]
            assert dists == sorted(dists)
            for idx, c in enumerate(cands, start=1):
                assert c["rank"] == idx
                assert c["district"] == "Bangalore Urban"
                assert c["source_id"] != sid
                assert c["assessment_status"] == "Meets configured criteria"
                assert c["coordinate_valid"] is True
                assert c["distance_km"] is not None

            # Verify map endpoint matches table identically
            r_map = client.get(f"/api/alternatives/source/{sid}/map", params={"water_use_category": cat, "max_results": 10})
            assert r_map.status_code == 200
            map_ids = [m["source_id"] for m in r_map.json()["alternative_markers"]]
            assert map_ids == eligible_by_cat[cat]

        assert eligible_by_cat["domestic_non_drinking"] == eligible_by_cat["agricultural_irrigation"]
