"""
Stop / reset of a harness session.

A harness session reads its phase from the chat, so a turn that ends WITHOUT
writing its final state leaves the row saying "Working" while nothing executes,
and cancelling it did nothing (there is no turn to cancel) — the stop button
looked dead. ``HarnessSessionService.stop`` must close that state so the task can
be restarted with a new message.

Run with::

    cd api && pytest tests/test_harness_session_stop.py -q
"""

from __future__ import annotations

import copy

import pytest

from codx.junior.db import Chat, Message
from codx.junior.harness.sessions import (
    SESSION_RUNNING,
    HarnessSessionService,
)


class FakeSettings:
    """The subset of ``CODXJuniorSettings`` the service reads."""

    def __init__(self, tmp_path):
        self.codx_path = str(tmp_path / ".codx")
        self.project_id = "project-1"
        self.project_name = "Project One"
        self.abs_project_path = str(tmp_path)


class FakeChatManager:
    """In-memory ChatManager with the methods the service uses."""

    def __init__(self):
        self.chats = {}
        self.kanban = {"version": 2, "boards": {}, "tags": {}}
        self.saved = []

    def save_chat(self, chat, chat_only=False):
        self.chats[chat.id] = chat
        self.saved.append(chat.id)
        return chat

    def find_by_id(self, chat_id):
        return self.chats.get(str(chat_id))

    def list_chats(self):
        return sorted(
            self.chats.values(),
            key=lambda chat: str(chat.updated_at or ""),
            reverse=True,
        )

    def add_message(self, chat, message):
        chat.messages.append(message)
        self.chats[chat.id] = chat
        return chat

    def load_kanban(self):
        return copy.deepcopy(self.kanban)

    def save_kanban(self, kanban):
        self.kanban = copy.deepcopy(kanban)


@pytest.fixture()
def service(tmp_path):
    """A service bound to a fake project and an in-memory chat manager."""
    return HarnessSessionService(
        settings=FakeSettings(tmp_path),
        chat_manager=FakeChatManager(),
        user="tester",
    )


def _stuck_session(service):
    """
    Create a session that looks busy but runs nothing.

    The response of its turn stayed open (``done=False``): that is the shape a
    crashed/interrupted/never-started turn leaves behind, and it is what makes
    the session report ``running`` forever.
    """
    created = service.create("Fix the failing test", name="Stuck task")
    session_id = created["session_id"]
    chat = service.chat_manager.find_by_id(session_id)
    open_response = Message(role="assistant", content="", done=False, hide=False)
    chat.messages.append(open_response)
    chat.pending_count = 1
    chat.task_process_state = SESSION_RUNNING
    service.chat_manager.save_chat(chat)
    return session_id, chat


def test_stuck_session_reports_running(service):
    """Precondition of the bug: an open response keeps the row on 'Working'."""
    session_id, chat = _stuck_session(service)

    assert service.summary(chat)["phase"] == SESSION_RUNNING
    assert service.get(session_id)["session"]["phase"] == SESSION_RUNNING


def test_stop_closes_the_open_turn_and_resets_the_phase(service):
    """The stop closes the stuck turn, so the session leaves 'Working'."""
    session_id, chat = _stuck_session(service)

    result = service.stop(session_id)

    assert result["stopped"] is True
    assert result["closed_messages"] >= 1
    # The open response is closed: nobody else would ever write its final state.
    assert all(getattr(message, "done", True) for message in chat.messages)
    # And the session can be restarted: it is no longer reported as running.
    assert service.get(session_id)["session"]["phase"] != SESSION_RUNNING
    assert chat.pending_count == 0


def test_stop_keeps_the_conversation(service):
    """A stop is a reset, not a delete: the ticket stays in the chat."""
    session_id, chat = _stuck_session(service)

    service.stop(session_id)

    user_messages = [m for m in chat.messages if m.role == "user"]
    assert user_messages, "the ticket must survive the stop"
    assert service.get(session_id)["session"]["session_id"] == session_id


def test_stop_of_an_unknown_session_is_rejected(service):
    """A stop of a foreign/unknown session is a 404, not a silent no-op."""
    from codx.junior.harness.sessions import HarnessSessionError

    with pytest.raises(HarnessSessionError):
        service.stop("does-not-exist")


def test_session_restarts_with_a_new_message_after_a_stop(service):
    """After the reset a new message is accepted and queued as a fresh turn."""
    session_id, chat = _stuck_session(service)

    service.stop(session_id)
    detail = service.prompt(session_id, "Try again with the other approach")

    assert detail["session"]["session_id"] == session_id
    last = chat.messages[-1]
    assert last.role == "user"
    assert "other approach" in (last.content or "")
