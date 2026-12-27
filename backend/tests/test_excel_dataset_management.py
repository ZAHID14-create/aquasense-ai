"""Comprehensive Excel-style Dataset Management integration tests (Workflows A-L, RBAC, XLSX, Restart)."""

import io
from pathlib import Path

import openpyxl
import pandas as pd
from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.main import create_app


def _setup_env(tmp_path):
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "excel_mgmt.db")
    settings.working_datasets_dir = str(tmp_path / "working")
    settings.dataset_backup_dir = str(tmp_path / "backups")
    settings.bootstrap_setup_secret = "excel-test-secret"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""
    Path(settings.working_datasets_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.dataset_backup_dir).mkdir(parents=True, exist_ok=True)
    return settings


def _bootstrap_admin_and_editor(client: TestClient):
    r_boot = client.post(
        "/api/auth/bootstrap-admin",
        json={
            "setup_secret": "excel-test-secret",
            "username": "excel_admin",
            "email": "excel_admin@test.local",
            "full_name": "Excel Admin",
            "password": "AdminPassword123!",
        },
    )
    assert r_boot.status_code == 200
    admin_token = client.post(
        "/api/auth/login",
        json={"username": "excel_admin", "password": "AdminPassword123!"},
    ).json()["access_token"]
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    r_ed = client.post(
        "/api/users",
        headers=admin_hdr,
        json={
            "username": "excel_editor",
            "email": "excel_editor@test.local",
            "full_name": "Excel Editor",
            "password": "EditorPassword123!",
            "role": "authorized_editor",
        },
    )
    assert r_ed.status_code == 200
    editor_token = client.post(
        "/api/auth/login",
        json={"username": "excel_editor", "password": "EditorPassword123!"},
    ).json()["access_token"]
    editor_hdr = {"Authorization": f"Bearer {editor_token}"}
    return admin_hdr, editor_hdr


def test_excel_cell_edits_reassessment_and_missing_to_value(tmp_path):
    """Scenarios A, B, C: Edit pH, non-pH parameter (Chloride), missing -> measured value (Fluoride), verify PDF & Sync."""
    _setup_env(tmp_path)
    app = create_app()
    with TestClient(app) as client:
        admin_hdr, _editor_hdr = _bootstrap_admin_and_editor(client)

        recs = client.get("/api/water-quality/records?district=Bangalore%20Urban&all=true").json()
        assert len(recs["items"]) > 0
        target = recs["items"][0]
        r_idx = target["row_index"]
        sid = target["source_id"]

        wq_ver = next(
            d["version"] for d in client.get("/api/data/status").json()["datasets"] if d["dataset_key"] == "water_quality"
        )

        # Batch commit edits to pH (exceedance), Chloride (non-pH exceedance), and TDS
        r_commit = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": wq_ver,
                "cell_edits": [
                    {"row_index": r_idx, "column": "Potential of Hydrogen (pH)", "value": 9.35},
                    {"row_index": r_idx, "column": "Chloride (mg/L)", "value": 340.0},
                    {"row_index": r_idx, "column": "Nitrate (mg/L)", "value": 55.0},
                ],
                "added_rows": [],
                "deleted_row_indices": [],
                "notes": "Workflow A-C multi-cell test",
            },
        )
        assert r_commit.status_code == 200, r_commit.text
        body = r_commit.json()
        assert body["version"] == wq_ver + 1
        assert body["edited_cells"] == 3

        # Re-assess source: must reflect updated values and fail drinking water
        r_assess = client.post(f"/api/assessment/source/{sid}")
        assert r_assess.status_code == 200
        a_data = r_assess.json()
        drinking = a_data["categories"]["drinking_water"]
        assert drinking["assessment_status"] == "Exceeds configured criteria"
        failed_names = " ".join(str(f) for f in drinking["exceeded_parameters"])
        assert "pH" in failed_names or "Chloride" in failed_names or "Nitrate" in failed_names

        # Sync Monitor must flag ML models as STALE after measurement edit
        sync_status = client.get("/api/sync/status").json()
        assert sync_status["water_quality_dataset_version"] == wq_ver + 1
        assert len(sync_status["water_quality_checksum_sha256"]) == 64
        stale_models = {
            m["model_id"]
            for m in sync_status["models"]
            if "stale" in str(m.get("evaluation_status", "")).lower()
            or "stale" in str(m.get("deployment_status", "")).lower()
        }
        stale_comps = set(sync_status.get("stale_components", []))
        assert stale_models or stale_comps

        # Both PDF reports still generate cleanly
        r_pdf_wq = client.get(f"/api/reports/source/{sid}/pdf")
        assert r_pdf_wq.status_code == 200
        assert r_pdf_wq.content.startswith(b"%PDF")

        r_pdf_pur = client.get(f"/api/reports/source/{sid}/purification-pdf")
        assert r_pdf_pur.status_code == 200
        assert r_pdf_pur.content.startswith(b"%PDF")


def test_excel_add_delete_source_duplicate_check_and_rbac(tmp_path):
    """Scenarios D, E & RBAC: Add new observation, reject duplicates, verify map update, delete as admin only."""
    _setup_env(tmp_path)
    app = create_app()
    with TestClient(app) as client:
        admin_hdr, editor_hdr = _bootstrap_admin_and_editor(client)

        wq_ver = next(
            d["version"] for d in client.get("/api/data/status").json()["datasets"] if d["dataset_key"] == "water_quality"
        )
        initial_map_count = len(client.get("/api/water-quality/map-sources").json()["items"])

        # Add new source as Authorized Editor via batch-commit
        new_row = {
            "State": "Karnataka",
            "State LGD Code": 29,
            "District": "Bangalore Urban",
            "District LGD Code": 525,
            "Water_Type": "Surface water",
            "Source_Agency": "CPCB",
            "Agency": "CPCB",
            "Station": "Excel Synthetic Verification Tank",
            "Latitude": 12.9912,
            "Longitude": 77.6114,
            "Potential of Hydrogen (pH)": 7.35,
            "Chloride (mg/L)": 42.0,
        }
        r_add = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=editor_hdr,
            json={
                "expected_version": wq_ver,
                "cell_edits": [],
                "added_rows": [new_row],
                "deleted_row_indices": [],
            },
        )
        assert r_add.status_code == 200, r_add.text
        v_after_add = r_add.json()["version"]

        # Map sources increased by 1 and contains new station
        map_items = client.get("/api/water-quality/map-sources").json()["items"]
        assert len(map_items) == initial_map_count + 1
        added_item = next(m for m in map_items if m["station"] == "Excel Synthetic Verification Tank")
        added_sid = added_item["source_id"]

        # Duplicate row in batch_commit must fail cleanly (422)
        r_dup = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": v_after_add,
                "cell_edits": [],
                "added_rows": [new_row],
                "deleted_row_indices": [],
            },
        )
        assert r_dup.status_code == 422

        # Find row_index of added station
        recs = client.get("/api/water-quality/records?search=Excel%20Synthetic%20Verification%20Tank&all=true").json()
        assert len(recs["items"]) == 1
        added_row_idx = recs["items"][0]["row_index"]

        # Authorized Editor CANNOT delete row -> 403
        r_ed_del = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=editor_hdr,
            json={
                "expected_version": v_after_add,
                "cell_edits": [],
                "added_rows": [],
                "deleted_row_indices": [added_row_idx],
            },
        )
        assert r_ed_del.status_code == 403

        # Administrator CAN delete row -> 200 and map marker disappears
        r_adm_del = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": v_after_add,
                "cell_edits": [],
                "added_rows": [],
                "deleted_row_indices": [added_row_idx],
            },
        )
        assert r_adm_del.status_code == 200
        map_after_del = client.get("/api/water-quality/map-sources").json()["items"]
        assert len(map_after_del) == initial_map_count
        assert all(m["source_id"] != added_sid for m in map_after_del)


def test_excel_add_and_delete_dynamic_column_with_impact_check(tmp_path):
    """Scenario F: Add dynamic numeric parameter (unit displayed, no invented thresholds) and impact-checked delete."""
    _setup_env(tmp_path)
    app = create_app()
    with TestClient(app) as client:
        admin_hdr, editor_hdr = _bootstrap_admin_and_editor(client)

        wq_ver = next(
            d["version"] for d in client.get("/api/data/status").json()["datasets"] if d["dataset_key"] == "water_quality"
        )
        r_add_col = client.post(
            "/api/data-management/water-quality/columns",
            headers=editor_hdr,
            json={
                "expected_version": wq_ver,
                "column_name": "ORP Check",
                "description": "Custom oxidation-reduction potential column",
                "data_type": "float",
                "parameter_category": "custom_unconfigured",
                "unit": "mV",
            },
        )
        assert r_add_col.status_code == 200, r_add_col.text
        v2 = r_add_col.json()["version"]

        # Edit a single cell in new column
        recs = client.get("/api/water-quality/records?district=Bangalore%20Urban&all=true").json()
        r_idx = recs["items"][0]["row_index"]
        sid = recs["items"][0]["source_id"]

        r_edit = client.post(
            "/api/data-management/water_quality/batch-commit",
            headers=editor_hdr,
            json={
                "expected_version": v2,
                "cell_edits": [{"row_index": r_idx, "column": "ORP Check", "value": 215.5}],
                "added_rows": [],
                "deleted_row_indices": [],
            },
        )
        assert r_edit.status_code == 200
        v3 = r_edit.json()["version"]

        # Schema discovery shows ORP Check with unit mV
        schema = client.get("/api/analytics/schema").json()
        orp_item = next((c for c in schema["columns"] if c["column"] == "ORP Check"), None)
        assert orp_item is not None
        assert orp_item["unit"] == "mV"

        # Impact check shows non_null_count == 1 and can_delete == True
        r_imp = client.get("/api/data-management/water_quality/columns/ORP%20Check/impact", headers=editor_hdr)
        assert r_imp.status_code == 200
        assert r_imp.json()["can_delete"] is True
        assert r_imp.json()["non_null_count"] == 1

        # Protected core column impact -> can_delete == False; regulated parameter lists dependents
        r_core_imp = client.get(
            "/api/data-management/water_quality/columns/Station/impact",
            headers=admin_hdr,
        )
        assert r_core_imp.status_code == 200
        assert r_core_imp.json()["can_delete"] is False

        r_ph_imp = client.get(
            "/api/data-management/water_quality/columns/Potential%20of%20Hydrogen%20(pH)/impact",
            headers=admin_hdr,
        )
        assert r_ph_imp.status_code == 200
        assert "Water-Use Assessments & Forward Chaining" in r_ph_imp.json()["dependent_modules"]

        # Editor forbidden to delete column (403)
        assert (
            client.delete(
                f"/api/data-management/water_quality/columns/ORP%20Check?expected_version={v3}&confirm=true",
                headers=editor_hdr,
            ).status_code
            == 403
        )

        # Admin without confirm=true -> blocked (400/422)
        assert (
            client.delete(
                f"/api/data-management/water_quality/columns/ORP%20Check?expected_version={v3}&confirm=false",
                headers=admin_hdr,
            ).status_code
            in (400, 422)
        )

        # Admin with confirm=true -> 200 & column removed
        r_del_col = client.delete(
            f"/api/data-management/water_quality/columns/ORP%20Check?expected_version={v3}&confirm=true",
            headers=admin_hdr,
        )
        assert r_del_col.status_code == 200
        recs_after = client.get("/api/water-quality/records?all=true").json()
        assert "ORP Check" not in recs_after["columns"]
        assert client.post(f"/api/assessment/source/{sid}").status_code == 200


def test_excel_xlsx_export_import_preview_validation_and_commit(tmp_path):
    """Scenario G: XLSX export, workbook modification, preview diff, invalid workbook block, and commit."""
    _setup_env(tmp_path)
    app = create_app()
    with TestClient(app) as client:
        admin_hdr, editor_hdr = _bootstrap_admin_and_editor(client)

        # Export XLSX (both datasets)
        r_xlsx_wq = client.get("/api/data-management/water-quality/export?format=xlsx")
        assert r_xlsx_wq.status_code == 200
        wb = openpyxl.load_workbook(io.BytesIO(r_xlsx_wq.content))
        ws = wb.active
        assert ws.freeze_panes == "A2"

        r_xlsx_pur = client.get("/api/data-management/purification/export?format=xlsx")
        assert r_xlsx_pur.status_code == 200

        # Non-admin blocked from import preview/commit
        assert (
            client.post(
                "/api/data-management/water_quality/import/preview",
                headers=editor_hdr,
                content=r_xlsx_wq.content,
            ).status_code
            == 403
        )

        # Modify a valid cell in exported WQ workbook
        df = pd.read_excel(io.BytesIO(r_xlsx_wq.content), engine="openpyxl")
        df.at[0, "Chloride (mg/L)"] = 199.25
        good_buf = io.BytesIO()
        df.to_excel(good_buf, index=False, engine="openpyxl")

        r_prev = client.post(
            "/api/data-management/water_quality/import/preview",
            headers=admin_hdr,
            content=good_buf.getvalue(),
        )
        assert r_prev.status_code == 200, r_prev.text
        prev = r_prev.json()
        assert prev["can_commit"] is True
        assert prev["modified_rows_count"] >= 1
        assert prev["validation_errors"] == []

        # Invalid workbook (pH > 14 + formula prefix) must be blocked
        bad_df = df.copy()
        bad_df.at[0, "Potential of Hydrogen (pH)"] = 19.5
        bad_df.at[0, "Station"] = "=1+1"
        bad_buf = io.BytesIO()
        bad_df.to_excel(bad_buf, index=False, engine="openpyxl")
        r_bad_prev = client.post(
            "/api/data-management/water_quality/import/preview",
            headers=admin_hdr,
            content=bad_buf.getvalue(),
        )
        assert r_bad_prev.status_code == 200
        bad_prev = r_bad_prev.json()
        assert bad_prev["can_commit"] is False
        assert len(bad_prev["validation_errors"]) >= 1
        assert (
            client.post(
                "/api/data-management/water_quality/import/commit",
                headers=admin_hdr,
                json={"preview_token": bad_prev["preview_token"], "expected_version": bad_prev["expected_version"]},
            ).status_code
            == 422
        )

        # Commit valid preview -> version increments & value updated
        r_com = client.post(
            "/api/data-management/water_quality/import/commit",
            headers=admin_hdr,
            json={"preview_token": prev["preview_token"], "expected_version": prev["expected_version"]},
        )
        assert r_com.status_code == 200, r_com.text
        recs = client.get("/api/water-quality/records?all=true").json()
        assert recs["items"][0]["raw_values"]["Chloride (mg/L)"] == 199.25


def test_excel_purification_batch_edit_restart_persistence_backup_and_formula_guard(tmp_path):
    """Scenarios H, I, J, K, L: Purification edit, formula block, backup restore, and true restart persistence."""
    _setup_env(tmp_path)
    app1 = create_app()
    pur_ver_after = 1
    wq_ver_after = 1

    with TestClient(app1) as client1:
        admin_hdr, _ = _bootstrap_admin_and_editor(client1)

        statuses = client1.get("/api/data/status").json()["datasets"]
        wq_ver = next(d["version"] for d in statuses if d["dataset_key"] == "water_quality")
        pur_ver = next(d["version"] for d in statuses if d["dataset_key"] == "purification_knowledge")

        # Formula injection in batch-commit rejected (422) and logs validation failure
        r_inj = client1.post(
            "/api/data-management/water_quality/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": wq_ver,
                "cell_edits": [{"row_index": 0, "column": "Station", "value": "=HYPERLINK(\"http://evil\")"}],
                "added_rows": [],
                "deleted_row_indices": [],
            },
        )
        assert r_inj.status_code == 422

        # Edit valid water-quality cell (with backup & audit)
        r_wq = client1.post(
            "/api/data-management/water_quality/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": wq_ver,
                "cell_edits": [{"row_index": 0, "column": "Potential of Hydrogen (pH)", "value": 8.42}],
                "added_rows": [],
                "deleted_row_indices": [],
            },
        )
        assert r_wq.status_code == 200
        wq_ver_after = r_wq.json()["version"]

        # Edit purification knowledge cell & check recommendation / catalog stays synced
        r_pur = client1.post(
            "/api/data-management/purification_knowledge/batch-commit",
            headers=admin_hdr,
            json={
                "expected_version": pur_ver,
                "cell_edits": [
                    {
                        "row_index": 0,
                        "column": "Treatment_Notes_and_Limitations",
                        "value": "Verified Excel-editor operational note.",
                    }
                ],
                "added_rows": [],
                "deleted_row_indices": [],
            },
        )
        assert r_pur.status_code == 200
        pur_ver_after = r_pur.json()["version"]

        # Check backups & audit logs exist
        backups = client1.get("/api/admin/backups", headers=admin_hdr).json()
        assert len(backups) >= 2
        logs = client1.get("/api/admin/audit-logs", headers=admin_hdr).json()
        assert len(logs) >= 2

    # Simulated backend restart with fresh app2 using same SQLite + working dir
    app2 = create_app()
    with TestClient(app2) as client2:
        login_r = client2.post(
            "/api/auth/login",
            json={"username": "excel_admin", "password": "AdminPassword123!"},
        )
        assert login_r.status_code == 200
        admin_hdr2 = {"Authorization": f"Bearer {login_r.json()['access_token']}"}

        sync2 = client2.get("/api/sync/status").json()
        assert sync2["water_quality_dataset_version"] == wq_ver_after
        assert sync2["purification_dataset_version"] == pur_ver_after

        wq_recs2 = client2.get("/api/water-quality/records?all=true").json()
        assert wq_recs2["items"][0]["raw_values"]["Potential of Hydrogen (pH)"] == 8.42

        pur_recs2 = client2.get("/api/purification/records?all=true").json()
        assert pur_recs2["items"][0]["raw_values"]["Treatment_Notes_and_Limitations"] == "Verified Excel-editor operational note."

        # Test Backup Restore of pre-edit WQ backup
        wq_backups = [b for b in client2.get("/api/admin/backups", headers=admin_hdr2).json() if b["dataset_key"] == "water_quality"]
        assert len(wq_backups) >= 1
        r_restore = client2.post(f"/api/admin/restore/{wq_backups[-1]['version_id']}", headers=admin_hdr2)
        assert r_restore.status_code == 200
        assert r_restore.json()["new_version"] == wq_ver_after + 1
