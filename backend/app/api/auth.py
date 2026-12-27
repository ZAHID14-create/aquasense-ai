"""Authentication API routes (login, logout, refresh, me, change-password, bootstrap-admin)."""

import secrets
from typing import Any, Dict, Optional
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response

from app.api.deps import get_auth_service, get_current_user
from app.config.settings import get_settings
from app.middleware.rate_limit import rate_limit
from app.schemas.phase8 import BootstrapAdminRequest, ChangePasswordRequest, LoginRequest
from app.services.auth.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> str:
    settings = get_settings()
    samesite = settings.cookie_samesite.strip().lower()
    csrf_token = secrets.token_urlsafe(24)
    response.set_cookie(
        key="aquasense_access",
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=samesite,
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key="aquasense_refresh",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=samesite,
        path="/",
        max_age=settings.refresh_token_expire_days * 86400,
    )
    response.set_cookie(
        key="aquasense_csrf",
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=samesite,
        path="/",
        max_age=settings.refresh_token_expire_days * 86400,
    )
    return csrf_token


@router.post("/bootstrap-admin", dependencies=[Depends(rate_limit("auth_bootstrap", max_requests=5, window_seconds=60))])
def bootstrap_first_admin(
    req: BootstrapAdminRequest,
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    """One-time first-administrator initialization; disabled once an admin exists."""
    try:
        user = auth_svc.bootstrap_admin_once(
            setup_secret=req.setup_secret,
            username=req.username,
            email=req.email,
            full_name=req.full_name,
            password=req.password,
        )
        return {"bootstrapped": True, "user": user}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/login", dependencies=[Depends(rate_limit("auth_login", max_requests=10, window_seconds=60))])
def login(
    req: LoginRequest,
    response: Response,
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        res = auth_svc.login(username=req.username, password=req.password)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    csrf_token = _set_auth_cookies(response, res["access_token"], res["refresh_token"])
    return {
        "user": res["user"],
        "access_token": res["access_token"],
        "token_type": "bearer",
        "csrf_token": csrf_token,
    }


@router.post("/refresh", dependencies=[Depends(rate_limit("auth_refresh", max_requests=30, window_seconds=60))])
def refresh_token(
    response: Response,
    origin: Optional[str] = Header(default=None, alias="Origin"),
    aquasense_refresh: Optional[str] = Cookie(default=None),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    settings = get_settings()
    if origin and origin.strip().rstrip("/") not in settings.cors_origin_list:
        raise HTTPException(status_code=403, detail="Invalid request origin.")
    if not aquasense_refresh:
        raise HTTPException(status_code=401, detail="Refresh token cookie missing.")
    try:
        res = auth_svc.refresh_session(aquasense_refresh)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    csrf_token = _set_auth_cookies(response, res["access_token"], res["refresh_token"])
    return {
        "user": res["user"],
        "access_token": res["access_token"],
        "token_type": "bearer",
        "csrf_token": csrf_token,
    }


@router.post("/logout")
def logout(
    response: Response,
    current_user: Dict[str, Any] = Depends(get_current_user),
    aquasense_refresh: Optional[str] = Cookie(default=None),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    auth_svc.logout(current_user["id"], aquasense_refresh)
    settings = get_settings()
    samesite = settings.cookie_samesite.strip().lower()
    response.delete_cookie("aquasense_access", path="/", secure=settings.cookie_secure, samesite=samesite)
    response.delete_cookie("aquasense_refresh", path="/", secure=settings.cookie_secure, samesite=samesite)
    response.delete_cookie("aquasense_csrf", path="/", secure=settings.cookie_secure, samesite=samesite)
    return {"logged_out": True}


@router.get("/me")
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"user": current_user}


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    try:
        auth_svc.change_password(current_user["id"], req.current_password, req.new_password)
        return {"password_changed": True}
    except PermissionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
