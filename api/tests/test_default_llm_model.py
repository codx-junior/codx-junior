"""
The AI turn must not die when no model slot is configured.

A fresh installation (or a settings file written without the model slots) leaves
``llm_model`` empty. Chat used to resolve it to ``""`` and fail with
``LLM model not found:`` before the provider was even called. When the
installation has a chat model, that model is the only sensible default.

Run with::

    cd api && pytest tests/test_default_llm_model.py -q
"""

from __future__ import annotations

import pytest


def _gs():
    """Import the module lazily (``chat_engine`` has a known cyclic import)."""
    from codx.junior import global_settings

    return global_settings


def _global_settings(llm_model: str = ""):
    """Settings with one chat model and one embeddings model."""
    from codx.junior.model.ai_model import (
        AIEmbeddingModelSettings,
        AILLMModelSettings,
    )
    from codx.junior.model.model import (
        AIModel,
        AIModelType,
        AIProvider,
        GlobalSettings,
    )

    return GlobalSettings(
        llm_model=llm_model,
        ai_providers=[
            AIProvider(
                name="Deepseek",
                provider="openai",
                api_url="https://api.deepseek.com/v1",
                api_key="sk-test",
            )
        ],
        ai_models=[
            AIModel(
                name="embed",
                model_type=AIModelType.embeddings,
                ai_provider="Deepseek",
                ai_model="embed",
                settings=AIEmbeddingModelSettings(),
            ),
            AIModel(
                name="deepseek-flash",
                model_type=AIModelType.llm,
                ai_provider="Deepseek",
                ai_model="deepseek-flash",
                settings=AILLMModelSettings(),
            ),
        ],
    )


@pytest.fixture
def empty_model(monkeypatch):
    """Make the live global settings report no configured model slot."""
    gs = _gs()
    settings = _global_settings()
    monkeypatch.setattr(gs, "GLOBAL_SETTINGS", settings)
    monkeypatch.setattr(gs, "read_global_settings", lambda *a, **k: settings)
    monkeypatch.setattr(
        "codx.junior.settings.get_global_settings", lambda: settings
    )
    return settings


def test_configured_model_wins(empty_model):
    empty_model.llm_model = "deepseek-flash"
    assert _gs().default_llm_model() == "deepseek-flash"


def test_empty_slot_falls_back_to_the_first_chat_model(empty_model):
    assert _gs().default_llm_model() == "deepseek-flash"


def test_embeddings_models_are_never_a_chat_default(empty_model):
    """An embedding model is not a valid chat target (different AISettings)."""
    from codx.junior.model.model import AIModelType

    empty_model.ai_models = [
        model
        for model in empty_model.ai_models
        if model.model_type == AIModelType.embeddings
    ]
    assert _gs().default_llm_model() == ""


def test_explicit_request_is_not_replaced(empty_model):
    """An explicit (even unknown) model still reaches the actionable error."""
    assert _gs().resolve_llm_model("not-a-model") == "not-a-model"


def test_project_settings_resolve_the_default_model(empty_model):
    from codx.junior.settings import CODXJuniorSettings

    project = CODXJuniorSettings(
        project_name="demo",
        abs_project_path="/tmp/demo",
        codx_path="/tmp/demo/.codx",
    )

    llm = project.get_llm_settings()

    assert llm.model == "deepseek-flash"
    assert llm.provider == "Deepseek"
    assert llm.api_key == "sk-test"


def test_project_model_still_wins_over_the_fallback(empty_model):
    from codx.junior.settings import CODXJuniorSettings

    empty_model.llm_model = "deepseek-flash"
    project = CODXJuniorSettings(
        project_name="demo",
        llm_model="deepseek-flash",
        abs_project_path="/tmp/demo",
        codx_path="/tmp/demo/.codx",
    )

    assert project.get_llm_settings().model == "deepseek-flash"


def test_unknown_explicit_project_model_still_raises(empty_model):
    from codx.junior.settings import CODXJuniorSettings

    project = CODXJuniorSettings(
        project_name="demo",
        llm_model="does-not-exist",
        abs_project_path="/tmp/demo",
        codx_path="/tmp/demo/.codx",
    )

    with pytest.raises(ValueError, match="LLM model not found"):
        project.get_llm_settings()


def test_a_full_write_persists_the_default_instead_of_an_empty_model(empty_model, monkeypatch):
    """The section file self-heals: the UI never shows an unusable empty slot."""
    gs = _gs()
    written = {}

    class FakeManager:
        settings_dir = "/tmp/settings"

        def write_section(self, section, value):
            written[section] = value

    monkeypatch.setattr(gs, "get_manager", lambda: FakeManager())
    monkeypatch.setattr(gs, "ensure_signing_secret", lambda **kwargs: "x" * 64)
    monkeypatch.setattr(gs, "_apply_git_config", lambda settings: None)
    monkeypatch.setattr(gs, "_hide_provider_api_keys", lambda providers: providers)

    _gs().write_global_settings(empty_model)

    assert written["llm_model"] == "deepseek-flash"
    assert empty_model.llm_model == "deepseek-flash"
