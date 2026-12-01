"""
Short-lived delegated credentials for the codx-junior MCP server.

A profile that automates codx-junior must do it **as the user who asked**. The
profile runs inside the API process, so passing the user's browser session JWT
to a tool would turn a chat message into a full API credential. Instead the API
mints a *delegation token* for one turn:

* it identifies the user (``sub``/``username``),
* it is bound to one project (and optionally one chat),
* it expires in minutes (default 10, hard cap 1 hour),
* it is accepted **only** by the MCP server, never by the normal API
  authentication path (``typ`` is rejected by
  :meth:`codx.junior.security.user_management.UserSecurityManager.get_user_from_token`).

The token is signed with the installation signing secret, the same one used by
the session JWTs. Every worker can therefore validate it without shared state,
and rotating/removing the secret revokes every delegation at once.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

import jwt

from codx.junior.security.pat import is_pat_token

logger = logging.getLogger(__name__)

#: Claim that marks a JWT as a delegation token. It is deliberately different
#: from the session JWT shape (``{"username": ...}``) and is rejected by the
#: ordinary login path.
DELEGATION_TYPE = "codx_delegation"

#: Audience of the MCP server. A token minted for codx-junior cannot be replayed
#: against another service that shares the signing secret.
DELEGATION_AUDIENCE = "codx-junior-mcp"

#: Issuer recorded in the token (informational).
DELEGATION_ISSUER = "codx-junior"

#: Lifetime of one delegation. It only has to survive the tool call it is minted
#: for; 10 minutes leaves room for a slow MCP request.
DEFAULT_TTL_SECONDS = 600

#: Hard upper bound, even if the environment asks for more.
MAX_TTL_SECONDS = 3600

ENV_TTL_SECONDS = "CODX_JUNIOR_MCP_DELEGATION_TTL_SECONDS"


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def delegation_ttl_seconds() -> int:
    """
    Return the lifetime of a delegation token in seconds.

    The environment value is clamped to ``[60, MAX_TTL_SECONDS]`` so a typo can
    neither create a permanent credential nor a token that expires before the
    MCP call starts.
    """
    raw = str(os.environ.get(ENV_TTL_SECONDS) or "").strip()
    try:
        value = int(raw) if raw else DEFAULT_TTL_SECONDS
    except ValueError:
        value = DEFAULT_TTL_SECONDS
    return max(60, min(value, MAX_TTL_SECONDS))


def _signing_secret() -> str:
    """
    Return the installation signing secret.

    It is created on demand by :func:`codx.junior.global_settings.ensure_signing_secret`
    and shared by every worker of the installation.
    """
    from codx.junior.global_settings import (
        ensure_signing_secret,
        read_global_settings,
    )

    return ensure_signing_secret(settings=read_global_settings())


# ---------------------------------------------------------------------------
# Grant
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DelegationGrant:
    """Validated content of one delegation token."""

    username: str
    project_id: str = ""
    chat_id: str = ""
    scopes: Tuple[str, ...] = ()
    token_id: str = ""
    expires_at: int = 0

    def has_scope(self, scope: str) -> bool:
        """``True`` when the grant carries *scope* (or the wildcard)."""
        return "*" in self.scopes or scope in self.scopes


# ---------------------------------------------------------------------------
# Mint / verify
# ---------------------------------------------------------------------------


def _user_name(user: Any) -> str:
    """Return the username of a user model/object, or ``""``."""
    if user is None:
        return ""
    username = getattr(user, "username", None)
    if username is None and isinstance(user, dict):
        username = user.get("username")
    return str(username or "").strip()


def create_mcp_delegation_token(
    user: Any,
    *,
    project_id: str = "",
    chat_id: str = "",
    scopes: Optional[Iterable[str]] = None,
    ttl_seconds: Optional[int] = None,
    secret: Optional[str] = None,
) -> str:
    """
    Mint a short-lived token that lets the MCP server act as *user*.

    Args:
        user: User model (or mapping) with a ``username``.
        project_id: Project the delegation is bound to.
        chat_id: Optional conversation that triggered the delegation.
        scopes: Optional extra scopes. The MCP server normally relies on the
            user's project permissions; an empty list means "the user".
        ttl_seconds: Override the lifetime (clamped to
            :func:`delegation_ttl_seconds`).
        secret: Signing secret. Tests pass one; production uses the
            installation secret.

    Returns:
        The signed JWT.

    Raises:
        ValueError: When the user has no username.
    """
    username = _user_name(user)
    if not username:
        raise ValueError("a delegation token requires an authenticated user")

    now = int(time.time())
    ttl = delegation_ttl_seconds() if ttl_seconds is None else int(ttl_seconds)
    ttl = max(60, min(ttl, MAX_TTL_SECONDS))
    normalized_scopes: List[str] = []
    for scope in scopes or []:
        text = str(scope or "").strip()
        if text and text not in normalized_scopes:
            normalized_scopes.append(text)

    payload: Dict[str, Any] = {
        "typ": DELEGATION_TYPE,
        "iss": DELEGATION_ISSUER,
        "aud": DELEGATION_AUDIENCE,
        "sub": username,
        "username": username,
        "project_id": str(project_id or "").strip(),
        "chat_id": str(chat_id or "").strip(),
        "scopes": normalized_scopes,
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret or _signing_secret(), algorithm="HS256")


def resolve_mcp_delegation_token(
    token: str, *, secret: Optional[str] = None
) -> Optional[DelegationGrant]:
    """
    Validate *token* and return its :class:`DelegationGrant`, or ``None``.

    A PAT is never a delegation token; neither is a malformed JWT or a token
    signed with another secret. The function is intentionally silent: the
    caller answers one generic ``401`` so an attacker cannot distinguish
    "expired" from "wrong audience".
    """
    text = str(token or "").strip()
    if not text or is_pat_token(text) or text.count(".") != 2:
        return None
    try:
        payload = jwt.decode(
            text,
            secret or _signing_secret(),
            algorithms=["HS256"],
            audience=DELEGATION_AUDIENCE,
            issuer=DELEGATION_ISSUER,
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
        )
    except jwt.PyJWTError as ex:
        logger.debug("MCP delegation token rejected: %s", ex)
        return None
    if not isinstance(payload, dict) or payload.get("typ") != DELEGATION_TYPE:
        return None
    username = str(payload.get("username") or payload.get("sub") or "").strip()
    if not username:
        return None
    scopes: Tuple[str, ...] = tuple(
        str(scope) for scope in (payload.get("scopes") or []) if str(scope).strip()
    )
    try:
        expires_at = int(payload.get("exp") or 0)
    except (TypeError, ValueError):
        expires_at = 0
    return DelegationGrant(
        username=username,
        project_id=str(payload.get("project_id") or "").strip(),
        chat_id=str(payload.get("chat_id") or "").strip(),
        scopes=scopes,
        token_id=str(payload.get("jti") or ""),
        expires_at=expires_at,
    )


# Made with ❤️ by codx-junior
