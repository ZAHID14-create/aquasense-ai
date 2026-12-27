"""Dependency injection helpers for data manager, auth, and backend-enforced RBAC."""

import secrets
from typing import Any, Callable, Dict, Optional
from fastapi import Cookie, Depends, Header, HTTPException, Request

from app.config.settings import get_settings
from app.repositories.state_store import StateStore, create_state_store
from app.services.auth.auth_service import AuthService
from app.services.chatbot.rag_service import RAGKnowledgeService
from app.services.data_manager import CentralDataManager
from app.services.sync.coordinator import SynchronizationCoordinator


def get_data_manager(request: Request) -> CentralDataManager:
    """Retrieve the centralized data manager from FastAPI application state."""
    manager: CentralDataManager = getattr(request.app.state, "data_manager", None)
    if manager is None or not manager.is_ready:
        raise HTTPException(status_code=503, detail="Data services are initializing or unavailable.")
    return manager


def get_sqlite_store(request: Request) -> StateStore:
    store: Optional[StateStore] = getattr(request.app.state, "sqlite_store", None)
    if store is None:
        settings = get_settings()
        store = create_state_store(settings)
        request.app.state.sqlite_store = store
    return store


get_state_store = get_sqlite_store


def get_sync_coordinator(
    request: Request,
    manager: CentralDataManager = Depends(get_data_manager),
    store: StateStore = Depends(get_sqlite_store),
) -> SynchronizationCoordinator:
    coord: Optional[SynchronizationCoordinator] = getattr(request.app.state, "sync_coordinator", None)
    if coord is None:
        rag = getattr(request.app.state, "rag_service", None) or RAGKnowledgeService(manager)
        request.app.state.rag_service = rag
        coord = SynchronizationCoordinator(manager, store, rag_service=rag)
        coord.initialize_states()
        request.app.state.sync_coordinator = coord
    return coord


def get_auth_service(request: Request, store: StateStore = Depends(get_sqlite_store)) -> AuthService:
    auth_svc: Optional[AuthService] = getattr(request.app.state, "auth_service", None)
    if auth_svc is None:
        auth_svc = AuthService(get_settings(), store)
        auth_svc.bootstrap_initial_admin_from_env()
        request.app.state.auth_service = auth_svc
    return auth_svc


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
    aquasense_access: Optional[str] = Cookie(default=None),
    aquasense_csrf: Optional[str] = Cookie(default=None),
    x_csrf_token: Optional[str] = Header(default=None, alias="X-CSRF-Token"),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    """Authenticate caller from signed Bearer JWT or HttpOnly cookie (+ CSRF check on mutations).

    Never trusts client-supplied role headers such as X-User-Role.
    """
    token: Optional[str] = None
    used_cookie = False

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif aquasense_access:
        token = aquasense_access
        used_cookie = True

    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    if used_cookie and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not aquasense_csrf or not x_csrf_token or not secrets.compare_digest(aquasense_csrf, x_csrf_token):
            raise HTTPException(status_code=403, detail="CSRF token validation failed.")

    try:
        return auth_svc.verify_access_token(token)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


def require_roles(*allowed_roles: str) -> Callable:
    """Backend-enforced RBAC dependency returning 401 if unauthenticated or 403 if unauthorized."""
    normalized_allowed = {r.strip().lower() for r in allowed_roles}

    def _checker(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        user_role = str(current_user.get("role") or "").strip().lower()
        if user_role not in normalized_allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Forbidden: requires one of roles {list(allowed_roles)}.",
            )
        return current_user

    return _checker
