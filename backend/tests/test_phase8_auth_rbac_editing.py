"""Comprehensive Phase 8 tests: Auth, RBAC, Forged Headers, Editing, Concurrency, Audit & Backups."""

from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.main import app


def _setup_isolated_env(tmp_path):
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "phase8_test.db")
    settings.working_datasets_dir = str(tmp_path / "working")
    settings.dataset_backup_dir = str(tmp_path / "backups")
    settings.bootstrap_setup_secret = "unit-test-bootstrap-secret"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""
    for attr in ("sqlite_store", "auth_service"):
        if hasattr(app.state, attr):
            delattr(app.state, attr)


def test_auth_bootstrap_login_refresh_logout_and_forged_headers(tmp_path):
    _setup_isolated_env(tmp_path)
    with TestClient(app) as client:
        # Wrong setup secret -> 403
        r_bad_boot = client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "wrong",
                "username": "admin1",
                "email": "a@test.local",
                "full_name": "Admin One",
                "password": "AdminPassword123!",
            },
        )
        assert r_bad_boot.status_code == 403

        # Valid one-time bootstrap -> 200
        r_boot = client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "unit-test-bootstrap-secret",
                "username": "admin1",
                "email": "a@test.local",
                "full_name": "Admin One",
                "password": "AdminPassword123!",
            },
        )
        assert r_boot.status_code == 200
        assert r_boot.json()["user"]["role"] == "administrator"
        assert "password_hash" not in r_boot.json()["user"]

        # Second bootstrap attempt must fail (403)
        assert client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "unit-test-bootstrap-secret",
                "username": "admin2",
                "email": "a2@test.local",
                "full_name": "Admin Two",
                "password": "AdminPassword123!",
            },
        ).status_code == 403

        # Forged X-User-Role header without authentication -> 401
        assert client.get("/api/users", headers={"X-User-Role": "administrator"}).status_code == 401

        # Invalid login -> 401
        assert client.post("/api/auth/login", json={"username": "admin1", "password": "wrong"}).status_code == 401

        # Valid login
        r_log = client.post("/api/auth/login", json={"username": "admin1", "password": "AdminPassword123!"})
        assert r_log.status_code == 200
        token = r_log.json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {token}"}

        # /me works
        assert client.get("/api/auth/me", headers=admin_hdr).json()["user"]["username"] == "admin1"

        # Refresh token rotation works via cookie
        r_ref = client.post("/api/auth/refresh")
        assert r_ref.status_code == 200
        assert "access_token" in r_ref.json()

        # Create editor and public_user
        r_ed = client.post(
            "/api/users",
            headers=admin_hdr,
            json={
                "username": "editor1",
                "email": "ed@test.local",
                "full_name": "Editor One",
                "role": "authorized_editor",
                "password": "EditorPassword123!",
            },
        )
        assert r_ed.status_code == 200

        r_pub = client.post(
            "/api/users",
            headers=admin_hdr,
            json={
                "username": "public1",
                "email": "pub@test.local",
                "full_name": "Public One",
                "role": "public_user",
                "password": "PublicPassword123!",
            },
        )
        assert r_pub.status_code == 200
        pub_id = r_pub.json()["id"]

        # Login as public1 and verify 403 on editor/admin endpoints even with forged X-User-Role
        pub_tok = client.post("/api/auth/login", json={"username": "public1", "password": "PublicPassword123!"}).json()["access_token"]
        pub_hdr = {"Authorization": f"Bearer {pub_tok}", "X-User-Role": "administrator"}
        assert client.get("/api/users", headers=pub_hdr).status_code == 403
        assert client.post("/api/data-management/water-quality/records", headers=pub_hdr, json={}).status_code == 403

        # Deactivate public1 -> login must fail
        assert client.post(f"/api/users/{pub_id}/deactivate", headers=admin_hdr).status_code == 200
        assert client.post("/api/auth/login", json={"username": "public1", "password": "PublicPassword123!"}).status_code == 401


def test_transactional_editing_concurrency_columns_audit_and_restore(tmp_path):
    _setup_isolated_env(tmp_path)
    with TestClient(app) as client:
        client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "unit-test-bootstrap-secret",
                "username": "admin_edit",
                "email": "ae@test.local",
                "full_name": "Admin Edit",
                "password": "AdminPassword123!",
            },
        )
        tok = client.post("/api/auth/login", json={"username": "admin_edit", "password": "AdminPassword123!"}).json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        # Create an editor too
        client.post(
            "/api/users",
            headers=hdr,
            json={
                "username": "editor_edit",
                "email": "ee@test.local",
                "full_name": "Editor Edit",
                "role": "authorized_editor",
                "password": "EditorPassword123!",
            },
        )
        ed_tok = client.post("/api/auth/login", json={"username": "editor_edit", "password": "EditorPassword123!"}).json()["access_token"]
        ed_hdr = {"Authorization": f"Bearer {ed_tok}"}

        # Editor has read-only access to backups, audit logs, and users, but cannot mutate backups or users
        assert client.get("/api/admin/backups", headers=ed_hdr).status_code == 200
        assert client.post("/api/admin/backups", headers=ed_hdr, json={"dataset_key": "water_quality"}).status_code == 403

        # 1. Add new water-quality record (version 1 -> 2)
        r_add = client.post(
            "/api/data-management/water-quality/records",
            headers=ed_hdr,
            json={
                "expected_version": 1,
                "district": "Bangalore Urban",
                "district_lgd_code": 525,
                "water_type": "Groundwater",
                "source_agency": "CGWB",
                "station": "Phase8 Test Station",
                "latitude": 12.9716,
                "longitude": 77.5946,
                "sampling_date": "2026-11-27",
                "measurements": {"Potential of Hydrogen (pH)": 7.2},
            },
        )
        assert r_add.status_code == 200
        assert r_add.json()["version"] == 2
        new_row_idx = r_add.json()["row_index"]

        # 2. Optimistic concurrency conflict check (stale expected_version=1 -> 409)
        r_conflict = client.patch(
            f"/api/data-management/water-quality/records/{new_row_idx}",
            headers=ed_hdr,
            json={"expected_version": 1, "measurements": {"Potential of Hydrogen (pH)": 7.4}},
        )
        assert r_conflict.status_code == 409

        # 3. Valid edit (version 2 -> 3)
        r_edit = client.patch(
            f"/api/data-management/water-quality/records/{new_row_idx}",
            headers=ed_hdr,
            json={"expected_version": 2, "measurements": {"Potential of Hydrogen (pH)": 7.4}},
        )
        assert r_edit.status_code == 200
        assert r_edit.json()["version"] == 3

        # 4. Add dynamic column (version 3 -> 4) -> unconfigured for assessment/ML
        r_col = client.post(
            "/api/data-management/water-quality/columns",
            headers=ed_hdr,
            json={
                "expected_version": 3,
                "column_name": "Custom_Sensor_Note",
                "description": "Field sensor note",
                "data_type": "string",
                "parameter_category": "metadata",
            },
        )
        assert r_col.status_code == 200
        assert r_col.json()["column"]["suitable_for_assessment"] == 0
        assert r_col.json()["column"]["suitable_for_analytics"] == 0

        # 5. Export CSV works
        r_exp = client.get("/api/data-management/water-quality/export?format=csv")
        assert r_exp.status_code == 200
        assert "Phase8 Test Station" in r_exp.text

        # 6. Admin audit logs & backups & restore v1
        logs = client.get("/api/admin/audit-logs", headers=hdr).json()
        assert len(logs) >= 4

        # Authorized Editor can ONLY view own audit logs via /api/data-management/audit-history
        ed_logs = client.get("/api/data-management/audit-history", headers=ed_hdr)
        assert ed_logs.status_code == 200
        assert len(ed_logs.json()) >= 3
        assert all(item["username"] == "editor_edit" for item in ed_logs.json())

        # Authorized Editor has read-only access to Users, Audit & Backups, and Sync Failures,
        # and is strictly forbidden from user mutations, backup creation/restore, sync admin ops, and deletes
        assert client.get("/api/users", headers=ed_hdr).status_code == 200
        assert client.get("/api/admin/audit-logs", headers=ed_hdr).status_code == 200
        assert client.get("/api/admin/backups", headers=ed_hdr).status_code == 200
        assert client.get("/api/sync/failures", headers=ed_hdr).status_code == 200

        assert client.post("/api/users", headers=ed_hdr, json={}).status_code == 403
        assert client.patch("/api/users/USR-NONE", headers=ed_hdr, json={"role": "administrator"}).status_code == 403
        assert client.post("/api/users/USR-NONE/deactivate", headers=ed_hdr).status_code == 403
        assert client.post("/api/admin/backups", headers=ed_hdr, json={"dataset_key": "water_quality"}).status_code == 403
        assert client.post("/api/admin/restore/VER-FAKE", headers=ed_hdr).status_code == 403
        assert client.post("/api/sync/recompute/analytics_eda", headers=ed_hdr).status_code == 403
        assert client.delete(f"/api/data-management/water-quality/records/{new_row_idx}?expected_version=4", headers=ed_hdr).status_code == 403

        backups = client.get("/api/admin/backups", headers=hdr).json()
        v1_backup = next(b for b in backups if b["dataset_key"] == "water_quality" and b["version_number"] == 1)

        r_rest = client.post(f"/api/admin/restore/{v1_backup['version_id']}", headers=hdr)
        assert r_rest.status_code == 200
        assert client.get("/api/water-quality/summary").json()["total_rows"] == 2342

        # Role persists after logout and re-login
        client.post("/api/auth/logout", headers=ed_hdr)
        ed_relogin = client.post("/api/auth/login", json={"username": "editor_edit", "password": "EditorPassword123!"})
        assert ed_relogin.status_code == 200
        assert ed_relogin.json()["user"]["role"] == "authorized_editor"


def test_multi_admin_role_based_dataset_editing_and_session_refresh(tmp_path):
    """Any authenticated Administrator (existing or newly created) gets full editing access on both datasets."""
    _setup_isolated_env(tmp_path)
    with TestClient(app) as client:
        # 1. Bootstrap first admin & create a second existing admin + a non-admin public user
        assert client.post(
            "/api/auth/bootstrap-admin",
            json={
                "setup_secret": "unit-test-bootstrap-secret",
                "username": "primary_admin",
                "email": "primary@test.local",
                "full_name": "Primary Admin",
                "password": "AdminPassword123!",
            },
        ).status_code == 200

        with TestClient(app) as admin1_client:
            log1 = admin1_client.post("/api/auth/login", json={"username": "primary_admin", "password": "AdminPassword123!"})
            assert log1.status_code == 200
            # Cookie path='/' must be set cleanly
            assert "path=/" in log1.headers.get("set-cookie", "").lower() or admin1_client.cookies.get("aquasense_access")
            csrf1 = {"X-CSRF-Token": log1.json()["csrf_token"]}

            # Create second administrator dynamically (not hardcoded username) + public user
            assert admin1_client.post(
                "/api/users",
                headers=csrf1,
                json={
                    "username": "second_admin",
                    "email": "second@test.local",
                    "full_name": "Second Admin",
                    "password": "AdminPassword123!",
                    "role": "administrator",
                },
            ).status_code == 200

            assert admin1_client.post(
                "/api/users",
                headers=csrf1,
                json={
                    "username": "viewer_user",
                    "email": "viewer@test.local",
                    "full_name": "Public Viewer",
                    "password": "ViewerPassword123!",
                    "role": "public_user",
                },
            ).status_code == 200

            # Primary Admin edits Water Quality via cookie + CSRF only
            wq_v0 = admin1_client.get("/api/water-quality/summary").json()["dataset_version"]
            r_wq1 = admin1_client.post(
                "/api/data-management/water_quality/batch-commit",
                headers=csrf1,
                json={
                    "expected_version": wq_v0,
                    "cell_edits": [{"row_index": 0, "column": "Potential of Hydrogen (pH)", "value": 7.88}],
                    "added_rows": [],
                    "deleted_row_indices": [],
                },
            )
            assert r_wq1.status_code == 200, r_wq1.text
            wq_v1 = r_wq1.json()["version"]

            # Simulate expired access cookie while refresh cookie remains valid -> /auth/refresh recovers cleanly
            admin1_client.cookies.delete("aquasense_access")
            assert admin1_client.get("/api/auth/me").status_code == 401
            r_ref = admin1_client.post("/api/auth/refresh")
            assert r_ref.status_code == 200
            csrf1_new = {"X-CSRF-Token": r_ref.json()["csrf_token"]}
            assert admin1_client.get("/api/auth/me").json()["user"]["username"] == "primary_admin"

            # Primary Admin adds observation after session refresh
            r_add1 = admin1_client.post(
                "/api/data-management/water-quality/records",
                headers=csrf1_new,
                json={
                    "expected_version": wq_v1,
                    "district": "Bangalore Urban",
                    "water_type": "Groundwater",
                    "source_agency": "CGWB",
                    "station": "Admin1 Persistent Well",
                    "latitude": 12.975,
                    "longitude": 77.595,
                    "measurements": {"Potential of Hydrogen (pH)": 7.4},
                },
            )
            assert r_add1.status_code == 200, r_add1.text

        # 2. Second Administrator logs in independently in a separate client -> edits both datasets & creates future admin
        with TestClient(app) as admin2_client:
            log2 = admin2_client.post("/api/auth/login", json={"username": "second_admin", "password": "AdminPassword123!"})
            assert log2.status_code == 200
            csrf2 = {"X-CSRF-Token": log2.json()["csrf_token"]}

            wq_v2 = admin2_client.get("/api/water-quality/summary").json()["dataset_version"]
            r_wq2 = admin2_client.post(
                "/api/data-management/water_quality/batch-commit",
                headers=csrf2,
                json={
                    "expected_version": wq_v2,
                    "cell_edits": [{"row_index": 1, "column": "Chloride (mg/L)", "value": 88.5}],
                    "added_rows": [],
                    "deleted_row_indices": [],
                },
            )
            assert r_wq2.status_code == 200, r_wq2.text

            pur_ver = next(
                d["version"]
                for d in admin2_client.get("/api/data/status").json()["datasets"]
                if d["dataset_key"] == "purification_knowledge"
            )
            r_pur2 = admin2_client.post(
                "/api/data-management/purification_knowledge/batch-commit",
                headers=csrf2,
                json={
                    "expected_version": pur_ver,
                    "cell_edits": [
                        {
                            "row_index": 0,
                            "column": "Treatment_Notes_and_Limitations",
                            "value": "Updated by second_admin cleanly.",
                        }
                    ],
                    "added_rows": [],
                    "deleted_row_indices": [],
                },
            )
            assert r_pur2.status_code == 200, r_pur2.text

            # Create a third (future) Administrator account and verify immediate dataset editing rights
            assert admin2_client.post(
                "/api/users",
                headers=csrf2,
                json={
                    "username": "future_admin",
                    "email": "future@test.local",
                    "full_name": "Future Admin",
                    "password": "AdminPassword123!",
                    "role": "administrator",
                },
            ).status_code == 200

        with TestClient(app) as admin3_client:
            log3 = admin3_client.post("/api/auth/login", json={"username": "future_admin", "password": "AdminPassword123!"})
            assert log3.status_code == 200
            csrf3 = {"X-CSRF-Token": log3.json()["csrf_token"]}
            wq_v3 = admin3_client.get("/api/water-quality/summary").json()["dataset_version"]
            assert admin3_client.post(
                "/api/data-management/water_quality/batch-commit",
                headers=csrf3,
                json={
                    "expected_version": wq_v3,
                    "cell_edits": [{"row_index": 0, "column": "Potential of Hydrogen (pH)", "value": 7.75}],
                    "added_rows": [],
                    "deleted_row_indices": [],
                },
            ).status_code == 200

        # 3. Non-admin public_user cannot edit either dataset (403); unauthenticated caller gets 401
        with TestClient(app) as pub_client:
            log_p = pub_client.post("/api/auth/login", json={"username": "viewer_user", "password": "ViewerPassword123!"})
            assert log_p.status_code == 200
            csrf_p = {"X-CSRF-Token": log_p.json()["csrf_token"]}
            assert pub_client.post(
                "/api/data-management/water_quality/batch-commit",
                headers=csrf_p,
                json={"expected_version": 1, "cell_edits": [], "added_rows": [], "deleted_row_indices": []},
            ).status_code == 403
            assert pub_client.post(
                "/api/data-management/purification_knowledge/batch-commit",
                headers=csrf_p,
                json={"expected_version": 1, "cell_edits": [], "added_rows": [], "deleted_row_indices": []},
            ).status_code == 403

        assert client.post(
            "/api/data-management/water_quality/batch-commit",
            json={"expected_version": 1, "cell_edits": [], "added_rows": [], "deleted_row_indices": []},
        ).status_code == 401

        # Persistence verified across records endpoint
        wq_all = client.get("/api/water-quality/records?all=true").json()["items"]
        assert wq_all[0]["raw_values"]["Potential of Hydrogen (pH)"] == 7.75
        assert wq_all[1]["raw_values"]["Chloride (mg/L)"] == 88.5
        pur_all = client.get("/api/purification/records?all=true").json()["items"]
        assert pur_all[0]["raw_values"]["Treatment_Notes_and_Limitations"] == "Updated by second_admin cleanly."
