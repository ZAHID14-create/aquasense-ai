"""Integration tests for all Phase 2 FastAPI endpoints."""

from fastapi.testclient import TestClient

from app.main import app


def test_system_endpoints():
    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        body = r_health.json()
        assert body["status"] == "ok"
        assert body["datasets_loaded"] is True

        r_status = client.get("/api/system/status")
        assert r_status.status_code == 200
        st = r_status.json()
        assert st["total_sources"] == 2342
        assert st["total_purification_standards"] == 90


def test_water_quality_endpoints_pagination_filtering_and_source_detail():
    with TestClient(app) as client:
        r_sum = client.get("/api/water-quality/summary")
        assert r_sum.status_code == 200
        assert r_sum.json()["total_rows"] == 2342

        # Pagination + district filter
        r_rec = client.get("/api/water-quality/records?district=Bangalore%20Urban&page=1&page_size=10")
        assert r_rec.status_code == 200
        rec_data = r_rec.json()
        assert rec_data["pagination"]["total_items"] == 142
        assert len(rec_data["items"]) == 10
        assert all(item["district"] == "Bangalore Urban" for item in rec_data["items"])

        # Sources list & detail lookup
        r_src = client.get("/api/water-quality/sources?search=Begur&page=1&page_size=10")
        assert r_src.status_code == 200
        src_items = r_src.json()["items"]
        assert len(src_items) == 4  # 3 'Begur' groundwater + 1 'BEGUR TANK' surface water
        assert sum(1 for s in src_items if s["station"] == "Begur") == 3
        first_sid = src_items[0]["source_id"]

        r_det = client.get(f"/api/water-quality/sources/{first_sid}")
        assert r_det.status_code == 200
        assert r_det.json()["source"]["source_id"] == first_sid
        assert len(r_det.json()["observations"]) == 1

        # 404 on unknown source_id
        r_404 = client.get("/api/water-quality/sources/KA-GW-DOESNOTEXIST")
        assert r_404.status_code == 404

        # Districts and parameters (all 31 Karnataka districts including Chikkaballapura & Vijayanagara)
        r_dist = client.get("/api/water-quality/districts")
        assert r_dist.status_code == 200
        dist_list = r_dist.json()
        assert len(dist_list) == 31
        dist_map = {d["district"]: d for d in dist_list}
        assert "Chikkaballapura" in dist_map
        assert "Vijayanagara" in dist_map
        assert dist_map["Chikkaballapura"]["total_records"] == 0
        assert dist_map["Vijayanagara"]["total_records"] == 0

        # Filtering by a district with 0 observations returns an empty list, not an error
        r_empty_src = client.get("/api/water-quality/sources?district=Chikkaballapura")
        assert r_empty_src.status_code == 200
        assert r_empty_src.json()["pagination"]["total_items"] == 0
        assert r_empty_src.json()["items"] == []

        r_empty_rec = client.get("/api/water-quality/records?district=Vijayanagara")
        assert r_empty_rec.status_code == 200
        assert r_empty_rec.json()["pagination"]["total_items"] == 0
        assert r_empty_rec.json()["items"] == []
        assert len(r_empty_rec.json()["columns"]) == 60

        r_chk_rec = client.get("/api/water-quality/records?district=Chikkaballapura")
        assert r_chk_rec.status_code == 200
        assert r_chk_rec.json()["pagination"]["total_items"] == 0
        assert len(r_chk_rec.json()["columns"]) == 60

        r_full_rec = client.get("/api/water-quality/records?page=1&page_size=2")
        assert r_full_rec.status_code == 200
        assert len(r_full_rec.json()["columns"]) == 60
        assert set(r_full_rec.json()["columns"]).issubset(set(r_full_rec.json()["items"][0]["raw_values"].keys()))

        # Continuous unpaginated retrieval (all=true) returns all 2,342 observations and 142 for Bangalore Urban
        r_all_rec = client.get("/api/water-quality/records?all=true")
        assert r_all_rec.status_code == 200
        assert r_all_rec.json()["pagination"]["total_pages"] == 1
        assert len(r_all_rec.json()["items"]) == 2342
        assert len(r_all_rec.json()["columns"]) == 60

        r_blr_rec = client.get("/api/water-quality/records?all=true&district=Bangalore%20Urban")
        assert r_blr_rec.status_code == 200
        assert r_blr_rec.json()["pagination"]["total_items"] == 142
        assert len(r_blr_rec.json()["items"]) == 142

        r_params = client.get("/api/water-quality/parameters")
        assert r_params.status_code == 200
        assert len(r_params.json()) == 41

        r_map = client.get("/api/water-quality/map-sources")
        assert r_map.status_code == 200
        map_data = r_map.json()
        assert map_data["total_observations"] == 2342
        assert map_data["unique_station_names"] == 2311
        assert map_data["unique_composite_sources"] == 2342
        assert map_data["excluded_invalid_coordinates_count"] == 0
        assert len(map_data["items"]) == 2342
        assert "drinking_water" in map_data["items"][0]["category_statuses"]


def test_purification_and_data_management_endpoints():
    with TestClient(app) as client:
        r_psum = client.get("/api/purification/summary")
        assert r_psum.status_code == 200
        assert r_psum.json()["total_records"] == 90
        assert "project-configured irrigation proxy" in r_psum.json()["domestic_display_policy"].lower()

        r_prec = client.get("/api/purification/records?search=Arsenic&page=1&page_size=10")
        assert r_prec.status_code == 200
        prec_json = r_prec.json()
        assert prec_json["pagination"]["total_items"] >= 1
        assert len(prec_json["columns"]) == 35
        assert "row_index" in prec_json["items"][0]
        assert set(prec_json["columns"]).issubset(set(prec_json["items"][0]["raw_values"].keys()))

        # Public read-only exports must succeed and exclude synthetic _source_id / KA-GW- / KA-SW-
        r_wq_csv = client.get("/api/data-management/water-quality/export?format=csv")
        assert r_wq_csv.status_code == 200
        assert "_source_id" not in r_wq_csv.text
        assert "KA-GW-" not in r_wq_csv.text
        assert "KA-SW-" not in r_wq_csv.text

        # District-filtered CSV export contains only that district's records (142 for Bangalore Urban + 1 header)
        r_wq_blr_csv = client.get("/api/data-management/water-quality/export?format=csv&district=Bangalore%20Urban")
        assert r_wq_blr_csv.status_code == 200
        blr_lines = [ln for ln in r_wq_blr_csv.text.splitlines() if ln.strip()]
        assert len(blr_lines) == 143
        assert "Bangalore Urban" in blr_lines[1]
        assert "_source_id" not in r_wq_blr_csv.text

        r_wq_xlsx = client.get("/api/data-management/water-quality/export?format=xlsx")
        assert r_wq_xlsx.status_code == 200
        assert len(r_wq_xlsx.content) > 1000

        r_p_exp = client.get("/api/data-management/purification/export")
        assert r_p_exp.status_code == 200
        assert "_source_id" not in r_p_exp.text

        # Public users cannot modify datasets via direct API requests
        assert client.post("/api/data-management/water-quality/records", json={}).status_code == 401
        assert client.patch("/api/data-management/water-quality/records/0", json={}).status_code == 401
        assert client.post("/api/data-management/purification/records", json={}).status_code == 401

        r_ppar = client.get("/api/purification/parameters")
        assert r_ppar.status_code == 200
        assert len(r_ppar.json()) == 90

        r_dstat = client.get("/api/data/status")
        assert r_dstat.status_code == 200
        assert len(r_dstat.json()["datasets"]) == 2

        r_dver = client.get("/api/data/versions")
        assert r_dver.status_code == 200
        assert len(r_dver.json()) >= 2

        r_dval = client.get("/api/data/validation-report")
        assert r_dval.status_code == 200
        assert r_dval.json()["water_quality_report"]["passed"] is True
        assert r_dval.json()["purification_report"]["passed"] is True


def test_security_and_error_handling():
    with TestClient(app) as client:
        # Public write methods must not be allowed
        assert client.post("/api/water-quality/records", json={}).status_code == 405
        # Invalid pagination must return 422
        assert client.get("/api/water-quality/records?page=0").status_code == 422
        # No internal Windows username or absolute path leaked in data status
        text = client.get("/api/data/status").text
        assert "MOHAMED ZAHIDULLA" not in text
        assert "C:\\" not in text
