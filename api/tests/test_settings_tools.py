"""
Tests for the settings assistant tools: read + propose, never write.

The tools are the only way the model reaches the settings, so these tests pin
the contract the UI relies on: ``settings_propose`` leaves a *pending* change
and never persists anything itself.
"""

import copy
import json
from types import SimpleNamespace

import pytest

from codx.junior import settings_assistant
from codx.junior.tools import settings_tools
from codx.junior.tools.model import ToolResponse


class FakeSettings:
    """Minimal stand-in for CODXJuniorSettings (root path + identity)."""

    project_id = "project-1"

    def __init__(self, root):
        self.abs_project_path = str(root)

    def dict(self):
        return {"project_id": "project-1", "features": {"voice": False}}


def test_settings_read_returns_the_snapshot(monkeypatch):
    monkeypatch.setattr(
        settings_assistant,
        "settings_snapshot",
        lambda *args, **kwargs: '{"llm_model": "model-a"}',
    )

    result = settings_tools.settings_read(scope="global", section="ai_models")

    assert isinstance(result, ToolResponse)
    assert "model-a" in result.llm_response
    assert "global settings" in result.user_response


def test_settings_read_refuses_project_scope_without_a_project():
    result = settings_tools.settings_read(scope="project", settings=None)

    assert "no project" in result.llm_response.lower()


def test_settings_propose_only_creates_a_pending_change(monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(
        settings_assistant, "_global_document", lambda: {"features": {"voice": False}}
    )
    monkeypatch.setattr(
        settings_assistant, "_apply_global", lambda document: written.append(document)
    )
    settings = FakeSettings(tmp_path)

    result = settings_tools.settings_propose(
        changes=[{"path": "features.voice", "value": True}],
        reason="Enable the voice feature",
        settings=settings,
    )

    assert "set-" in result.llm_response
    assert "must click Apply" in result.llm_response
    # Nothing was persisted by the tool.
    assert written == []
    pending = settings_assistant.list_changes(settings)
    assert len(pending) == 1
    assert pending[0]["status"] == "pending"
    assert pending[0]["entries"][0]["path"] == "features.voice"


def test_settings_propose_reports_an_invalid_change(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_assistant, "_global_document", lambda: {})
    settings = FakeSettings(tmp_path)

    result = settings_tools.settings_propose(changes=[], settings=settings)

    assert result.llm_response.startswith("Error:")


def test_settings_apply_requires_explicit_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_assistant, "_global_document", lambda: {"features": {"voice": False}})
    settings = FakeSettings(tmp_path)

    result = settings_tools.settings_apply(
        confirm=False, settings=settings, session=SimpleSession("chat-1")
    )

    assert result.llm_response.startswith("Error:")
    assert "confirm" in result.llm_response.lower()


def test_settings_apply_applies_the_conversation_proposal(monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(settings_assistant, "_global_document", lambda: {"features": {"voice": False}})
    monkeypatch.setattr(settings_assistant, "_apply_global", lambda document: written.append(document))
    settings = FakeSettings(tmp_path)
    session = SimpleSession("chat-1")

    proposed = settings_tools.settings_propose(
        changes=[{"path": "features.voice", "value": True}],
        reason="Enable voice",
        settings=settings,
        session=session,
    )
    change_id = proposed.llm_response.split("Change id: ")[1].split(".")[0]

    result = settings_tools.settings_apply(
        confirm=True, settings=settings, session=session
    )

    assert "applied" in result.user_response.lower()
    assert written and written[0]["features"]["voice"] is True
    applied = settings_assistant.get_change(settings, change_id)
    assert applied["status"] == "applied"


def test_settings_apply_refuses_a_global_change_for_a_non_admin(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_assistant, "_global_document", lambda: {"features": {"voice": False}})
    settings = FakeSettings(tmp_path)
    session = SimpleSession("chat-1", role="member")

    settings_tools.settings_propose(
        changes=[{"path": "features.voice", "value": True}],
        reason="Enable voice",
        settings=settings,
        session=session,
    )
    result = settings_tools.settings_apply(
        confirm=True, settings=settings, session=session
    )

    assert "administrator" in result.user_response.lower()


class SimpleUser:
    def __init__(self, role="admin"):
        self.username = "alice"
        self.role = role


class SimpleSession:
    def __init__(self, chat_id, role="admin"):
        self.user = SimpleUser(role)
        self._current_chat = SimpleNamespace(id=chat_id)
        self.settings = None


def test_the_propose_tool_json_states_the_approval_gate():
    tool_json = settings_tools.SETTINGS_PROPOSE_TOOL_JSON

    assert tool_json["function"]["name"] == "settings_propose"
    text = json.dumps(tool_json).lower()
    assert "approve" in text
    assert "nothing is written" in text


# ---------------------------------------------------------------------------
# List entries: the path syntax the model actually writes
# ---------------------------------------------------------------------------

def _providers_document():
    return {
        "ai_providers": [
            {"name": "Deepseek", "price_list": []},
            {"name": "OpenAI", "price_list": []},
        ],
        "ai_models": [{"name": "deepseek-flash", "ai_model": ""}],
    }


PRICES = [
    {
        "model_name": "deepseek-flash",
        "input_price_per_1k_tokens": 0.0003,
        "output_price_per_1k_tokens": 0.0012,
    }
]


def test_write_path_supports_bracket_and_selector_list_paths():
    """A list entry is addressable as `.0`, `[0]` and `[field=value]`."""
    for path in (
        "ai_providers[0].price_list",
        "ai_providers.0.price_list",
        "ai_providers[name=Deepseek].price_list",
    ):
        document = _providers_document()

        settings_assistant.write_path(document, path, copy.deepcopy(PRICES))

        # The value lands INSIDE the list entry, never in a phantom top key.
        assert settings_assistant.read_path(document, path) == (True, PRICES)
        assert document["ai_providers"][0]["price_list"] == PRICES
        assert [key for key in document if "[" in key] == []


def test_write_path_rejects_a_list_path_that_addresses_nothing():
    with pytest.raises(IndexError):
        settings_assistant.write_path(
            _providers_document(), "ai_providers[7].price_list", PRICES
        )
    with pytest.raises(ValueError):
        settings_assistant.write_path(
            _providers_document(), "ai_providers[name=Nope].price_list", PRICES
        )


def test_apply_lands_the_deepseek_price_list_inside_the_provider(monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(
        settings_assistant, "_global_document", lambda: _providers_document()
    )
    monkeypatch.setattr(
        settings_assistant,
        "_apply_global",
        lambda document: written.append(document) or document,
    )
    settings = FakeSettings(tmp_path)
    session = SimpleSession("chat-1")

    proposed = settings_tools.settings_propose(
        changes=[
            {"path": "ai_providers[0].price_list", "value": PRICES},
            {"path": "ai_models[0].ai_model", "value": "deepseek-flash"},
        ],
        reason="Deepseek prices",
        settings=settings,
        session=session,
    )
    assert "could not be proposed" not in proposed.user_response

    result = settings_tools.settings_apply(
        confirm=True, settings=settings, session=session
    )

    assert "applied" in result.user_response.lower()
    assert written[0]["ai_providers"][0]["price_list"] == PRICES
    assert written[0]["ai_models"][0]["ai_model"] == "deepseek-flash"
    assert [key for key in written[0] if "[" in key] == []


def test_apply_reports_a_path_the_settings_model_dropped(monkeypatch, tmp_path):
    """A typo path is not silently swallowed: the panel gets a real error."""
    live = _providers_document()
    monkeypatch.setattr(
        settings_assistant, "_global_document", lambda: copy.deepcopy(live)
    )
    # Emulate pydantic: an unknown top level key never reaches the settings.
    monkeypatch.setattr(
        settings_assistant,
        "_apply_global",
        lambda document: {k: v for k, v in document.items() if k in live},
    )
    settings = FakeSettings(tmp_path)
    session = SimpleSession("chat-1")

    settings_tools.settings_propose(
        changes=[{"path": "ai_providerz.price_list", "value": PRICES}],
        reason="typo path",
        settings=settings,
        session=session,
    )
    result = settings_tools.settings_apply(
        confirm=True, settings=settings, session=session
    )

    assert "could not apply" in result.user_response.lower()
    assert "did not land" in result.llm_response
    assert [item["status"] for item in settings_assistant.list_changes(settings)] == [
        "pending"
    ]
