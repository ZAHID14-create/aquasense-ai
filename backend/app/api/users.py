"""Administrator-only User Management API routes."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_auth_service, get_sqlite_store, require_roles
from app.repositories.sqlite_store import SQLiteStateStore
from app.schemas.phase8 import CreateUserRequest, ResetPasswordRequest, UpdateUserRequest
from app.services.auth.auth_service import AuthService

router = APIRouter(prefix="/users", tags=["User Management"])


@router.get("")
def list_users(
    role: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> List[Dict[str, Any]]:
    return store.list_users(role=role, search=search)


@router.post("")
def create_user(
    req: CreateUserRequest,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    if store.get_user_by_username(req.username) is not None:
        raise HTTPException(status_code=409, detail="Username already exists.")
    created = store.create_user(
        username=req.username,
        email=req.email,
        full_name=req.full_name,
        role=req.role,
        password_hash=auth_svc.hash_password(req.password),
        is_active=True,
    )
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="create_user",
        record_id=created["id"],
        new_values={"username": created["username"], "role": created["role"]},
        result="success",
    )
    return created


@router.get("/{user_id}")
def get_user(
    user_id: str,
    _user: Dict[str, Any] = Depends(require_roles("authorized_editor", "administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    u = store.get_user_by_id(user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    return u


@router.patch("/{user_id}")
def update_user(
    user_id: str,
    req: UpdateUserRequest,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    existing = store.get_user_by_id(user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found.")
    updated = store.update_user(user_id, email=req.email, full_name=req.full_name, role=req.role)
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="update_user",
        record_id=user_id,
        previous_values={"role": existing["role"], "email": existing["email"]},
        new_values={"role": updated["role"], "email": updated["email"]},  # type: ignore
        result="success",
    )
    return updated  # type: ignore


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: str,
    req: ResetPasswordRequest,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
    auth_svc: AuthService = Depends(get_auth_service),
) -> Dict[str, Any]:
    if not store.get_user_by_id(user_id):
        raise HTTPException(status_code=404, detail="User not found.")
    store.update_user(user_id, password_hash=auth_svc.hash_password(req.new_password))
    store.revoke_all_user_tokens(user_id)
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="reset_user_password",
        record_id=user_id,
        result="success",
    )
    return {"password_reset": True, "user_id": user_id}


@router.post("/{user_id}/activate")
def activate_user(
    user_id: str,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    u = store.update_user(user_id, is_active=True)
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="activate_user",
        record_id=user_id,
        result="success",
    )
    return u


@router.post("/{user_id}/deactivate")
def deactivate_user(
    user_id: str,
    admin: Dict[str, Any] = Depends(require_roles("administrator")),
    store: SQLiteStateStore = Depends(get_sqlite_store),
) -> Dict[str, Any]:
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own active account.")
    u = store.update_user(user_id, is_active=False)
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    store.revoke_all_user_tokens(user_id)
    store.append_audit_log(
        user_id=admin["id"],
        username=admin["username"],
        user_role=admin["role"],
        operation="deactivate_user",
        record_id=user_id,
        result="success",
    )
    return u
