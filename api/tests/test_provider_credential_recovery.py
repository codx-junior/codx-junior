"""Credential rotation recovery in every provider client.

The provider rejects a key that was resolved from a stale settings snapshot
(``401 Authentication Fails, Your api key: ****wfwe is invalid``). DeepSeek only
echoes a mask, so this is the one failure that must be healed by resolving the
key again — exactly once, and NOT when the fresh resolution returns the same
value (that would burn a round with no chance of success).

Covered here:

* the run-scoped LLM gateway (``codx.junior.ai.llm_gateway``) — the layer that
  forwards browser-use model calls;
* the provider embeddings client
  (``codx.junior.knowledge.knowledge_lancedb.ProviderEmbeddingsModel``) — the
  layer that serves knowledge search.

The chat agent's own recovery is covered by
``tests/test_ai_provider_key_refresh.py``.

Run with pytest from ``api/``.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest

SECRET = "test-secret"

AUTH_RESPONSE = (
    401,
    {
        "error": {
            "message": "Authentication Fails, Your api key: ****wfwe is invalid",
            "type": "authentication_error",
            "code": "authentication_error",
        }
    },
)
OK_RESPONSE = (
    200,
    {
        "id": "req-1",
        "choices": [{"message": {"content": "hi"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    },
)


class _ProviderAuthError(Exception):
    """An OpenAI-compatible credential rejection (HTTP 401)."""

    status_code = 401


class _FakeAnalytics:
    def __init__(self):
        self.calls = []

    def record_token_usage(self, **kwargs):
        self.calls.append(kwargs)


# ── LLM gateway ──────────────────────────────────────────────────────────────


class _RotatingLLM:
    """Resolved AI settings of one provider request."""

    provider = "deepseek"
    api_url = "https://api.deepseek.com/v1"
    input_k_tokens_cxjcoins = 0.01
    output_k_tokens_cxjcoins = 0.02

    def __init__(self, api_key):
        self.api_key = api_key
        self.model = "deepseek-flash"


class _RotatingSettings:
    """Project settings whose provider key the operator rotates mid-run."""

    project_id = "project-1"
    project_name = "project"
    llm_model = "deepseek-flash"

    def __init__(self, codx_path, key="sk-old"):
        self.codx_path = str(codx_path)
        self.key = key

    def get_llm_settings(self, llm_model=None):
        return _RotatingLLM(self.key)


def _gateway_module():
    from codx.junior.ai import llm_gateway

    return llm_gateway


def _open_run(gateway, settings):
    """Mint a run token without touching the real signing secret."""
    original = gateway._signing_secret
    gateway._signing_secret = lambda: SECRET
    try:
        return gateway.open_run(
            settings,
            chat_id="chat-1",
            browser_session_id="session-1",
            username="alice",
            chat_budget_cxj=None,
            chat_start_cost_cxj=0.0,
        )
    finally:
        gateway._signing_secret = original


def _post_recorder(responses, on_reject=None):
    """Return (http_post, seen): yields *responses* in order, records the calls.

    ``on_reject`` runs after a 401 answer, which is how these tests model the
    operator rotating the credential while the run is in flight.
    """
    queue = list(responses)
    seen = []

    async def http_post(url, headers, payload):
        seen.append({"url": url, "headers": dict(headers), "payload": payload})
        status, body = queue.pop(0)
        if status == 401 and on_reject is not None:
            on_reject()
        return status, body

    return http_post, seen


def _gateway(settings, http_post):
    gateway = _gateway_module()
    return gateway, gateway.LlmGateway(
        analytics=_FakeAnalytics(),
        http_post=http_post,
        settings_lookup=lambda project_id: settings,
        user_lookup=lambda username: None,
        secret=SECRET,
        token_counter=lambda text, model=None: 1,
    )


def _chat(settings, http_post):
    gateway, client = _gateway(settings, http_post)
    run = _open_run(gateway, settings)
    return gateway, asyncio.run(
        client.chat_completions(
            {"messages": [{"role": "user", "content": "hi"}], "stream": False},
            run.token,
        )
    )


def test_the_gateway_retries_once_with_the_rotated_key(tmp_path):
    settings = _RotatingSettings(tmp_path, "sk-old")
    http_post, seen = _post_recorder(
        [AUTH_RESPONSE, OK_RESPONSE],
        # The key is rotated while the run is in flight: the retry must use it.
        on_reject=lambda: setattr(settings, "key", "sk-new"),
    )

    _, (body, headers) = _chat(settings, http_post)

    assert len(seen) == 2, "a rejected credential must be retried exactly once"
    assert seen[0]["headers"]["authorization"] == "Bearer sk-old"
    assert seen[1]["headers"]["authorization"] == "Bearer sk-new", (
        "the retry must carry the freshly resolved key"
    )
    assert body["id"] == "req-1"
    assert headers["x-codx-run-id"]


def test_the_gateway_does_not_retry_a_key_that_did_not_change(tmp_path):
    settings = _RotatingSettings(tmp_path, "sk-bad")
    http_post, seen = _post_recorder([AUTH_RESPONSE, OK_RESPONSE])

    gateway, error = None, None
    with pytest.raises(Exception) as raised:
        _chat(settings, http_post)
    error = raised.value
    gateway = _gateway_module()

    assert isinstance(error, gateway.LlmGatewayError)
    assert error.status == 401
    assert error.code == "provider_error"
    assert "Authentication Fails" in str(error)
    assert len(seen) == 1, "an unchanged key must not be sent twice"


def test_a_non_authentication_error_is_not_retried(tmp_path):
    settings = _RotatingSettings(tmp_path, "sk-old")
    http_post, seen = _post_recorder(
        [(400, {"error": {"message": "maximum context length exceeded"}}), OK_RESPONSE],
        on_reject=lambda: setattr(settings, "key", "sk-new"),
    )

    with pytest.raises(Exception) as raised:
        _chat(settings, http_post)

    assert getattr(raised.value, "status", None) == 400
    assert len(seen) == 1, "only a rejected credential is worth a second call"


# ── Provider embeddings ──────────────────────────────────────────────────────


class _RotatingEmbeddingSettings:
    """Project settings whose embeddings key changes between resolutions."""

    def __init__(self, keys):
        self._keys = list(keys)
        self.calls = 0

    def get_embeddings_settings(self):
        index = min(self.calls, len(self._keys) - 1)
        self.calls += 1
        return SimpleNamespace(
            api_url="https://api.deepseek.com/v1",
            api_key=self._keys[index],
            model="deepseek-embed",
        )


def _fake_openai(attempts, good_key):
    """Patch target for ``openai.OpenAI``, bound to the key it is built with."""

    class _Embeddings:
        def __init__(self, api_key):
            self.api_key = api_key

        def create(self, model=None, input=None):
            attempts.append(self.api_key)
            if self.api_key != good_key:
                raise _ProviderAuthError(
                    "Error code: 401 - Authentication Fails, Your api key: ****wfwe is invalid"
                )
            return SimpleNamespace(
                data=[
                    SimpleNamespace(index=index, embedding=[0.1, 0.2])
                    for index, _ in enumerate(input or [])
                ]
            )

    class _Client:
        def __init__(self, api_key=None, base_url=None, timeout=None):
            self.api_key = api_key
            self.embeddings = _Embeddings(api_key)

    return _Client


def test_embeddings_retry_once_with_the_rotated_key():
    from codx.junior.knowledge import knowledge_lancedb as db

    attempts = []
    settings = _RotatingEmbeddingSettings(["sk-old", "sk-new"])
    model = db.ProviderEmbeddingsModel(settings.get_embeddings_settings(), settings=settings)

    with patch("openai.OpenAI", _fake_openai(attempts, "sk-new")):
        vectors = model.embed_documents(["hello"])

    assert attempts == ["sk-old", "sk-new"], (
        "the embeddings client must re-resolve the key once and retry"
    )
    assert vectors == [[0.1, 0.2]]
    assert model.api_key == "sk-new"


def test_embeddings_raise_when_the_key_did_not_change():
    from codx.junior.knowledge import knowledge_lancedb as db

    attempts = []
    settings = _RotatingEmbeddingSettings(["sk-bad"])
    model = db.ProviderEmbeddingsModel(settings.get_embeddings_settings(), settings=settings)

    with patch("openai.OpenAI", _fake_openai(attempts, "sk-new")):
        with pytest.raises(_ProviderAuthError):
            model.embed_documents(["hello"])

    assert attempts == ["sk-bad"], "an unchanged key must not be sent twice"


def test_embeddings_without_project_settings_are_not_retried():
    from codx.junior.knowledge import knowledge_lancedb as db

    attempts = []
    model = db.ProviderEmbeddingsModel(
        SimpleNamespace(
            api_url="https://api.deepseek.com/v1",
            api_key="sk-bad",
            model="deepseek-embed",
        )
    )

    with patch("openai.OpenAI", _fake_openai(attempts, "sk-new")):
        with pytest.raises(_ProviderAuthError):
            model.embed_documents(["hello"])

    assert attempts == ["sk-bad"], "without settings there is nothing to resolve"


def test_embeddings_other_errors_are_not_retried():
    from codx.junior.knowledge import knowledge_lancedb as db

    attempts = []

    class _Client:
        def __init__(self, api_key=None, base_url=None, timeout=None):
            self.embeddings = self

        def create(self, model=None, input=None):
            attempts.append("called")
            raise ValueError("invalid input")

    settings = _RotatingEmbeddingSettings(["sk-old", "sk-new"])
    model = db.ProviderEmbeddingsModel(settings.get_embeddings_settings(), settings=settings)

    with patch("openai.OpenAI", _Client):
        with pytest.raises(ValueError):
            model.embed_documents(["hello"])

    assert attempts == ["called"]
