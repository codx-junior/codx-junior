"""
Installation-wide personal access tokens (PATs) for the OpenAI-compatible API.

Why global
----------
A PAT is a machine credential for the *installation*, not for a person: an
automation (n8n, a CLI, a IDE plugin, a customer integration) must keep working
when the user who created it leaves, changes password or is disabled. So the
tokens live in the ``api_tokens`` section of the **global** settings - never in
``CodxUser``, never in a project - and a token carries no owner at all.

What a PAT authorises
---------------------
A PAT declares the **profiles** it can reach (``ApiToken.profiles``). The
profile is the routing unit of the OpenAI-compatible endpoint: the client sends
the profile name in the ``model`` field and the request is served by that
profile. An empty list - or ``["*"]`` - means "every profile already exposed
through the API" (``profile.api_settings.active``), while an explicit name is an
explicit grant and overrides that flag.

Security
--------
* The secret is returned exactly once, by :func:`create_token`.
* Only its SHA-256 digest (``token_hash``) is persisted, plus a short
  non-secret ``prefix`` so an admin can recognise a token in a list.
* Lookups compare digests with :func:`hmac.compare_digest`.
* The token is never logged: :func:`public_view` is what endpoints return.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets as _secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.global_settings import (
    read_global_settings,
    write_settings_section,
)
from codx.junior.model.model import ApiToken

logger = logging.getLogger(__name__)

#: Section of the global settings holding the tokens.
SECTION = "api_tokens"

#: Public prefix of every generated secret, so a leaked string is recognisable.
TOKEN_PREFIX = "cxj_pat_"

#: Bytes of entropy in a secret (URL-safe base64 makes it 43 characters).
TOKEN_BYTES = 32

#: Characters of the secret kept in clear for identification in a list.
PREFIX_LENGTH = 16

#: Minimum seconds between two ``last_used_at`` writes (a write rewrites the
#: whole settings section, so a busy token must not do it on every request).
TOUCH_INTERVAL_SECONDS = 300

_LOCK = threading.RLock()
_LAST_TOUCH: Dict[str, float] = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def utcnow() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def isoformat(value: Optional[datetime] = None) -> str:
    """Return an ISO-8601 UTC string for *value* (now by default)."""
    return (value or utcnow()).astimezone(timezone.utc).isoformat()


def parse_iso(value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 string into an aware datetime, ``None`` when invalid."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest of a token secret."""
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def token_prefix(token: str) -> str:
    """Return the non-secret prefix recorded with a token."""
    text = str(token or "")
    return text[:PREFIX_LENGTH]


def generate_token() -> str:
    """Generate a new secret: ``cxj_pat_`` followed by 32 random bytes."""
    return f"{TOKEN_PREFIX}{_secrets.token_urlsafe(TOKEN_BYTES)}"


def is_expired(token: Any, *, now: Optional[datetime] = None) -> bool:
    """Return True when *token* has an expiry in the past."""
    expires = parse_iso(getattr(token, "expires_at", None))
    if expires is None:
        return False
    return expires <= (now or utcnow())


def is_active(token: Any, *, now: Optional[datetime] = None) -> bool:
    """Return True when *token* is enabled and not expired."""
    return bool(getattr(token, "enabled", False)) and not is_expired(token, now=now)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------
def read_tokens() -> List[ApiToken]:
    """Return every stored token (hashes only). Invalid entries are skipped."""
    try:
        settings = read_global_settings()
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning("api_tokens: cannot read global settings: %s", ex)
        return []
    raw = getattr(settings, "api_tokens", None) or []
    tokens: List[ApiToken] = []
    for entry in raw:
        if isinstance(entry, ApiToken):
            tokens.append(entry)
            continue
        try:
            tokens.append(ApiToken(**entry) if isinstance(entry, dict) else ApiToken.parse_obj(entry))
        except Exception as ex:
            logger.warning("api_tokens: skipping invalid entry: %s", ex)
    return tokens


def write_tokens(tokens: List[ApiToken]) -> None:
    """Persist the whole token list in the ``api_tokens`` settings section."""
    write_settings_section(SECTION, [token.model_dump() for token in tokens])


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
def list_tokens() -> List[ApiToken]:
    """Return the stored tokens sorted by creation instant."""
    return sorted(read_tokens(), key=lambda token: getattr(token, "created_at", "") or "")


def get_token(token_id: str) -> Optional[ApiToken]:
    """Return one token by id (or ``None``)."""
    wanted = str(token_id or "")
    for token in read_tokens():
        if token.id == wanted:
            return token
    return None


def create_token(
    name: str,
    profiles: Optional[List[str]] = None,
    description: str = "",
    expires_at: Optional[str] = None,
) -> Tuple[ApiToken, str]:
    """
    Create a token and return ``(token, secret)``.

    The secret is returned here and never again: only its digest is stored.

    Args:
        name: Human label, required.
        profiles: Profiles (models) the token may use. Empty or ``["*"]`` means
            every profile exposed through the API.
        description: Free text note.
        expires_at: Optional ISO-8601 expiry.

    Raises:
        ValueError: When ``name`` is empty.
    """
    label = str(name or "").strip()
    if not label:
        raise ValueError("A token name is required")
    secret = generate_token()
    token = ApiToken(
        id=uuid.uuid4().hex,
        name=label,
        description=str(description or "").strip(),
        token_hash=hash_token(secret),
        prefix=token_prefix(secret),
        profiles=[str(profile).strip() for profile in (profiles or []) if str(profile).strip()],
        enabled=True,
        created_at=isoformat(),
        expires_at=str(expires_at).strip() if expires_at else None,
    )
    with _LOCK:
        tokens = read_tokens()
        tokens.append(token)
        write_tokens(tokens)
    logger.info(
        "api_tokens: created token %s (%s) for %s profile(s)",
        token.id,
        token.name,
        len(token.profiles) or "all exposed",
    )
    return token, secret


def update_token(token_id: str, **changes: Any) -> ApiToken:
    """
    Update the mutable fields of a token (``name``, ``description``,
    ``profiles``, ``enabled``, ``expires_at``).

    Raises:
        KeyError: When the token does not exist.
    """
    allowed = {"name", "description", "profiles", "enabled", "expires_at"}
    with _LOCK:
        tokens = read_tokens()
        for index, token in enumerate(tokens):
            if token.id != str(token_id):
                continue
            data = token.model_dump()
            for key, value in (changes or {}).items():
                if key not in allowed or value is None:
                    continue
                if key == "profiles":
                    data[key] = [str(p).strip() for p in value if str(p).strip()]
                elif key == "enabled":
                    data[key] = bool(value)
                else:
                    data[key] = str(value).strip()
            updated = ApiToken(**data)
            tokens[index] = updated
            write_tokens(tokens)
            return updated
    raise KeyError(f"Unknown api token: {token_id}")


def delete_token(token_id: str) -> bool:
    """Revoke (delete) a token. Returns True when something was removed."""
    wanted = str(token_id or "")
    with _LOCK:
        tokens = read_tokens()
        kept = [token for token in tokens if token.id != wanted]
        if len(kept) == len(tokens):
            return False
        write_tokens(kept)
    _LAST_TOUCH.pop(wanted, None)
    logger.info("api_tokens: revoked token %s", wanted)
    return True


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
def find_token(secret: str) -> Optional[ApiToken]:
    """
    Resolve a bearer secret to its token record.

    Disabled and expired tokens are ignored. The comparison is constant time on
    the digests, and ``last_used_at`` is refreshed (throttled).

    Returns:
        The matching :class:`ApiToken` or ``None``.
    """
    raw = str(secret or "").strip()
    if not raw:
        return None
    digest = hash_token(raw)
    for token in read_tokens():
        if not is_active(token):
            continue
        if hmac.compare_digest(str(token.token_hash or ""), digest):
            touch_token(token.id)
            return token
    return None


def touch_token(token_id: str, *, force: bool = False) -> None:
    """Record ``last_used_at`` for a token, at most every 5 minutes."""
    now_monotonic = time.monotonic()
    last = _LAST_TOUCH.get(str(token_id), 0.0)
    if not force and (now_monotonic - last) < TOUCH_INTERVAL_SECONDS:
        return
    _LAST_TOUCH[str(token_id)] = now_monotonic
    try:
        with _LOCK:
            tokens = read_tokens()
            for index, token in enumerate(tokens):
                if token.id != str(token_id):
                    continue
                data = token.model_dump()
                data["last_used_at"] = isoformat()
                tokens[index] = ApiToken(**data)
                write_tokens(tokens)
                return
    except Exception as ex:  # pragma: no cover - never break a request for this
        logger.warning("api_tokens: could not record last use of %s: %s", token_id, ex)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------
def public_view(token: ApiToken) -> Dict[str, Any]:
    """
    Return the token as an API/JSON object, WITHOUT the digest or the secret.

    This is the only representation endpoints and logs may use.
    """
    return {
        "id": token.id,
        "object": "api_token",
        "name": token.name,
        "description": token.description,
        "prefix": token.prefix,
        "profiles": list(token.profiles or []),
        "enabled": bool(token.enabled),
        "created_at": token.created_at,
        "last_used_at": token.last_used_at,
        "expires_at": token.expires_at,
        "expired": is_expired(token),
    }


def profile_names(token: Any) -> set:
    """Return the normalised profile grants of a token (empty set = all exposed)."""
    return {str(profile).strip() for profile in (getattr(token, "profiles", None) or []) if str(profile).strip()}


def allows_all_exposed(token: Any) -> bool:
    """Return True when the token delegates to ``api_settings.active``."""
    names = profile_names(token)
    return not names or "*" in names


# Made with ❤️ by codx-junior
