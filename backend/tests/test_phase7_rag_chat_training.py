"""Automated tests for Phase 7 RAG Assistant, Conversation History, Sync, and Fine-Tuning."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.chatbot.rag_service import INSUFFICIENT_EVIDENCE_MSG


def _get_admin_headers(client: TestClient, tmp_path) -> dict:
    from app.config.settings import get_settings
    settings = get_settings()
    settings.sqlite_db_path = str(tmp_path / "phase7_test.db")
    settings.bootstrap_setup_secret = "test-setup-secret-p7"
    settings.bootstrap_admin_username = ""
    settings.bootstrap_admin_password = ""
    if hasattr(app.state, "sqlite_store"):
        delattr(app.state, "sqlite_store")
    if hasattr(app.state, "auth_service"):
        delattr(app.state, "auth_service")

    client.post(
        "/api/auth/bootstrap-admin",
        json={
            "setup_secret": "test-setup-secret-p7",
            "username": "p7admin",
            "email": "p7admin@test.local",
            "full_name": "P7 Admin",
            "password": "StrongPassword123!",
        },
    )
    r_login = client.post("/api/auth/login", json={"username": "p7admin", "password": "StrongPassword123!"})
    token = r_login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rag_knowledge_base_and_protected_reindex(tmp_path):
    with TestClient(app) as client:
        r_st = client.get("/api/chat/knowledge/status")
        assert r_st.status_code == 200
        st = r_st.json()
        assert st["indexed_records_count"] == 90
        assert st["index_version"] >= 1

        r_rec = client.get("/api/chat/knowledge/records")
        assert r_rec.status_code == 200
        assert len(r_rec.json()) == 90

        r_ver = client.get("/api/chat/knowledge/versions")
        assert r_ver.status_code == 200
        assert len(r_ver.json()) >= 1

        # Unauthenticated & forged X-User-Role header must be rejected (401)
        assert client.post("/api/chat/knowledge/reindex").status_code == 401
        assert client.post("/api/chat/knowledge/reindex", headers={"X-User-Role": "administrator"}).status_code == 401

        headers = _get_admin_headers(client, tmp_path)
        r_re = client.post("/api/chat/knowledge/reindex", headers=headers)
        assert r_re.status_code == 200
        assert r_re.json()["reindexed"] is True


def test_chat_general_selected_source_insufficient_and_conversations():
    with TestClient(app) as client:
        r_fl = client.post(
            "/api/chat/message",
            json={"message": "Which purification methods are relevant to high fluoride?", "water_use_category": "drinking_water"},
        )
        assert r_fl.status_code == 200
        fl = r_fl.json()
        assert fl["mode"] == "general"
        assert fl["insufficient_evidence"] is False
        assert any(c["parameter"] == "Fluoride" for c in fl["citations"])
        cid = fl["conversation_id"]

        # General conversation greetings & capabilities must NOT return insufficient evidence
        for greeting in ("Hello.", "How are you?", "What can you do?"):
            rg = client.post("/api/chat/message", json={"conversation_id": cid, "message": greeting})
            assert rg.status_code == 200
            assert rg.json()["insufficient_evidence"] is False

        # Water-quality & purification knowledge questions
        for wq_q in (
            "What is pH?",
            "What causes high electrical conductivity?",
            "How does activated carbon work?",
            "What treatment approaches are relevant to Total Coliform?",
        ):
            rw = client.post("/api/chat/message", json={"conversation_id": cid, "message": wq_q})
            assert rw.status_code == 200
            assert rw.json()["insufficient_evidence"] is False
            assert len(rw.json()["citations"]) >= 1

        # Water-source question by name in General mode (Sankey Tank) + follow-up
        rs = client.post("/api/chat/message", json={"conversation_id": cid, "message": "Tell me about Sankey Tank."})
        assert rs.status_code == 200
        assert rs.json()["insufficient_evidence"] is False
        assert "SANKEY TANK" in rs.json()["answer"].upper()
        assert "Bangalore Urban" in rs.json()["answer"]

        rfup = client.post("/api/chat/message", json={"conversation_id": cid, "message": "What about its TDS?"})
        assert rfup.status_code == 200
        assert rfup.json()["insufficient_evidence"] is False
        assert "SANKEY TANK" in rfup.json()["answer"].upper()

        r_ood = client.post(
            "/api/chat/message",
            json={"conversation_id": cid, "message": "What is the stock price of Bitcoin in 2030?"},
        )
        assert r_ood.status_code == 200
        assert r_ood.json()["insufficient_evidence"] is True
        assert r_ood.json()["answer"] == INSUFFICIENT_EVIDENCE_MSG

        sid = client.get("/api/water-quality/sources?page=1&page_size=1").json()["items"][0]["source_id"]
        r_src = client.post(
            "/api/chat/message",
            json={
                "message": "Explain this source assessment in simple language.",
                "source_id": sid,
                "water_use_category": "domestic_non_drinking",
            },
        )
        assert r_src.status_code == 200
        assert any("official domestic standard not configured" in u.lower() for u in r_src.json()["unavailable_information"])

        assert len(client.get("/api/chat/conversations").json()) >= 1
        assert client.get(f"/api/chat/conversations/{cid}").status_code == 200
        assert client.delete(f"/api/chat/conversations/{cid}").status_code == 200
        assert client.get(f"/api/chat/conversations/{cid}").status_code == 404


def test_fine_tuning_dataset_splits_blocked_status_and_rag_evaluation(tmp_path):
    with TestClient(app) as client:
        assert client.post("/api/chat/training/prepare-dataset").status_code == 401
        assert client.post("/api/chat/training/start").status_code == 401

        headers = _get_admin_headers(client, tmp_path)

        r_ds = client.post("/api/chat/training/prepare-dataset", headers=headers)
        assert r_ds.status_code == 200
        ds = r_ds.json()
        assert ds["data_quality_checks"]["zero_overlap_parameters_across_splits"] is True
        assert ds["data_quality_checks"]["zero_duplicate_questions"] is True
        assert ds["splits"]["train"]["examples"] > ds["splits"]["test"]["examples"]

        r_tr = client.post("/api/chat/training/start", headers=headers)
        assert r_tr.status_code == 200
        tr = r_tr.json()
        assert tr["status"] == "training_blocked"
        
        assert tr["checkpoint_created"] is False

        r_met = client.get("/api/chat/training/metrics")
        assert r_met.status_code == 200
        met = r_met.json()
        assert met["rag_evaluation"]["recall_at_4"] >= 0.8
        assert met["rag_evaluation"]["out_of_domain_rejection_passed"] is True
        assert met["fine_tuned_model_evaluation"]["status"] == "blocked_awaiting_training"

        assert len(client.get("/api/chat/models").json()) >= 1
        assert client.get("/api/chat/models/rag-tfidf-v1.0.0").status_code == 200
