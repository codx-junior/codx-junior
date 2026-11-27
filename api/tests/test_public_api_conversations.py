"""
Tests for conversation recovery on the PAT-authenticated OpenAI-compatible API.

A public conversation IS a persisted chat: ``conversation_id`` continues it and
``GET /api/v1/conversations/{id}`` recovers it. The network/engine boundary is
replaced with fakes; the contract under test is the routing of the id, the
overlap de-duplication of the history and the project isolation.

Run with::

    PYTHONPATH=api python -m pytest api/tests/test_public_api_conversations.py -q
"""

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from codx.junior.security.pat import PATPrincipal, PATRecord

# Import the router module by file: importing ``codx.junior.api`` executes the
# package ``__init__`` (session/engine), which needs the full runtime stack.
_MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "codx"
    / "junior"
    / "api"
    / "chatGPTLikeApi.py"
)
_spec = importlib.util.spec_from_file_location(
    "chatGPTLikeApi_conversations_under_test", _MODULE_PATH
)
public_api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(public_api)


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------
def _project(name="ACME", project_id="project-1"):
    return SimpleNamespace(
        project_id=project_id, project_name=name, codx_path=f"/tmp/{name}"
    )


def _profile(name="support"):
    return SimpleNamespace(
        name=name,
        description=f"{name} profile",
        api_settings=SimpleNamespace(active=True, model_name=f"acme/{name}", description=""),
        guardrails=SimpleNamespace(enabled=True, max_input_chars=0),
    )


def _chat(chat_id="chat-1", history=None, name="api-support-1", profiles=None):
    return SimpleNamespace(
        id=chat_id,
        name=name,
        profiles=list(profiles or ["support"]),
        updated=1_700_000_000,
        messages=[
            SimpleNamespace(role=role, content=content)
            for role, content in (history or [])
        ],
    )


def _principal(project_id="project-1"):
    return PATPrincipal(
        token=PATRecord(
            id="token-id",
            name="Support widget",
            username="alice",
            token_hash="x" * 64,
            prefix="cxj_pat_abcdef",
            scopes=["chat:write"],
            project_id=project_id,
            project_name="ACME",
            profiles=["support"],
        )
    )


def _fake_engine(session_factory):
    """Install a fake ``codx.junior.engine`` module for the duration of a test."""
    module = ModuleType("codx.junior.engine")
    module.CODXJuniorSession = session_factory
    return module


# ---------------------------------------------------------------------------
# Request parsing
# ---------------------------------------------------------------------------
def test_requested_conversation_id_accepts_the_openai_fields():
    assert public_api._requested_conversation_id({"conversation_id": "c-1"}) == "c-1"
    assert public_api._requested_conversation_id({"conversation": " c-2 "}) == "c-2"
    assert (
        public_api._requested_conversation_id({"metadata": {"conversation_id": "c-3"}})
        == "c-3"
    )
    assert public_api._requested_conversation_id({}) == ""
    assert public_api._requested_conversation_id({"conversation_id": "   "}) == ""


# ---------------------------------------------------------------------------
# History de-duplication
# ---------------------------------------------------------------------------
def test_pending_messages_drops_the_history_the_chat_already_has():
    chat = _chat(history=[("user", "hi"), ("assistant", "hello")])
    messages = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "user", "content": "and now?"},
    ]
    assert public_api._pending_messages(chat, messages) == [
        {"role": "user", "content": "and now?"}
    ]


def test_pending_messages_appends_a_single_new_message():
    chat = _chat(history=[("user", "hi"), ("assistant", "hello")])
    messages = [{"role": "user", "content": "something else"}]
    assert public_api._pending_messages(chat, messages) == messages


def test_pending_messages_of_a_new_conversation_is_the_whole_request():
    messages = [{"role": "user", "content": "hi"}]
    assert public_api._pending_messages(_chat(history=[]), messages) == messages


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------
def test_resume_without_an_id_is_a_new_conversation():
    chat, messages = public_api._resume_target(
        _principal(), {}, _project(), [{"role": "user", "content": "hi"}]
    )
    assert chat is None
    assert messages == [{"role": "user", "content": "hi"}]


def test_resume_continues_the_conversation(monkeypatch):
    stored = _chat(history=[("user", "hi"), ("assistant", "hello")])
    monkeypatch.setattr(
        public_api, "_load_conversation", lambda *a, **k: (stored, _project())
    )
    chat, pending = public_api._resume_target(
        _principal(),
        {"conversation_id": "chat-1"},
        _project(),
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
            {"role": "user", "content": "again"},
        ],
    )
    assert chat is stored
    assert pending == [{"role": "user", "content": "again"}]


def test_resume_of_a_fully_stored_history_answers_the_last_turn(monkeypatch):
    stored = _chat(history=[("user", "hi"), ("assistant", "hello")])
    monkeypatch.setattr(
        public_api, "_load_conversation", lambda *a, **k: (stored, _project())
    )
    _, pending = public_api._resume_target(
        _principal(),
        {"conversation_id": "chat-1"},
        _project(),
        [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}],
    )
    assert pending == [{"role": "assistant", "content": "hello"}]


def test_resume_rejects_an_unknown_conversation(monkeypatch):
    monkeypatch.setattr(public_api, "_load_conversation", lambda *a, **k: (None, None))
    with pytest.raises(public_api._ChatRequestError) as error:
        public_api._resume_target(
            _principal(), {"conversation_id": "nope"}, _project(), []
        )
    assert error.value.status_code == 404
    assert error.value.code == "conversation_not_found"


def test_resume_rejects_a_conversation_of_another_project(monkeypatch):
    stored = _chat()
    monkeypatch.setattr(
        public_api,
        "_load_conversation",
        lambda *a, **k: (stored, _project(name="OTHER", project_id="project-2")),
    )
    with pytest.raises(public_api._ChatRequestError) as error:
        public_api._resume_target(
            _principal(), {"conversation_id": "chat-1"}, _project(), []
        )
    assert error.value.status_code == 409
    assert error.value.code == "conversation_project_mismatch"


# ---------------------------------------------------------------------------
# Loading among the token projects
# ---------------------------------------------------------------------------
def test_load_conversation_searches_the_projects_of_the_token(monkeypatch):
    stored = _chat()
    seen = []

    class _Manager:
        def __init__(self, project):
            self.project = project

        def find_by_id(self, chat_id):
            seen.append(self.project.project_id)
            if self.project.project_id == "broken":
                raise RuntimeError("damaged store")
            return stored if self.project.project_id == "project-2" else None

    class _Session:
        def __init__(self, settings=None, user=None):
            self._manager = _Manager(settings)

        def get_chat_manager(self):
            return self._manager

    monkeypatch.setitem(sys.modules, "codx.junior.engine", _fake_engine(_Session))
    monkeypatch.setattr(
        public_api,
        "_candidate_projects",
        lambda principal: [
            _project(name="BROKEN", project_id="broken"),
            _project(name="OTHER", project_id="project-2"),
        ],
    )
    # The preferred project is searched first and stops the walk.
    chat, project = public_api._load_conversation(
        _principal(), "chat-1", prefer=_project(name="OTHER", project_id="project-2")
    )
    assert chat is stored
    assert project.project_id == "project-2"
    assert seen == ["project-2"]

    # Without a preference a broken project is skipped, not fatal.
    seen.clear()
    chat, project = public_api._load_conversation(_principal(), "chat-1")
    assert chat is stored
    assert seen == ["broken", "project-2"]


def test_load_conversation_hides_conversations_outside_the_token(monkeypatch):
    class _Session:
        def __init__(self, settings=None, user=None):
            pass

        def get_chat_manager(self):
            return SimpleNamespace(find_by_id=lambda chat_id: None)

    monkeypatch.setitem(sys.modules, "codx.junior.engine", _fake_engine(_Session))
    monkeypatch.setattr(public_api, "_candidate_projects", lambda principal: [_project()])
    assert public_api._load_conversation(_principal(), "unknown") == (None, None)


# ---------------------------------------------------------------------------
# Payload and routes
# ---------------------------------------------------------------------------
def test_conversation_payload_recovers_the_history():
    chat = _chat(history=[("user", "hi"), ("assistant", "hello")], name="api-support-1")
    payload = public_api._conversation_payload(chat, _project(), "acme/support")
    assert payload["id"] == "chat-1"
    assert payload["object"] == "conversation"
    assert payload["model"] == "acme/support"
    assert payload["metadata"]["profile"] == "support"
    assert payload["metadata"]["project"] == "ACME"
    assert payload["messages"] == [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]
    assert [item["role"] for item in payload["data"]] == ["user", "assistant"]
    assert payload["data"][1]["content"][0]["type"] == "output_text"


def test_conversation_route_is_exposed():
    paths = [getattr(route, "path", "") for route in public_api.router.routes]
    assert "/v1/conversations/{conversation_id}" in paths
    assert "/v1/chat/completions" in paths


def test_get_conversation_returns_the_stored_history(monkeypatch):
    stored = _chat(history=[("user", "hi"), ("assistant", "hello")])
    monkeypatch.setattr(
        public_api, "_load_conversation", lambda *a, **k: (stored, _project())
    )
    response = asyncio.run(public_api.get_conversation("chat-1", _principal()))
    assert response.status_code == 200
    import json

    body = json.loads(response.body)
    assert [message["role"] for message in body["messages"]] == ["user", "assistant"]


def test_get_conversation_of_an_unknown_id_is_404(monkeypatch):
    monkeypatch.setattr(public_api, "_load_conversation", lambda *a, **k: (None, None))
    response = asyncio.run(public_api.get_conversation("nope", _principal()))
    assert response.status_code == 404
    import json

    assert json.loads(response.body)["error"]["code"] == "conversation_not_found"


# ---------------------------------------------------------------------------
# Engine hand-off
# ---------------------------------------------------------------------------
def test_run_chat_continues_the_given_chat(monkeypatch):
    """The id the client sent is handed to the engine, not a new chat."""
    captured = {}
    stored = _chat(chat_id="chat-7", history=[("user", "hi")])

    class _Session:
        def __init__(self, settings=None, user=None):
            pass

        async def api_chat_with_project(
            self, profile_name, messages, chat_name="api-chat", chat=None
        ):
            captured["chat"] = chat
            captured["messages"] = messages
            assert isinstance(chat_name, str) and chat_name
            chat.messages.append(SimpleNamespace(role="assistant", content="hello"))
            return chat

    monkeypatch.setitem(sys.modules, "codx.junior.engine", _fake_engine(_Session))
    response = asyncio.run(
        public_api._run_chat(
            _principal(),
            [{"role": "user", "content": "hi"}],
            _project(),
            _profile(),
            "acme/support",
            chat=stored,
        )
    )
    assert captured["chat"] is stored
    assert captured["messages"] == [{"role": "user", "content": "hi"}]
    assert response["conversation_id"] == "chat-7"
    assert response["choices"][0]["message"]["content"] == "hello"
