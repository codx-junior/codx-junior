"""
Tests for the settings assistant tools: read + propose, never write.

The tools are the only way the model reaches the settings, so these tests pin
the contract the UI relies on: ``settings_propose`` leaves a *pending* change
and never persists anything itself.
"""

import json
from types import SimpleNamespace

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
