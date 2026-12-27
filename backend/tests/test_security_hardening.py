"""Tests for production security guardrails, rate limiting, chat gating, SHAP flag, and upload bounds."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.config.settings import Settings, get_settings
from app.main import create_app
from app.middleware.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.services.chatbot.conversation_service import ConversationService
from app.services.data_editing_service import (
    _IMPORT_PREVIEWS,
    _PREVIEW_MAX_ENTRIES,
    _prune_import_previews_unlocked,
    _validate_xlsx_zip_safety,
)


def test_production_security_validation_blocks_weak_or_insecure_defaults() -> None:
    strong_secret = "a" * 48

    # Short / placeholder secret rejected
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        Settings(APP_ENV="production", JWT_SECRET_KEY="short", COOKIE_SECURE=True).validate_production_security()

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="replace_with_" + "x" * 32,
            COOKIE_SECURE=True,
        ).validate_production_security()

    # Insecure cookie rejected
    with pytest.raises(RuntimeError, match="COOKIE_SECURE"):
        Settings(APP_ENV="production", JWT_SECRET_KEY=strong_secret, COOKIE_SECURE=False).validate_production_security()

    # Invalid SameSite rejected
    with pytest.raises(RuntimeError, match="COOKIE_SAMESITE"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY=strong_secret,
            COOKIE_SECURE=True,
            COOKIE_SAMESITE="invalid",
        ).validate_production_security()

    # Valid production settings pass and default-disable chat, training, and docs
    prod = Settings(APP_ENV="production", JWT_SECRET_KEY=strong_secret, COOKIE_SECURE=True)
    prod.validate_production_security()
    assert prod.chat_routes_enabled is False
    assert prod.training_routes_enabled is False
    assert prod.api_docs_enabled is False


def test_development_defaults_keep_chat_training_and_docs_enabled() -> None:
    dev = Settings(APP_ENV="development", COOKIE_SECURE=False)
    dev.validate_production_security()
    assert dev.chat_routes_enabled is True
    assert dev.training_routes_enabled is True
    assert dev.api_docs_enabled is True


def test_sliding_window_rate_limiter_enforces_limit_and_caps_keys() -> None:
    limiter = SlidingWindowRateLimiter(max_keys=5)
    assert limiter.allow("ip1", 2, 60.0) is True
    assert limiter.allow("ip1", 2, 60.0) is True
    assert limiter.allow("ip1", 2, 60.0) is False
    assert limiter.allow("ip2", 2, 60.0) is True

    for i in range(10):
        limiter.allow(f"k{i}", 1, 60.0)
    assert len(limiter._buckets) <= 6


def test_conversation_service_evicts_oldest_and_caps_messages() -> None:
    svc = ConversationService()
    for i in range(svc.MAX_CONVERSATIONS + 5):
        svc.create_conversation(title=f"c{i}")
    assert len(svc.list_conversations()) == svc.MAX_CONVERSATIONS

    cid = svc.list_conversations()[0]["conversation_id"]
    for i in range(60):
        svc.append_turn(cid, f"q{i}", {"answer": f"a{i}"})
    conv = svc.get_conversation(cid)
    assert conv is not None
    assert len(conv["messages"]) <= svc.MAX_MESSAGES_PER_CONVERSATION


def test_xlsx_zip_safety_and_preview_cap() -> None:
    with pytest.raises(ValueError, match="signature"):
        _validate_xlsx_zip_safety(b"not-a-zip-file")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
    _validate_xlsx_zip_safety(buf.getvalue())

    _IMPORT_PREVIEWS.clear()
    for i in range(_PREVIEW_MAX_ENTRIES + 3):
        _prune_import_previews_unlocked()
        _IMPORT_PREVIEWS[f"IMP-{i}"] = {"_created_at": 1e9 + i}
    assert len(_IMPORT_PREVIEWS) <= _PREVIEW_MAX_ENTRIES
    _IMPORT_PREVIEWS.clear()


def test_chat_disabled_and_sync_restricted_in_production_mode(monkeypatch, tmp_path) -> None:
    rate_limiter.reset()
    prod_cfg = Settings(
        APP_ENV="production",
        JWT_SECRET_KEY="s" * 48,
        COOKIE_SECURE=True,
        CORS_ORIGINS="https://aquasense.example.pages.dev",
        SQLITE_DB_PATH=str(tmp_path / "prod_test.db"),
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod_cfg)
    monkeypatch.setattr("app.api.chat.get_settings", lambda: prod_cfg)
    monkeypatch.setattr("app.api.sync.get_settings", lambda: prod_cfg)
    monkeypatch.setattr("app.middleware.security_headers.get_settings", lambda: prod_cfg)
    monkeypatch.setattr("app.api.auth.get_settings", lambda: prod_cfg)

    app = create_app()
    assert app.docs_url is None
    assert app.openapi_url is None
    client = TestClient(app)

    # Chat public conversation endpoints disabled (404)
    assert client.get("/api/chat/conversations").status_code == 404
    assert client.post("/api/chat/message", json={"message": "hi"}).status_code == 404

    # Internal sync telemetry requires auth in production (401)
    assert client.get("/api/sync/history").status_code == 401
    assert client.get("/api/sync/jobs").status_code == 401
    assert client.get("/api/sync/component-versions").status_code == 401

    # Security headers including HSTS attached
    r = client.get("/api/health")
    assert r.headers.get("strict-transport-security") == "max-age=31536000; includeSubDomains"
    assert r.headers.get("permissions-policy") == "camera=(), microphone=(), geolocation=()"
    assert r.headers.get("cross-origin-resource-policy") == "same-site"

    # Cross-origin refresh rejected; trailing slash normalized in CORS_ORIGINS
    rr = client.post("/api/auth/refresh", headers={"Origin": "https://evil.example.com"})
    assert rr.status_code == 403
    norm_cfg = Settings(CORS_ORIGINS="https://aquasense.example.pages.dev/ , https://other.example.com///")
    assert norm_cfg.cors_origin_list == [
        "https://aquasense.example.pages.dev",
        "https://other.example.com",
    ]
    assert norm_cfg.rate_limit_enabled is True

    # Clear cached settings just in case
    get_settings.cache_clear()
