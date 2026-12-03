"""
User role management API (``/api/user-roles``).

A role is no longer a label: it is the **profile** that decides which product
surfaces an account may use, which agent tools the assistant may call for it,
which profiles it may talk to and what its limits are. The catalogue and the
enforcement live in :mod:`codx.junior.security.user_roles`; this router is the
management surface.

Route layout
------------
GET    /api/user-roles                    – catalogue + feature registry (admin)
GET    /api/user-roles/me                 – the caller's effective role
GET    /api/user-roles/{role_id}          – one role (admin)
POST   /api/user-roles                    – create a role (admin)
PUT    /api/user-roles/{role_id}          – edit a role (admin)
DELETE /api/user-roles/{role_id}          – delete a custom role (admin)
POST   /api/user-roles/{role_id}/reset    – reset a built-in role (admin)
POST   /api/user-roles/{role_id}/assign   – give a role to an account (admin)

``GET /api/user-roles/me`` is authenticated but not admin-only: every account
needs it to know which sections to render, and it exposes nothing but its own
role.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException

from codx.junior.model.model import CodxUser
from codx.junior.security.user_management import get_authenticated_user
from codx.junior.security.user_roles import (
    RoleError,
    assign_role,
    delete_role,
    effective_role_payload,
    get_role_profile,
    reset_role,
    role_catalog_payload,
    save_role,
    validate_role_id,
)

from . import require_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/user-roles", tags=["user-roles"])


def _role_error(ex: RoleError) -> HTTPException:
    """Map a catalogue rejection to a 422 with the reason the UI can show."""
    return HTTPException(status_code=422, detail=str(ex))


@router.get("", summary="Role catalogue (admin)")
def list_roles(user: CodxUser = Depends(require_admin)) -> Dict[str, Any]:
    """
    Return the whole catalogue plus everything the management screen needs.

    Shape::

        {
          "roles": [ {id, name, description, builtin, features, tools, chat,
                      limits}, ...],
          "builtin_ids": ["admin", ...],
          "default_role": "user",
          "active_features": ["chats", ...],
          "features": [ {area, features: [{id, name, enabled}]}, ... ],
          "tools": {"delegation": [...], "autonomy": [...]}
        }
    """
    return role_catalog_payload()


@router.get("/me", summary="The caller's effective role")
def my_role(user: CodxUser = Depends(get_authenticated_user)) -> Dict[str, Any]:
    """
    Return the resolved role of the caller.

    ``features`` is already intersected with the installation preset, so the
    shell can hide a section with the same rule the backend enforces.
    """
    return effective_role_payload(user)


@router.post("", status_code=201, summary="Create a role (admin)")
def create_role(
    payload: Dict[str, Any] = Body(default_factory=dict),
    user: CodxUser = Depends(require_admin),
) -> Dict[str, Any]:
    """
    Create a role (or replace one) from a profile payload.

    ``id`` is required and must be a slug; ``builtin`` is decided by the
    catalogue, never by the body.
    """
    if not str((payload or {}).get("id") or "").strip():
        raise HTTPException(status_code=422, detail="'id' is required to create a role")
    try:
        created = save_role(payload)
    except RoleError as ex:
        raise _role_error(ex) from ex
    logger.info("user_roles API: '%s' created role '%s'", user.username, created.id)
    return created.model_dump()


@router.get("/{role_id}", summary="One role (admin)")
def read_role(role_id: str, user: CodxUser = Depends(require_admin)) -> Dict[str, Any]:
    """Return a single role of the catalogue (`404` when it does not exist)."""
    try:
        valid = validate_role_id(role_id)
    except RoleError as ex:
        raise HTTPException(status_code=404, detail=str(ex)) from ex
    return get_role_profile(valid).model_dump()


@router.put("/{role_id}", summary="Edit a role (admin)")
def update_role(
    role_id: str,
    payload: Dict[str, Any] = Body(default_factory=dict),
    user: CodxUser = Depends(require_admin),
) -> Dict[str, Any]:
    """
    Replace a role with the payload.

    Built-in roles can be edited: the stored entry overrides the shipped one and
    keeps ``builtin = true``. Use ``POST /{role_id}/reset`` to go back.
    """
    try:
        validate_role_id(role_id)
        saved = save_role(payload, role_id=role_id)
    except RoleError as ex:
        raise _role_error(ex) from ex
    logger.info("user_roles API: '%s' updated role '%s'", user.username, saved.id)
    return saved.model_dump()


@router.delete("/{role_id}", summary="Delete a custom role (admin)")
def remove_role(role_id: str, user: CodxUser = Depends(require_admin)) -> Dict[str, Any]:
    """
    Delete a custom role.

    A built-in role is never deleted (accounts may still carry it, and an
    unknown role silently falls back to ``user``): reset it instead.
    """
    try:
        delete_role(role_id)
    except RoleError as ex:
        raise _role_error(ex) from ex
    logger.info("user_roles API: '%s' deleted role '%s'", user.username, role_id)
    return {"deleted": True, "id": str(role_id or "").strip().lower()}


@router.post("/{role_id}/reset", summary="Reset a built-in role (admin)")
def restore_role(role_id: str, user: CodxUser = Depends(require_admin)) -> Dict[str, Any]:
    """Drop the stored override of a built-in role and return it as shipped."""
    try:
        profile = reset_role(role_id)
    except RoleError as ex:
        raise _role_error(ex) from ex
    logger.info("user_roles API: '%s' reset role '%s'", user.username, profile.id)
    return profile.model_dump()


@router.post("/{role_id}/assign", summary="Give a role to an account (admin)")
def assign(
    role_id: str,
    payload: Optional[Dict[str, Any]] = Body(default_factory=dict),
    user: CodxUser = Depends(require_admin),
) -> Dict[str, Any]:
    """
    Assign ``role_id`` to the account named in the body.

    The write goes through :class:`UserSecurityManager`, the same path the
    account screen uses, so a role change can never touch another section.
    """
    username = str((payload or {}).get("username") or "").strip()
    if not username:
        raise HTTPException(status_code=422, detail="'username' is required")
    try:
        saved = assign_role(username=username, role_id=role_id)
    except RoleError as ex:
        raise _role_error(ex) from ex
    logger.info(
        "user_roles API: '%s' assigned role '%s' to '%s'",
        user.username,
        saved.role,
        saved.username,
    )
    return {
        "username": saved.username,
        "role": saved.role,
        "profile": get_role_profile(saved.role).model_dump(),
    }
