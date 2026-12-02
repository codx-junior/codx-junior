"""
Credential-rejection detection shared by every provider client.

Why
---
A provider answers ``401 Authentication Fails, Your api key: ****wfwe is
invalid`` (DeepSeek) when the key it received is not the one currently
configured. In codx-junior that happens *intermittently*: the credential is
materialised when a client is built from a settings snapshot (``read_global_settings``
memoises the assembled settings for ``GLOBAL_SETTINGS_CACHE_SECONDS``), so a
long-lived client keeps sending a key that was rotated a moment ago — after a
write in Settings > Secrets, by another process, or because a placeholder was
replaced. The provider only echoes a mask, so the 401 is unattributable and
looks random.

The only failure a FRESH resolution of the key can heal is exactly that one, so
the rule lives here instead of being re-implemented (slightly differently) by
the chat agent (:mod:`codx.junior.ai.smol.smol_agent`), the run-scoped LLM
gateway (:mod:`codx.junior.ai.llm_gateway`) and the embeddings client
(:mod:`codx.junior.knowledge.knowledge_lancedb`).

Deliberately excluded: a permission error (403), an invalid payload (400) and a
transport failure. Retrying those with a new key only burns another round.

Stdlib only: the LLM gateway is loaded by path in its tests and must not pull
the API dependency tree.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

from typing import Any, Optional

#: Statuses that mean "the credential was rejected" rather than "the request was
#: wrong": a 401 is the one failure a FRESH resolution of the key can fix.
AUTHENTICATION_STATUS_CODES = (401,)

#: Substrings (lower-cased) of the credential rejections of OpenAI-compatible
#: providers. DeepSeek answers ``Authentication Fails, Your api key: ****wfwe is
#: invalid`` without a stable error code, so the text is matched too.
AUTHENTICATION_PATTERNS = (
    "authentication fails",
    "authentication failed",
    "authentication_error",
    "invalid api key",
    "incorrect api key",
    "api key not valid",
    "invalid_api_key",
    "no auth credentials",
)


def status_code_of(value: Any) -> Optional[int]:
    """
    Return the HTTP status carried by *value*, when it carries one.

    Accepts an exception (``status_code``, or ``response.status_code`` for the
    ``httpx``/``openai`` hierarchy) or a bare status.

    Args:
        value: Exception, status code or anything else.

    Returns:
        The status code as an int, or None.
    """
    if isinstance(value, int):
        return value
    status = getattr(value, "status_code", None)
    if status is None:
        status = getattr(getattr(value, "response", None), "status_code", None)
    try:
        return int(status)
    except (TypeError, ValueError):
        return None


def provider_error_text(response: Any) -> str:
    """
    Return the human message of an OpenAI-compatible error body.

    Args:
        response: Decoded JSON body (usually ``{"error": {"message": ...}}``).

    Returns:
        The provider's message, or the stringified body, or ``""``.
    """
    if isinstance(response, dict):
        error = response.get("error")
        message = error.get("message") if isinstance(error, dict) else str(error or "")
        return message or str(response)[:500]
    return "" if response is None else str(response)[:500]


def is_authentication_failure(status: Any, text: str = "") -> bool:
    """
    Tell whether an HTTP status + body mean "the credential was rejected".

    Used where the provider answer is an HTTP status and a JSON body instead of
    an exception (the LLM gateway forwards the call itself).

    Args:
        status: HTTP status code (or an exception carrying it).
        text: Provider error text, matched against the credential patterns.

    Returns:
        True for HTTP 401 / an explicit credential rejection.
    """
    if status_code_of(status) in AUTHENTICATION_STATUS_CODES:
        return True
    lowered = str(text or "").lower()
    return any(pattern in lowered for pattern in AUTHENTICATION_PATTERNS)


def is_authentication_error(ex: BaseException) -> bool:
    """
    Tell whether *ex* is the provider rejecting the CREDENTIAL.

    Only this class of failure can be healed by resolving the API key again, so
    the recovery path must not confuse it with a permission error (403), an
    invalid payload (400) or a transport failure: retrying those with a new key
    would just burn a round.

    Args:
        ex: Exception raised by the provider client.

    Returns:
        True for HTTP 401 / an explicit credential rejection.
    """
    return is_authentication_failure(ex, str(ex))
