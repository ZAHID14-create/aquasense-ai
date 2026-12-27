"""Tests for AquaSense AI V2 Dashboard Upgrade: Purity/Impurity scoring, PDF reports, Isolation Forest, and Enriched Alternatives."""

from fastapi.testclient import TestClient

from app.main import app


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    import base64
    import re
    import zlib

    chunks: list[str] = []
    for match in re.finditer(rb"stream[\r\n]+(.*?)endstream", pdf_bytes, re.DOTALL):
        raw = match.group(1).strip()
        data_bytes = raw
        try:
            data_bytes = base64.a85decode(raw, adobe=True)
        except Exception:
            try:
                data_bytes = base64.a85decode(raw)
            except Exception:
                data_bytes = raw
        try:
            text_stream = zlib.decompress(data_bytes).decode("latin1", errors="ignore")
        except Exception:
            text_stream = data_bytes.decode("latin1", errors="ignore")
        chunks.append("".join(re.findall(r"\(([^()]*)\)", text_stream)))
    return "\n".join(chunks)


def test_purity_and_impurity_scoring_and_pdf_report():
    with TestClient(app) as client:
        r_sources = client.get("/api/water-quality/sources?water_type=Groundwater&page=1&page_size=5")
        assert r_sources.status_code == 200
        gw_id = r_sources.json()["items"][0]["source_id"]

        # 1. Purity & Impurity Assessment
        r_assess = client.get(f"/api/assessment/source/{gw_id}")
        assert r_assess.status_code == 200
        pi = r_assess.json()["purity_and_impurity"]
        assert pi is not None
        assert pi["passed_count"] + pi["failed_count"] == pi["assessed_count"]
        if pi["score_status"] == "Computed":
            assert round(pi["purity_pct"] + pi["impurity_pct"], 1) == 100.0
            assert 0.0 <= pi["water_quality_score"] <= 100.0
        else:
            assert pi["water_quality_score"] is None

        # 2. PDF Report Generation across Groundwater, Surface water, and Suspended sediments
        sw_id = client.get("/api/water-quality/sources?search=SANKEY%20TANK&page=1&page_size=5").json()["items"][0]["source_id"]
        ss_id = client.get("/api/water-quality/sources?water_type=Suspended%20sediments&page=1&page_size=1").json()["items"][0]["source_id"]

        for sid in (gw_id, sw_id, ss_id):
            r_pdf = client.get(f"/api/reports/source/{sid}/pdf")
            assert r_pdf.status_code == 200
            assert r_pdf.headers["content-type"].startswith("application/pdf")
            assert r_pdf.content.startswith(b"%PDF-")
            assert len(r_pdf.content) > 1500
            text = _extract_pdf_text(r_pdf.content)
            for heading in (
                "A. Source Details",
                "B. Water Parameters",
                "C. Water-Quality Assessment",
                "D. Water Suitability",
                "E. Report Metadata",
            ):
                assert heading in text
            # Section ordering A -> B -> C -> D -> E
            positions = [text.index(h) for h in (
                "A. Source Details",
                "B. Water Parameters",
                "C. Water-Quality Assessment",
                "D. Water Suitability",
                "E. Report Metadata",
            )]
            assert positions == sorted(positions)
            # Removed sections must NOT appear anywhere in Water Quality Report
            assert "Drinking-Water Purification Recommendations" not in text
            assert "Water Purification Recommendations" not in text
            assert "Recommended Purification Methods" not in text
            assert "Purification Substances / Materials" not in text
            assert "Process Interactions and Treatment Sequencing" not in text
            assert "Complete Water-Quality Dataset Record" not in text
            assert "Not Available" not in text.split("B. Water Parameters")[1].split("C. Water-Quality Assessment")[0]
            assert "project-configured proxy" in text

            # 3. Separate Water Purification PDF Report (sections A-H)
            r_pur_pdf = client.get(f"/api/reports/source/{sid}/purification-pdf")
            assert r_pur_pdf.status_code == 200
            assert r_pur_pdf.headers["content-type"].startswith("application/pdf")
            assert r_pur_pdf.content.startswith(b"%PDF-")
            pur_text = _extract_pdf_text(r_pur_pdf.content)
            pur_headings = (
                "A. Source Details",
                "B. Water Parameters",
                "C. Water-Quality Assessment",
                "D. Water Suitability",
                "E. Water Purification Recommendations",
                "F. Process Interactions and Treatment Sequencing",
                "G. Safety and Post-Treatment Reassessment",
                "H. Report Metadata",
            )
            for heading in pur_headings:
                assert heading in pur_text
            assert [pur_text.index(h) for h in pur_headings] == sorted(pur_text.index(h) for h in pur_headings)
            assert "Complete Water-Quality Dataset Record" not in pur_text
            assert "AquaSense_AI_Master_Purification_Knowledge.csv" in pur_text
            if sid == sw_id:
                assert "2. Recommended Purification" in pur_text
                assert "3. Purification Substances / Materials" in pur_text
                assert "4. Treatment Mechanism" in pur_text
                assert "5. Operating Conditions" in pur_text
                assert "6. Limitations" in pur_text
                assert "7. Safety Considerations" in pur_text
                assert "8. Post-Treatment Verification" in pur_text

        # Unknown source PDFs return 404
        assert client.get("/api/reports/source/NON_EXISTENT_SOURCE_999/pdf").status_code == 404
        assert client.get("/api/reports/source/NON_EXISTENT_SOURCE_999/purification-pdf").status_code == 404


def test_isolation_forest_background_and_enriched_alternatives():
    with TestClient(app) as client:
        r_sources = client.get("/api/water-quality/sources?water_type=Groundwater&page=1&page_size=10")
        assert r_sources.status_code == 200
        gw_id = r_sources.json()["items"][0]["source_id"]

        # Isolation Forest background anomaly detection
        r_iso = client.post("/api/ai/isolation-forest", json={"source_id": gw_id})
        assert r_iso.status_code == 200
        iso_data = r_iso.json()
        assert iso_data["algorithm"] == "Isolation Forest"
        assert iso_data["status"] in {"completed", "insufficient_data"}

        # Enriched alternatives include purity_and_impurity and all_category_statuses
        r_alt = client.post(
            f"/api/alternatives/source/{gw_id}",
            json={"water_use_category": "drinking_water", "max_results": 3},
        )
        assert r_alt.status_code == 200
        alt_data = r_alt.json()
        assert "purity_and_impurity" in alt_data["selected_source"]
        assert "all_category_statuses" in alt_data["selected_source"]
        if alt_data["ranked_alternatives"]:
            first_alt = alt_data["ranked_alternatives"][0]
            assert "purity_and_impurity" in first_alt
            assert "all_category_statuses" in first_alt
            assert set(first_alt["all_category_statuses"].keys()) == {
                "drinking_water",
                "domestic_non_drinking",
                "agricultural_irrigation",
                "aquatic_life",
            }


def test_master_purification_csv_35_columns_and_recommendations():
    with TestClient(app) as client:
        # 1. Records endpoint returns 90 records and all 35 columns
        r_rec = client.get("/api/purification/records", params={"all": True})
        assert r_rec.status_code == 200
        body = r_rec.json()
        assert body["pagination"]["total_items"] == 90
        assert len(body["columns"]) == 35
        assert "Audited_File_Drinking_Water_Limit" in body["columns"]
        assert "Domestic_Bathing_Personal_Hygiene_Criterion" in body["columns"]
        assert "Drinking_Threshold_Conflict_Status" in body["columns"]
        assert "Master_Audit_Status" in body["columns"]
        assert "Domestic_Use_Criteria_Source" in body["columns"]
        assert "Irrigation_Limit_or_Guidance" in body["items"][0]["raw_values"]["Domestic_Use_Criteria_Source"]
        assert "proxy" in body["items"][0]["raw_values"]["Domestic_Use_Assessment_Status"].lower()

        # Verify all 5 drinking-threshold conflicts remain visibly flagged
        conflict_params = {
            item["raw_values"]["Parameter"]
            for item in body["items"]
            if "REVIEW REQUIRED" in str(item["raw_values"].get("Drinking_Threshold_Conflict_Status", ""))
        }
        assert conflict_params == {"Boron", "Arsenic", "Iron", "Uranium", "Mineral Oil"}

        # 2. CSV Export includes all 35 columns
        r_exp = client.get("/api/data-management/purification/export")
        assert r_exp.status_code == 200
        header_line = r_exp.text.splitlines()[0]
        assert len(header_line.split(",")) == 35

        # 3. Recommendation on a source with exceedances includes master provenance & audit fields
        r_sources = client.get("/api/water-quality/sources?page=1&page_size=20")
        assert r_sources.status_code == 200
        target_id = next(
            (s["source_id"] for s in r_sources.json()["items"] if "SANKEY TANK" in str(s["station"]).upper()),
            r_sources.json()["items"][0]["source_id"],
        )
        r_pur = client.post(
            f"/api/purification/recommendations/source/{target_id}",
            json={"water_use_category": "drinking_water", "scale": "community"},
        )
        assert r_pur.status_code == 200
        pur_json = r_pur.json()
        if pur_json["recommendations"]:
            rec0 = pur_json["recommendations"][0]
            assert "master_audit_status" in rec0
            assert "drinking_threshold_conflict_status" in rec0
            assert "proxy" in rec0["domestic_use_assessment_status"].lower()
            assert "Irrigation_Limit_or_Guidance" in rec0["domestic_use_criteria_source"]
            assert "DRAFT" in rec0["regulatory_use_status"]
            assert "Not specified" in rec0["dosage"]
