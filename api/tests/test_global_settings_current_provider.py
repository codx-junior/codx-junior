"""Provider resolution must always use the CURRENT settings section files.

Regression for the 401 ``Authentication Fails, Your api key: ****xxxx is
invalid`` outage: the single valid key lives in the global ``ai_providers``
section, but ``get_provider_settings``/``get_model`` read the module level
``GLOBAL_SETTINGS`` snapshot directly. A long running process (background /
agents worker, task workspace) that loaded its snapshot before the operator
replaced the key kept sending the old one until it was restarted.

Made with ❤️ by codx-junior
"""

import pytest

from codx.junior import global_settings as gs
from codx.junior.model.model import AIProvider, AIModel, GlobalSettings

try:  # the settings model lives with the AI model definitions
    from codx.junior.model.ai_model import AILLMModelSettings
except ImportError:  # pragma: no cover - alternative import path
    from codx.junior.model.model import AILLMModelSettings


def _settings(api_key: str) -> GlobalSettings:
    """Build settings holding one provider + one model, as the UI writes them."""
    return GlobalSettings(
        ai_providers=[
            AIProvider(
                name="Deepseek",
                provider="openai",
                api_url="https://api.deepseek.com/v1",
                api_key=api_key,
            )
        ],
        ai_models=[
            AIModel(
                name="deepseek-flash",
                model_type="llm",
                ai_provider="Deepseek",
                settings=AILLMModelSettings(),
            )
        ],
    )


def test_provider_key_comes_from_current_settings_not_process_snapshot(monkeypatch):
    """A replaced key is picked up without restarting the process."""
    stale = _settings("sk-stale-wfwe")
    fresh = _settings("sk-valid-a561")
    monkeypatch.setattr(gs, "GLOBAL_SETTINGS", stale)
    monkeypatch.setattr(gs, "read_global_settings", lambda *a, **k: fresh)

    assert gs.get_provider_settings("Deepseek").api_key == "sk-valid-a561"


def test_resolution_never_writes_the_key_back_into_cached_settings(monkeypatch):
    """The cached settings object is left untouched by a resolution."""
    stale = _settings("sk-stale-wfwe")
    fresh = _settings("sk-valid-a561")
    monkeypatch.setattr(gs, "GLOBAL_SETTINGS", stale)
    monkeypatch.setattr(gs, "read_global_settings", lambda *a, **k: fresh)

    provider = gs.get_provider_settings("Deepseek")
    provider.api_key = "mutated-by-caller"

    assert stale.ai_providers[0].api_key == "sk-stale-wfwe"
    assert fresh.ai_providers[0].api_key == "sk-valid-a561"


def test_model_lookup_uses_current_settings(monkeypatch):
    """``get_model`` also resolves against the current section files."""
    monkeypatch.setattr(gs, "GLOBAL_SETTINGS", _settings("sk-stale-wfwe"))
    monkeypatch.setattr(gs, "read_global_settings", lambda *a, **k: _settings("sk-valid-a561"))

    model = gs.get_model("deepseek-flash")
    assert model is not None
    assert model.ai_provider == "Deepseek"


def test_explicit_settings_override_still_wins(monkeypatch):
    """Callers that pass settings keep full control (no disk read)."""
    explicit = _settings("sk-explicit-0000")
    monkeypatch.setattr(
        gs,
        "read_global_settings",
        lambda *a, **k: pytest.fail("explicit settings must not read from disk"),
    )

    assert gs.get_provider_settings("Deepseek", explicit).api_key == "sk-explicit-0000"
