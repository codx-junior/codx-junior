"""
Offline tests of the harness session change events.

The session list of every open client is fed by ONE Socket.IO event
(``codx-junior-harness-sessions``) instead of the 4s ``GET /harness/sessions``
poll the harness view used to run. These tests cover the payload, the broadcast
(best effort, never raising) and the write paths that must announce their
change: both edges of ``run_turn`` and ``archive``.

Run with::

    cd api && pytest tests/test_harness_session_events.py -q
"""

from __future__ import annotations

import asyncio
import inspect
import sys
import types
from types import SimpleNamespace

from codx.junior.db import Chat
from codx.junior.harness import prompts
from codx.junior.harness import session_events
from codx.junior.harness import sessions as sessions_module
from codx.junior.harness.session_events import (
    SESSION_ACTION_CREATED,
    SESSION_ACTION_REMOVED,
    SESSION_ACTION_UPDATED,
    SESSION_EVENT,
    emit_session_event,
    session_event_payload,
)
from codx.junior.harness.sessions import HarnessSessionService


SETTINGS = SimpleNamespace(
    codx_path="/projects/acme/.codx",
    project_id="project-1",
    project_name="acme",
    abs_project_path="/projects/acme",
)


class FakeManager:
    """The subset of ``ChatManager`` the emitting paths touch."""

    def __init__(self, chats=None):
        self.chats = {chat.id: chat for chat in (chats or [])}
        self.archived = []

    def find_by_id(self, chat_id):
        return self.chats.get(chat_id)

    def archive_chat(self, chat_id=None, user=""):
        self.archived.append(chat_id)
        self.chats.pop(chat_id, None)
        return True


def harness_chat(chat_id="s1"):
    """A chat the service accepts as a harness session."""
    return Chat(
        id=chat_id,
        name="Ticket",
        meta_data={prompts.HARNESS_META_KEY: {"enabled": True}},
    )


def service_with(*chats):
    manager = FakeManager(chats)
    return (
        HarnessSessionService(settings=SETTINGS, chat_manager=manager, user="tester"),
        manager,
    )


def capture(monkeypatch):
    """Record the events the service asks to emit."""
    calls = []
    # The service imported the function by value: patch ITS reference.
    monkeypatch.setattr(
        sessions_module,
        "emit_session_event",
        lambda **kwargs: calls.append(kwargs) or True,
    )
    return calls


# ── payload ────────────────────────────────────────────────────────────────


def test_payload_carries_the_summary_and_the_project():
    payload = session_event_payload(
        SESSION_ACTION_CREATED,
        {"session_id": "s1", "phase": "idle"},
        settings=SETTINGS,
    )

    assert payload["action"] == "created"
    assert payload["session"]["session_id"] == "s1"
    assert payload["session_id"] == "s1"
    assert payload["codx_path"] == "/projects/acme/.codx"
    assert payload["project_id"] == "project-1"
    assert payload["source"] == "harness_sessions"
    assert isinstance(payload["ts"], int)


def test_payload_lists_the_removed_ids_only():
    payload = session_event_payload(
        SESSION_ACTION_REMOVED, session_ids=["a", "", None, "b"]
    )

    assert payload["action"] == "removed"
    assert payload["session_ids"] == ["a", "b"]
    assert "session" not in payload


def test_the_event_name_is_the_one_the_client_subscribes_to():
    # Keep in sync with client/src/store/harness.js (HARNESS_SESSIONS_EVENT).
    assert SESSION_EVENT == "codx-junior-harness-sessions"


# ── broadcast ──────────────────────────────────────────────────────────────


def test_emit_broadcasts_the_payload(monkeypatch):
    sent = []

    class FakeChannel:
        def __init__(self, sio=None):
            self.sio = sio

        def send_event(self, event, data):
            sent.append((event, data))

    channel_module = types.ModuleType("codx.junior.sio.session_channel")
    channel_module.SessionChannel = FakeChannel
    sio_module = types.ModuleType("codx.junior.sio.sio")
    sio_module.sio = object()
    monkeypatch.setitem(sys.modules, "codx.junior.sio.session_channel", channel_module)
    monkeypatch.setitem(sys.modules, "codx.junior.sio.sio", sio_module)

    assert emit_session_event(SESSION_ACTION_UPDATED, session={"session_id": "s1"})

    assert len(sent) == 1
    event, data = sent[0]
    assert event == SESSION_EVENT
    assert data["action"] == "updated"
    assert data["session"]["session_id"] == "s1"


def test_emit_never_raises_when_the_socket_is_unavailable(monkeypatch):
    class Boom:
        def __init__(self, sio=None):
            raise RuntimeError("socket layer unavailable")

    channel_module = types.ModuleType("codx.junior.sio.session_channel")
    channel_module.SessionChannel = Boom
    monkeypatch.setitem(sys.modules, "codx.junior.sio.session_channel", channel_module)
    monkeypatch.setitem(sys.modules, "codx.junior.sio.sio", types.ModuleType("codx.junior.sio.sio"))

    # A lost notification degrades to a stale row, it never fails the write.
    assert emit_session_event(SESSION_ACTION_UPDATED, session={"session_id": "s1"}) is False


# ── the service announces its writes ───────────────────────────────────────


def test_emit_session_ships_the_loaded_summary(monkeypatch):
    calls = capture(monkeypatch)
    service, _manager = service_with(harness_chat())

    assert service._emit_session(SESSION_ACTION_UPDATED, session_id="s1")

    assert calls[0]["action"] == SESSION_ACTION_UPDATED
    assert calls[0]["session"]["session_id"] == "s1"
    assert calls[0]["settings"] is SETTINGS


def test_emit_session_falls_back_to_a_coarse_change(monkeypatch):
    calls = capture(monkeypatch)
    service, _manager = service_with()

    service._emit_session(SESSION_ACTION_UPDATED, session_id="gone")

    # No summary to ship: the client answers with ONE debounced reload.
    assert calls[0]["action"] == "changed"
    assert calls[0]["session"] is None


def test_run_turn_announces_both_edges(monkeypatch):
    calls = capture(monkeypatch)
    service, _manager = service_with(harness_chat())

    async def fake_execute(session_id, engine_session):
        calls.append({"action": "executing", "session_id": session_id})

    monkeypatch.setattr(service, "_execute_turn", fake_execute)

    asyncio.run(service.run_turn("s1", SimpleNamespace()))

    assert [call["action"] for call in calls] == ["updated", "executing", "updated"]
    # The starting edge already carries the summary (phase "running").
    assert calls[0]["session"]["session_id"] == "s1"
    assert calls[-1]["session"]["session_id"] == "s1"


def test_archive_announces_the_removed_sessions(monkeypatch):
    calls = capture(monkeypatch)
    service, manager = service_with(harness_chat("s1"), harness_chat("s2"))

    result = service.archive(session_ids=["s1", "s2"])

    assert result["count"] == 2
    assert manager.archived == ["s1", "s2"]
    assert calls[-1]["action"] == SESSION_ACTION_REMOVED
    assert calls[-1]["session_ids"] == ["s1", "s2"]


def test_create_and_prompt_announce_their_write():
    source = inspect.getsource(sessions_module)

    assert "self._emit_session(SESSION_ACTION_CREATED, session=summary)" in source
    assert (
        'self._emit_session(SESSION_ACTION_UPDATED, session=detail.get("session"))'
        in source
    )


def test_merge_announces_the_worktree_change():
    # A merge drops the task worktree, so the row of every open tab changes.
    merge_source = inspect.getsource(HarnessSessionService.merge)

    assert (
        merge_source.count(
            "self._emit_session(SESSION_ACTION_UPDATED, session_id=session_id)"
        )
        == 2
    )
