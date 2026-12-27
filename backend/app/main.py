"""FastAPI application entrypoint for AquaSense AI (Phase 2)."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, ai, alternatives, analytics, assessment, auth, chat, data_management, purification, reports, sync, system, users, water_quality
from app.config.settings import get_settings
from app.middleware.error_handler import register_exception_handlers
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.repositories.state_store import create_state_store
from app.services.auth.auth_service import AuthService
from app.services.chatbot.rag_service import RAGKnowledgeService
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator
from app.utils.logging_config import configure_logging, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_production_security()
    configure_logging(settings.log_level)
    logger = get_logger("main")
    logger.info("Initializing AquaSense AI backend")

    store = create_state_store(settings)
    app.state.sqlite_store = store
    auth_svc = AuthService(settings, store)
    auth_svc.bootstrap_initial_admin_from_env()
    app.state.auth_service = auth_svc
    manager = CentralDataManager(settings=settings, store=store)
    manager.initialize()
    app.state.data_manager = manager

    rag = RAGKnowledgeService(manager)
    app.state.rag_service = rag
    coordinator = SynchronizationCoordinator(manager, store, rag_service=rag)
    coordinator.initialize_states()
    await coordinator.recover_pending_work()
    app.state.sync_coordinator = coordinator
    logger.info("CentralDataManager and SynchronizationCoordinator initialized successfully")

    yield

    logger.info("Shutting down AquaSense AI backend")
    close_storage = getattr(manager.file_storage, "close", None)
    if callable(close_storage):
        close_storage()
    store.close()


def create_app() -> FastAPI:
    settings = get_settings()
    docs_enabled = settings.api_docs_enabled
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AquaSense AI Backend — Centralized Data Management & Validation API (Phase 2)",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Accept"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    register_exception_handlers(app)

    app.include_router(system.router, prefix=settings.api_prefix)
    app.include_router(water_quality.router, prefix=settings.api_prefix)
    app.include_router(purification.router, prefix=settings.api_prefix)
    app.include_router(reports.router, prefix=settings.api_prefix)
    app.include_router(data_management.router, prefix=settings.api_prefix)
    app.include_router(assessment.router, prefix=settings.api_prefix)
    app.include_router(ai.router, prefix=settings.api_prefix)
    app.include_router(analytics.router, prefix=settings.api_prefix)
    app.include_router(alternatives.router, prefix=settings.api_prefix)
    app.include_router(chat.router, prefix=settings.api_prefix)
    app.include_router(auth.router, prefix=settings.api_prefix)
    app.include_router(users.router, prefix=settings.api_prefix)
    app.include_router(admin.router, prefix=settings.api_prefix)
    app.include_router(sync.router, prefix=settings.api_prefix)
    app.include_router(data_management.mgmt_router, prefix=settings.api_prefix)

    return app


app = create_app()
