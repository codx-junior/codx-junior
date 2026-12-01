"""
Classification of chat-turn failures: retryable or terminal.

A resume that fails is normally retried (``CODX_JUNIOR_CHAT_TURN_MAX_ATTEMPTS``),
because a restart race, a provider hiccup or a timeout is transient: the next
sweep has a real chance of finishing the turn.

Some failures are NOT transient, and retrying them only burns the attempt budget
and leaves the user with three "Restarting turn…" notices and no answer: an
authentication error (401), a permission error (403), a model that does not exist
for the configured provider (404 / *"LLM model not found"*), a malformed request
or an exhausted quota. The real instance showed exactly that:

    turn_resumed → turn_failed "LLM model not found: "                (attempt 1/3)
    turn_resumed → turn_failed "... 401 Authentication Fails ..."     (attempt 1/3)

Those turns must fail ONCE, on the spot, with a readable reason the user can act
on (fix the provider settings), instead of being restarted until the bound is
reached. Everything that is not recognised here stays retryable: guessing wrong
in the retryable direction costs one extra attempt, guessing wrong in the
terminal direction would throw away work that could have finished.
"""

from __future__ import annotations

import re
from typing import Any

# Substrings (lower-cased) that mean "the provider will answer the same way
# forever". They come from the messages OpenAI-compatible providers return.
TERMINAL_PATTERNS = (
    "authentication fails",
    "authentication failed",
    "authentication error",
    "unauthorized",
    "invalid api key",
    "incorrect api key",
    "api key not valid",
    "invalid_api_key",
    "no auth credentials",
    "permission denied",
    "insufficient_quota",
    "exceeded your current quota",
    "quota exceeded",
    "model not found",
    "model_not_found",
    "no such model",
    "does not exist or you do not have access",
    "invalid_request_error",
    "maximum context length",
    "context_length_exceeded",
)

# HTTP status codes that are terminal for a retry: the request itself is wrong
# (credentials, permission, endpoint), so repeating it cannot succeed.
TERMINAL_STATUS_CODES = (401, 403)
_STATUS_RE = re.compile(r"\b(401|403)\b")


def is_terminal_error(error: Any) -> bool:
    """
    Return True when retrying *error* cannot possibly succeed.

    Args:
        error: Exception, string or ``None`` raised by a resume attempt.

    Returns:
        True for authentication/permission/model configuration failures.
    """
    text = "" if error is None else str(error)
    if not text.strip():
        return False
    lowered = text.lower()
    if any(pattern in lowered for pattern in TERMINAL_PATTERNS):
        return True
    return bool(_STATUS_RE.search(lowered))


def explain_terminal_error(error: Any) -> str:
    """
    Return a short, actionable explanation of a terminal failure.

    Args:
        error: Exception or string of the failed attempt.

    Returns:
        One sentence the user can act on (never an empty string).
    """
    text = " ".join(("" if error is None else str(error)).split())
    lowered = text.lower()
    if "401" in lowered or "authentication" in lowered or "api key" in lowered or "unauthorized" in lowered:
        return (
            "the AI provider rejected the credentials (401 Unauthorized). "
            "Check the provider API key in the AI settings and send the "
            "message again."
        )
    if "403" in lowered or "permission denied" in lowered:
        return (
            "the AI provider refused the request (403 Forbidden): the "
            "credentials are not allowed to use that model."
        )
    if "model" in lowered and ("not found" in lowered or "no such model" in lowered):
        return (
            "the configured AI model does not exist for this provider. Pick a "
            "valid model in the AI settings and send the message again."
        )
    if "quota" in lowered or "billing" in lowered:
        return (
            "the AI provider quota is exhausted. Add credit to the provider "
            "account and send the message again."
        )
    detail = text[:200] if text else "the provider returned an error"
    return f"the AI provider rejected the request: {detail}"
