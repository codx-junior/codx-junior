"""
Settings assistant API.

The panel that lives in the settings screens talks to these endpoints:

    GET    /api/settings-assistant/context          what the assistant may edit
    GET    /api/settings-assistant/schema           field documentation (type/help)
    GET    /api/settings-assistant/changes          pending proposals
    POST   /api/settings-assistant/changes/{id}/apply
    POST   /api/settings-assistant/changes/{id}/discard

A proposal is created by the model through the ``settings_propose`` tool; it is
only written here, by a human click, which is the whole point of the gate.

Made with ❤️ by codx-junior
"""

import logging
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from codx.junior import settings_assistant
from codx.junior.model.model import CodxUser
from codx.junior.security.user_management import get_authenticated_user

router = APIRouter(prefix="/settings-assistant", tags=["settings-assistant"])
logger = logging.getLogger(__name__)


def _session(request: Request):
    """Return the project session of the request (``None`` when project-less)."""
    return getattr(request.state, "codx_junior_session", None)


def _settings(request: Request):
    """Return the project settings behind the request, if any."""
    session = _session(request)
    return getattr(session, "settings", None) if session is not None else None


def _require_scope_permission(scope: str, user: CodxUser) -> str:
    """
    Global settings are installation wide, so only an admin may change them.

    Returns the normalized scope. Raises 403 for a non-admin global request.
    """
    normalized = settings_assistant.normalize_scope(scope)
    if normalized == settings_assistant.SCOPE_GLOBAL:
        if not user or user.role != "admin":
            raise HTTPException(
                status_code=403,
                detail="Access denied. Global settings can only be changed by an admin.",
            )
    return normalized


@router.get("/context")
def get_context(
    request: Request,
    scope: str = settings_assistant.SCOPE_GLOBAL,
    section: Optional[str] = None,
    path: Optional[str] = None,
    user: CodxUser = Depends(get_authenticated_user),
) -> Any:
    """
    Describe what the assistant is looking at and which proposals are pending.

    The document itself is only returned for a narrow ``section``/``path``: the
    panel needs the map of the settings, not the whole file.
    """
    normalized = _require_scope_permission(scope, user)
    settings = _settings(request)

    payload = {
        "scope": normalized,
        "sections": settings_assistant.describe_document(
            settings_assistant.settings_document(settings, normalized)
        ),
        "changes": settings_assistant.list_changes(settings, normalized),
    }
    if section or path:
        payload["value"] = settings_assistant.settings_snapshot(
            settings, normalized, section=section, path=path
        )
    return payload


@router.get("/schema")
def get_schema(
    scope: str = settings_assistant.SCOPE_GLOBAL,
    section: Optional[str] = None,
    path: Optional[str] = None,
    user: CodxUser = Depends(get_authenticated_user),
) -> Any:
    """
    Field documentation of the settings model: type, default, meaning, source.

    ``/context`` describes the VALUES of the settings; this endpoint describes
    the MODEL behind them, so a settings screen can render the help of a field
    next to its input (which type it accepts, whether it is required, its
    default and the API ``file:line`` that declares it). Unknown sections and
    paths are a 404 and list what is available.
    """
    normalized = _require_scope_permission(scope, user)

    schema = settings_assistant.settings_schema(
        normalized, section=section, path=path
    )
    if schema.get("error"):
        detail = {"error": schema["error"]}
        if schema.get("available"):
            detail["available"] = schema["available"]
        raise HTTPException(status_code=404, detail=detail)
    return schema


@router.get("/changes")
def get_changes(
    request: Request,
    scope: Optional[str] = None,
    status: str = "pending",
    user: CodxUser = Depends(get_authenticated_user),
) -> List[dict]:
    """List stored proposals (pending by default)."""
    settings = _settings(request)
    normalized = settings_assistant.normalize_scope(scope) if scope else None
    if normalized == settings_assistant.SCOPE_GLOBAL and (not user or user.role != "admin"):
        raise HTTPException(status_code=403, detail="Access denied. Admins only.")
    return settings_assistant.list_changes(settings, normalized, status=status)


@router.post("/changes/{change_id}/apply")
def apply_change(
    change_id: str,
    request: Request,
    user: CodxUser = Depends(get_authenticated_user),
) -> Any:
    """Apply a proposal the human approved in the panel."""
    settings = _settings(request)
    change = settings_assistant.get_change(settings, change_id)
    if change is None:
        raise HTTPException(status_code=404, detail="Change %s not found." % change_id)
    _require_scope_permission(change.get("scope"), user)

    try:
        applied = settings_assistant.apply_change(settings, change_id, user)
    except KeyError:
        raise HTTPException(status_code=404, detail="Change %s not found." % change_id)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        logger.exception("settings_assistant: cannot apply %s", change_id)
        raise HTTPException(status_code=400, detail="The change could not be applied: %s" % ex)

    return {
        "change": applied,
        "message": "Settings applied.",
    }


@router.post("/changes/{change_id}/discard")
def discard_change(
    change_id: str,
    request: Request,
    user: CodxUser = Depends(get_authenticated_user),
) -> Any:
    """Reject a proposal: the settings stay untouched."""
    settings = _settings(request)
    change = settings_assistant.get_change(settings, change_id)
    if change is None:
        raise HTTPException(status_code=404, detail="Change %s not found." % change_id)
    _require_scope_permission(change.get("scope"), user)

    try:
        discarded = settings_assistant.discard_change(settings, change_id, user)
    except KeyError:
        raise HTTPException(status_code=404, detail="Change %s not found." % change_id)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))

    return {"change": discarded, "message": "Change discarded."}
