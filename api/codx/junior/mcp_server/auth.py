"""
Authentication and project authorization for the codx-junior MCP server.

The MCP server accepts three credentials, in this order:

* **personal access token** (``cxj_pat_...``): a machine credential for an
  external app. Its scopes decide read/write and, when it has a legacy owner,
  the owner's project permissions still apply. A global token has no user, so it
  can only act on the project it is bound to.
* **delegation token**: minted by the API for one agent turn
  (:mod:`codx.junior.security.delegation`). It always carries a real user and a
  project binding; project permissions are re-checked on every call.
* **session / workspace token**: the browser session (or the scoped workspace
  token). Used by the UI and by tests; project permissions apply.

Every tool resolves its project here. A delegation is only the *who*: it never
skips the ``UserSecurityManager`` permission walk, so a profile acting as a user
can do exactly what that user can do in the UI.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request

from codx.junior.mcp_server.errors import McpToolError
from codx.junior.security.pat import (
    PAT_EXPIRED,
    PAT_REVOKED,
    PATRecord,
    PATStore,
    SCOPE_API_READ,
    SCOPE_API_WRITE,
    is_pat_token,
)
from codx.junior.security.workspace_api import extract_auth_token, normalize_token

logger = logging.getLogger(__name__)

#: Credential kinds reported by ``codx_whoami``.
CREDENTIAL_SESSION = "session"
CREDENTIAL_PAT = "pat"
CREDENTIAL_DELEGATION = "delegation"

#: Prefix of the cache entry left on ``request.state``.
_PRINCIPAL_STATE_KEY = "_codx_mcp_principal"


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------


@dataclass
class McpPrincipal:
    """The identity one MCP request acts as."""

    credential: str
    user: Optional[Any] = None
    pat: Optional[PATRecord] = None
    project_id: str = ""
    chat_id: str = ""

    @property
    def username(self) -> str:
        """Username of the effective user (``""`` for a global PAT)."""
        return str(getattr(self.user, "username", "") or "")

    @property
    def is_global(self) -> bool:
        """``True`` for a PAT that belongs to no account."""
        return self.user is None

    def has_scope(self, scope: str) -> bool:
        """
        ``True`` when this credential grants *scope*.

        A session or a delegation is bounded by the user's project permissions,
        not by token scopes. A PAT is bounded by both. Write implies read: a
        token allowed to change a board may certainly list it.
        """
        if self.pat is None:
            return True
        if self.pat.has_scope(scope):
            return True
        if scope == SCOPE_API_READ and self.pat.has_scope(SCOPE_API_WRITE):
            return True
        return False


def delegated_principal(
    user: Any, *, project_id: str = "", chat_id: str = ""
) -> McpPrincipal:
    """
    Build the in-process principal used by the ``codx_api`` agent tool.

    The HTTP path produces the same object from a signed delegation token. The
    fallback path (loopback HTTP unavailable) builds it directly from the
    already-authenticated turn, so both paths run the same authorization code.
    """
    return McpPrincipal(
        credential=CREDENTIAL_DELEGATION,
        user=user,
        project_id=str(project_id or "").strip(),
        chat_id=str(chat_id or "").strip(),
    )


# ---------------------------------------------------------------------------
# HTTP errors
# ---------------------------------------------------------------------------


def _auth_error(status_code: int, code: str, message: str) -> HTTPException:
    """Build the stable ``{code, message}`` error body used across the API."""
    return HTTPException(
        status_code=int(status_code),
        detail={"code": str(code), "message": str(message)},
        headers={"WWW-Authenticate": 'Bearer realm="codx-junior"'}
        if status_code == 401
        else None,
    )


# ---------------------------------------------------------------------------
# Credential resolution
# ---------------------------------------------------------------------------


def _load_user(username: str) -> Optional[Any]:
    """Return the stored user or ``None`` (disabled accounts are rejected later)."""
    from codx.junior.security.user_management import UserSecurityManager

    return UserSecurityManager().find_user(username=username)


def _pat_principal(token: str) -> McpPrincipal:
    """Resolve a personal access token, including its optional owner."""
    record, reason = PATStore().verify_with_reason(token)
    if record is None:
        messages = {
            PAT_REVOKED: "This personal access token has been revoked.",
            PAT_EXPIRED: "This personal access token has expired.",
        }
        raise _auth_error(
            401,
            "invalid_credentials",
            messages.get(reason, "Invalid personal access token."),
        )

    user = None
    if record.username:
        user = _load_user(record.username)
        if user is None:
            raise _auth_error(
                401,
                "invalid_credentials",
                "The account that owns this token no longer exists.",
            )
        if getattr(user, "disabled", False):
            raise _auth_error(
                403,
                "pat_owner_disabled",
                "The account that owns this token is disabled.",
            )

    return McpPrincipal(
        credential=CREDENTIAL_PAT,
        user=user,
        pat=record,
        project_id=str(record.project_id or "").strip(),
    )


def _delegation_principal(token: str) -> Optional[McpPrincipal]:
    """Resolve a delegated MCP token, or ``None`` when it is not one."""
    from codx.junior.security.delegation import resolve_mcp_delegation_token

    grant = resolve_mcp_delegation_token(token)
    if grant is None:
        return None
    user = _load_user(grant.username)
    if user is None:
        raise _auth_error(
            401,
            "invalid_credentials",
            "The account delegated to this MCP request no longer exists.",
        )
    if getattr(user, "disabled", False):
        raise _auth_error(
            403,
            "delegation_user_disabled",
            "The account delegated to this MCP request is disabled.",
        )
    return McpPrincipal(
        credential=CREDENTIAL_DELEGATION,
        user=user,
        project_id=grant.project_id,
        chat_id=grant.chat_id,
    )


def _session_principal(request: Request) -> Optional[McpPrincipal]:
    """Resolve the browser session / workspace credential of *request*."""
    from codx.junior.security.user_management import resolve_request_user

    user = resolve_request_user(request)
    if user is None or getattr(user, "disabled", False):
        return None
    return McpPrincipal(credential=CREDENTIAL_SESSION, user=user)


def resolve_principal(request: Request) -> McpPrincipal:
    """
    Authenticate one MCP HTTP request.

    Raises:
        HTTPException: 401 when no usable credential is present, 403 when the
            account behind a valid credential is disabled.
    """
    state = getattr(request, "state", None)
    cached = getattr(state, _PRINCIPAL_STATE_KEY, None) if state is not None else None
    if isinstance(cached, McpPrincipal):
        return cached

    token, _header = extract_auth_token(request)
    if not token:
        # Many MCP clients can only set a custom header map. Accept the same
        # ``x-api-key`` alias as the OpenAI-compatible public API so a token can
        # be configured once for both surfaces.
        token = normalize_token(request.headers.get("x-api-key") or "")
    if not token:
        raise _auth_error(
            401,
            "missing_credentials",
            "The MCP server requires a credential: send "
            "'Authorization: Bearer <session token or cxj_pat_...>'.",
        )

    if is_pat_token(token):
        principal = _pat_principal(token)
    else:
        delegation = _delegation_principal(token)
        if delegation is not None:
            principal = delegation
        else:
            principal = _session_principal(request)
            if principal is None:
                raise _auth_error(
                    401,
                    "invalid_credentials",
                    "Invalid, expired or unusable MCP credentials.",
                )

    if state is not None:
        try:
            setattr(state, _PRINCIPAL_STATE_KEY, principal)
        except Exception:  # pragma: no cover - state is a plain namespace
            pass
    return principal


# ---------------------------------------------------------------------------
# Project resolution and authorization
# ---------------------------------------------------------------------------


def _project_catalogue() -> List[Any]:
    """Return every known project (a fresh discovery snapshot)."""
    from codx.junior.project.project_discover import find_all_projects

    return list(find_all_projects().values())


def _find_project(wanted: str, projects: Optional[List[Any]] = None) -> Optional[Any]:
    """Resolve a project by id or display name (case-insensitive)."""
    text = str(wanted or "").strip()
    if not text:
        return None
    for project in projects if projects is not None else _project_catalogue():
        if str(getattr(project, "project_id", "") or "") == text:
            return project
        if str(getattr(project, "project_name", "") or "").lower() == text.lower():
            return project
    return None


def _matches_project(project: Any, wanted: str) -> bool:
    """``True`` when *wanted* is the id or name of *project*."""
    text = str(wanted or "").strip().lower()
    return text in {
        str(getattr(project, "project_id", "") or "").lower(),
        str(getattr(project, "project_name", "") or "").lower(),
    }


def project_permission(principal: McpPrincipal, project: Any) -> str:
    """
    Return the effective permission of *principal* on *project*.

    A global PAT has no account, so it only reaches the project it is bound to;
    the binding itself is the grant. Every user-bound credential (session,
    delegation or legacy PAT) is checked against the project catalogue with the
    same inherited-permission walk as the project list.
    """
    if principal.user is None:
        return "token" if principal.project_id and _matches_project(
            project, principal.project_id
        ) else ""
    from codx.junior.project.project_discover import find_user_project_permissions

    return str(find_user_project_permissions(principal.user, project) or "")


def accessible_projects(principal: McpPrincipal) -> List[Any]:
    """
    Return the projects *principal* may read.

    A bound credential (delegation or PAT) is limited to its project. A bound
    delegation/PAT whose project no longer exists or is not accessible returns
    an empty list rather than failing the whole call (``codx_whoami`` still
    works and explains the state).
    """
    if principal.project_id:
        project = _find_project(principal.project_id)
        if project is None:
            return []
        return [project] if project_permission(principal, project) else []

    if principal.user is None:
        # A global PAT without a project binding cannot guess a project.
        return []

    from codx.junior.project.project_discover import (
        find_all_user_projects,
        is_project_visible,
    )

    return [
        project
        for project in find_all_user_projects(principal.user)
        if is_project_visible(project)
    ]


def resolve_project(principal: McpPrincipal, project_id: str = "") -> Any:
    """
    Resolve and authorize the project of one tool call.

    Resolution order:

    1. a bound credential always uses its project (a different explicit
       ``project_id`` is a permission error, never a switch);
    2. an explicit ``project_id``/project name;
    3. the only accessible project, when there is exactly one.

    Args:
        principal: Authenticated MCP principal.
        project_id: Value received in the tool arguments (optional).

    Returns:
        The authorized :class:`~codx.junior.settings.CODXJuniorSettings`.

    Raises:
        McpToolError: 403 when the principal cannot access the project, 404 when
            the project does not exist, 400 when a project must be selected.
    """
    requested = str(project_id or "").strip()
    bound = str(principal.project_id or "").strip()

    if bound:
        project = _find_project(bound)
        if project is None:
            raise McpToolError(
                f"The project bound to this credential ('{bound}') does not exist.",
                code="project_not_found",
                status=404,
            )
        if requested and not _matches_project(project, requested):
            raise McpToolError(
                "This credential is bound to project "
                f"'{bound}' and cannot access '{requested}'.",
                code="project_scope_denied",
                status=403,
            )
        if not project_permission(principal, project):
            raise McpToolError(
                f"You do not have access to project '{bound}'.",
                code="project_access_denied",
                status=403,
            )
        return project

    if requested:
        projects = _project_catalogue()
        project = _find_project(requested, projects=projects)
        if project is None:
            raise McpToolError(
                f"Project '{requested}' was not found.",
                code="project_not_found",
                status=404,
            )
        if not project_permission(principal, project):
            raise McpToolError(
                f"You do not have access to project '{requested}'.",
                code="project_access_denied",
                status=403,
            )
        return project

    if principal.user is None:
        raise McpToolError(
            "This token is not bound to a project. Create an MCP token from "
            "Account settings → Personal access tokens while the target "
            "project is open, or pass a token bound to that project.",
            code="project_binding_required",
            status=403,
        )

    projects = accessible_projects(principal)
    if not projects:
        raise McpToolError(
            "You do not have access to any project.",
            code="project_access_denied",
            status=403,
        )
    if len(projects) == 1:
        return projects[0]

    names = ", ".join(
        sorted(
            str(getattr(project, "project_name", "") or getattr(project, "project_id", ""))
            for project in projects
        )
    )
    raise McpToolError(
        "Several projects are accessible; pass 'project_id' explicitly. "
        f"Available projects: {names}.",
        code="project_required",
        status=400,
    )


def require_scope(principal: McpPrincipal, scope: str) -> None:
    """
    Raise a tool error when a PAT lacks *scope*.

    Session and delegation credentials have no token scopes: their bound is the
    user's own permission on the project.
    """
    if principal.has_scope(scope):
        return
    raise McpToolError(
        "This personal access token lacks the required scope "
        f"'{scope}'. Add it to the token from Account settings → Personal "
        "access tokens.",
        code="insufficient_scope",
        status=403,
    )


def project_summary(project: Any, permission: str = "") -> Dict[str, Any]:
    """Return the non-secret project fields used by the MCP tools."""
    data = {
        "project_id": str(getattr(project, "project_id", "") or ""),
        "project_name": str(getattr(project, "project_name", "") or ""),
        "path": str(
            getattr(project, "abs_project_path", "")
            or getattr(project, "project_path", "")
            or ""
        ),
    }
    if permission:
        data["permissions"] = permission
    return data


# Made with ❤️ by codx-junior
