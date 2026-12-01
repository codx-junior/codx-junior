"""
Tests for the chat-turn failure classifier.

Retrying a resume only makes sense while the failure is transient. A provider
that answers 401, refuses the model or reports an exhausted quota must fail the
turn once, with an actionable message, instead of burning the attempt budget.

Run with::

    cd api && pytest tests/chat/test_turn_errors.py -q
"""

from codx.junior.chat.turn_errors import explain_terminal_error, is_terminal_error


def test_authentication_and_model_failures_are_terminal():
    """The real instance died on these two: 401 and 'LLM model not found'."""
    assert is_terminal_error("LLM model not found: ")
    assert is_terminal_error("Error code: 401 - Authentication Fails")
    assert is_terminal_error("invalid_api_key")
    assert is_terminal_error("403 Forbidden: permission denied")
    assert is_terminal_error("insufficient_quota")


def test_transient_failures_stay_retryable():
    """A restart race, a timeout or a dropped connection must be retried."""
    assert not is_terminal_error("model temporarily unavailable")
    assert not is_terminal_error("Connection reset by peer")
    assert not is_terminal_error("Read timed out")
    assert not is_terminal_error(None)
    assert not is_terminal_error("")


def test_the_explanation_tells_the_user_what_to_fix():
    """A terminal failure must never surface as a silent 'processing' state."""
    assert "API key" in explain_terminal_error("401 Authentication Fails")
    assert "model" in explain_terminal_error("LLM model not found: ")
    assert "credit" in explain_terminal_error("insufficient_quota")
    assert explain_terminal_error("boom") == (
        "the AI provider rejected the request: boom"
    )
    assert explain_terminal_error(None)
