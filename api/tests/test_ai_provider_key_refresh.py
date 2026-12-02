"""Credential self-heal: an intermittent provider 401 must not kill the turn.

The provider key is resolved per call from the Secrets vault through a cached
settings snapshot, so a rotated secret, a settings write racing the read or a
just-replaced placeholder can leave ONE request holding an outdated value while
the surrounding ones are fine. DeepSeek answers that request with the opaque

    401 - Authentication Fails, Your api key: ****wfwe is invalid

which names only a mask: the failure looks random and cannot be attributed.

These tests pin the recovery the agent now performs:

* a 401 re-resolves the key from FRESH settings and retries the request once;
* a 401 whose fresh key is identical is a real credential problem and is
  re-raised (never retried in a loop);
* any other failure is raised untouched;
* the credential SOURCE is tracked and reported, so a 401 names where the key
  came from instead of only the provider's mask.
"""

from types import SimpleNamespace

import pytest

from codx.junior.ai.smol.smol_agent import SmolAgent, _is_authentication_error


class ProviderAuthError(Exception):
    """Stand-in for ``openai.AuthenticationError`` (HTTP 401)."""

    status_code = 401

    def __init__(
        self,
        message: str = (
            "Error code: 401 - Authentication Fails, Your api key: ****wfwe "
            "is invalid (request_id: 8510024d-3e77-48af-b5b7-ae7a292b34e5)"
        ),
    ) -> None:
        super().__init__(message)


def agent_settings(api_key: str, api_url: str = "https://api.deepseek.com/v1"):
    settings = SimpleNamespace()
    settings.project_id = "project-1"
    settings.project_name = "Project"
    settings.get_llm_settings = lambda llm_model=None: SimpleNamespace(
        model="deepseek-flash",
        provider="Deepseek",
        api_key=api_key,
        api_url=api_url,
        system="",
        temperature=0.7,
        tool_timeout_seconds=None,
        tool_parallelism=None,
        input_k_tokens_cxjcoins=0.0,
        output_k_tokens_cxjcoins=0.0,
    )
    return settings


class FakeOpenAI:
    """OpenAI double: records every client built and replays scripted outcomes."""

    def __init__(self, responses):
        self.responses = responses
        self.clients = []  # init kwargs of every client created

    def __call__(self, **kwargs):
        self.clients.append(dict(kwargs))
        completions = SimpleNamespace(create=self._create)
        return SimpleNamespace(chat=SimpleNamespace(completions=completions))

    def _create(self, **kwargs):
        outcome = self.responses.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@pytest.fixture
def no_thinking_plumbing(monkeypatch):
    """Isolate the credential logic from the thinking-mode payload plumbing."""
    monkeypatch.setattr(SmolAgent, "_prepare_thinking_messages", lambda self, m, k: 0)
    monkeypatch.setattr(SmolAgent, "_thinking_kwargs", lambda self, k: dict(k))


def build_agent(monkeypatch, api_key: str, responses, api_url="https://api.deepseek.com/v1"):
    for env_name in ("DEEPSEEK_API_KEY", "CODX_JUNIOR_AI_API_KEY"):
        monkeypatch.delenv(env_name, raising=False)
    fake = FakeOpenAI(responses)
    monkeypatch.setattr("codx.junior.ai.smol.smol_agent.OpenAI", fake)
    agent = SmolAgent(
        settings=agent_settings(api_key, api_url=api_url), user=None, harness=False
    )
    return agent, fake


def patch_fresh_key(monkeypatch, api_key):
    """Make the FRESH resolution (cache bypassed) return *api_key*."""
    import codx.junior.global_settings as gs

    monkeypatch.setattr(gs, "read_global_settings", lambda *a, **k: SimpleNamespace())
    monkeypatch.setattr(
        gs,
        "get_provider_settings",
        lambda name, settings=None: SimpleNamespace(api_key=api_key),
    )


# ── classification ────────────────────────────────────────────────────────────


def test_a_401_is_recognised_as_a_credential_failure():
    assert _is_authentication_error(ProviderAuthError()) is True


def test_a_credential_rejection_without_a_status_is_recognised():
    assert _is_authentication_error(
        Exception("Authentication Fails, Your api key: none is invalid")
    ) is True


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("Connection error."),
        Exception("Invalid request: maximum context length exceeded"),
        Exception("The `reasoning_content` in the thinking mode must be passed back"),
    ],
)
def test_other_failures_are_not_credential_failures(error):
    assert _is_authentication_error(error) is False


# ── the recovery ──────────────────────────────────────────────────────────────


def test_a_401_is_retried_once_with_the_freshly_resolved_key(
    monkeypatch, no_thinking_plumbing
):
    sentinel = SimpleNamespace(marker="completion")
    agent, fake = build_agent(monkeypatch, "sk-stale", [ProviderAuthError(), sentinel])
    patch_fresh_key(monkeypatch, "sk-fresh")

    result = agent._create_completion({}, [], {})

    assert result is sentinel
    # One client for the stale credential, one rebuilt with the fresh key.
    assert [c["api_key"] for c in fake.clients] == ["sk-stale", "sk-fresh"]
    assert agent.api_key == "sk-fresh"
    assert agent.api_key_source == "provider"


def test_a_401_with_the_same_key_is_raised_and_never_looped(
    monkeypatch, no_thinking_plumbing
):
    agent, fake = build_agent(
        monkeypatch, "sk-stale", [ProviderAuthError(), ProviderAuthError()]
    )
    patch_fresh_key(monkeypatch, "sk-stale")

    with pytest.raises(ProviderAuthError):
        agent._create_completion({}, [], {})

    # No second client: the credential did not change, so there is no retry.
    assert len(fake.clients) == 1
    assert agent.api_key == "sk-stale"


def test_a_non_authentication_error_is_raised_without_a_retry(
    monkeypatch, no_thinking_plumbing
):
    agent, fake = build_agent(monkeypatch, "sk-valid", [RuntimeError("Connection error.")])
    patch_fresh_key(monkeypatch, "sk-fresh")

    with pytest.raises(RuntimeError):
        agent._create_completion({}, [], {})

    assert len(fake.clients) == 1


def test_the_retry_after_a_refresh_succeeds_without_a_second_401(
    monkeypatch, no_thinking_plumbing
):
    sentinel = SimpleNamespace(marker="completion")
    agent, _ = build_agent(monkeypatch, "sk-stale", [ProviderAuthError(), sentinel])
    patch_fresh_key(monkeypatch, "sk-fresh")

    assert agent._create_completion({}, [], {}) is sentinel
    # The recovery is not sticky: the next round uses the refreshed client.
    assert agent.api_key_source == "provider"


# ── the credential source ─────────────────────────────────────────────────────


def test_a_placeholder_user_key_does_not_shadow_the_provider_key(monkeypatch):
    for env_name in ("DEEPSEEK_API_KEY", "CODX_JUNIOR_AI_API_KEY"):
        monkeypatch.delenv(env_name, raising=False)
    fake = FakeOpenAI([])
    monkeypatch.setattr("codx.junior.ai.smol.smol_agent.OpenAI", fake)
    user = SimpleNamespace(username="admin", api_key="none")

    agent = SmolAgent(
        settings=agent_settings("sk-real"), user=user, harness=False
    )

    assert agent.api_key == "sk-real"
    assert agent.api_key_source == "provider"


def test_the_environment_source_is_tracked(monkeypatch):
    monkeypatch.setenv("CODX_JUNIOR_AI_API_KEY", "sk-from-env")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(
        "codx.junior.ai.smol.smol_agent.OpenAI", FakeOpenAI([])
    )

    agent = SmolAgent(settings=agent_settings(""), user=None, harness=False)

    assert agent.api_key == "sk-from-env"
    assert agent.api_key_source == "environment"


def test_the_failure_notice_names_the_credential_source(monkeypatch):
    monkeypatch.setattr("codx.junior.ai.smol.smol_agent.OpenAI", FakeOpenAI([]))
    agent = SmolAgent(
        settings=agent_settings("sk-valid"), user=None, harness=False
    )

    notice = agent._ai_error_notice("type=AuthenticationError")

    assert "AI request failed" in notice
    assert "key from `provider`" in notice
    assert "https://api.deepseek.com/v1" in notice
