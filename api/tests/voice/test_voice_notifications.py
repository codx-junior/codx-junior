"""Tests of the feedback the voice assistant owes the user.

A task created during a call is executed in the background, inside the task
chat. These tests prove the loop:

1. a task created by the assistant is stamped (``Chat.meta_data['voice_notify']``),
2. its finished run queues a notification in the voice project,
3. the next call announces it in the chat and returns the spoken copy,
4. the announcement's ``read_by`` (the user saw the message) closes it, and an
   announcement nobody read is told again.
"""

from types import SimpleNamespace
import uuid

from codx.junior.db import Chat, Message
from codx.junior.voice.model import (
    VoiceSessionCreateRequest,
    VoiceSessionEndRequest,
)
from codx.junior.voice.notifications import (
    VOICE_NOTIFICATION_KEY,
    VOICE_NOTIFY_KEY,
    VoiceNotificationStore,
    acknowledge_message_read,
    notification_text,
    notifications_text,
    notify_task_finished,
    stamp_task_notification,
)
from codx.junior.voice.service import VoiceConversationService


class FakeChatManager:
    """Minimal ChatManager: just enough for the voice service."""

    def __init__(self, chats):
        self.chats = {chat.id: chat for chat in chats}

    def find_by_id(self, chat_id):
        chat = self.chats.get(str(chat_id))
        if chat is None:
            return None
        return chat.model_copy(deep=True)

    def list_chats(self, **kwargs):
        return [chat.model_copy(deep=True) for chat in self.chats.values()]

    def update_chat_metadata(self, chat, metadata):
        stored = self.chats[chat.id]
        for key, value in metadata.items():
            if key != "messages" and hasattr(stored, key):
                setattr(stored, key, value)
        return stored.model_copy(deep=True)

    def add_message(self, chat, message):
        stored = self.chats[chat.id]
        if not message.doc_id:
            message.doc_id = str(uuid.uuid4())
        stored.messages.append(message)
        return stored.model_copy(deep=True)

    def save_chat(self, chat, chat_only=False):
        self.chats[chat.id] = chat
        return chat


class FakeSession:
    def __init__(self, tmp_path, chats, project_id="project-1"):
        self.settings = SimpleNamespace(
            codx_path=str(tmp_path / ".codx"),
            project_id=project_id,
            project_name="Test project",
        )
        self.project_id = project_id
        self.manager = FakeChatManager(chats)
        self.switched_to = []

    def get_chat_manager(self):
        return self.manager

    def switch_project(self, project_id):
        self.switched_to.append(project_id)
        return self


def _settings(tmp_path):
    return SimpleNamespace(
        codx_path=str(tmp_path / ".codx"),
        project_id="project-1",
        project_name="Test project",
    )


def _finished_task(manager, chat_id="task-1", content="Report generated and committed."):
    """Simulate the background run of a stamped task finishing."""
    chat = manager.find_by_id(chat_id)
    chat.status = "done"
    chat.messages.append(Message(role="assistant", content=content, done=True))
    return chat


def test_stamped_task_reports_back_when_it_finishes(tmp_path):
    settings = _settings(tmp_path)
    manager = FakeChatManager(
        [Chat(id="task-1", name="Payments report", status="doing", owner_project_id="project-1")]
    )

    marker = stamp_task_notification(settings, "task-1", chat_manager=manager)

    assert marker is not None
    stored_marker = manager.chats["task-1"].meta_data[VOICE_NOTIFY_KEY]
    assert stored_marker["codx_path"] == settings.codx_path
    assert stored_marker["project_id"] == "project-1"

    notification = notify_task_finished(
        settings, _finished_task(manager), chat_manager=manager
    )

    assert notification is not None
    store = VoiceNotificationStore.for_settings(settings)
    pending = store.pending()
    assert [item.chat_id for item in pending] == ["task-1"]
    assert pending[0].status == "done"
    assert "Report generated" in pending[0].summary
    # The card records that the feedback fired (operator visibility).
    assert (
        manager.chats["task-1"].meta_data[VOICE_NOTIFY_KEY]["notification_id"]
        == notification.notification_id
    )


def test_a_task_nobody_asked_by_voice_is_not_reported(tmp_path):
    settings = _settings(tmp_path)
    manager = FakeChatManager([Chat(id="task-2", name="Manual task", status="done")])

    assert notify_task_finished(settings, manager.find_by_id("task-2")) is None
    assert VoiceNotificationStore.for_settings(settings).pending() == []


def test_the_same_task_is_queued_once_until_delivered(tmp_path):
    settings = _settings(tmp_path)
    manager = FakeChatManager(
        [Chat(id="task-1", name="Payments report", status="doing", owner_project_id="project-1")]
    )
    stamp_task_notification(settings, "task-1", chat_manager=manager)

    notify_task_finished(settings, _finished_task(manager), chat_manager=manager)
    notify_task_finished(
        settings,
        _finished_task(manager, content="Second run finished too."),
        chat_manager=manager,
    )

    pending = VoiceNotificationStore.for_settings(settings).pending()
    assert len(pending) == 1
    assert "Second run finished too." in pending[0].summary


def test_starting_the_call_announces_pending_feedback(tmp_path):
    chats = [Chat(id="chat-1", name="Voice chat", owner_project_id="project-1")]
    session = FakeSession(tmp_path, chats)
    store = VoiceNotificationStore.for_settings(session.settings)
    queued = store.enqueue(
        chat_id="task-1",
        chat_name="Payments report",
        project_id="project-1",
        status="done",
        summary="Report generated and committed.",
    )

    service = VoiceConversationService(session)
    response, voice_session, _created = service.start_session(
        VoiceSessionCreateRequest(chat_id="chat-1", language="en-US", announce=True)
    )

    assert [item["chat_id"] for item in response["notifications"]] == ["task-1"]
    assert "Payments report" in response["notice"]
    message = session.manager.chats["chat-1"].messages[-1]
    assert message.role == "assistant"
    assert message.meta_data[VOICE_NOTIFICATION_KEY]["notification_ids"] == [
        queued.notification_id
    ]
    assert message.read_by == []
    announced = store.pending()[0]
    assert announced.announce_message_id == message.doc_id
    assert announced.announce_chat_id == "chat-1"
    assert announced.attempts == 1


def test_read_by_closes_the_feedback_so_it_is_not_repeated(tmp_path):
    chats = [Chat(id="chat-1", name="Voice chat", owner_project_id="project-1")]
    session = FakeSession(tmp_path, chats)
    store = VoiceNotificationStore.for_settings(session.settings)
    store.enqueue(
        chat_id="task-1",
        chat_name="Payments report",
        project_id="project-1",
        status="done",
        summary="Report generated and committed.",
    )
    service = VoiceConversationService(session)
    _response, voice_session, _ = service.start_session(
        VoiceSessionCreateRequest(chat_id="chat-1", announce=True)
    )

    # The UI marks the announcement as seen: read_by is the proof of delivery.
    session.manager.chats["chat-1"].messages[-1].read_by = ["alice"]
    service.end_session(voice_session.session_id, VoiceSessionEndRequest())

    second, _session, _created = service.start_session(
        VoiceSessionCreateRequest(
            chat_id="chat-1",
            session_id=voice_session.session_id,
            announce=True,
        )
    )

    assert second["notifications"] == []
    assert store.pending() == []
    delivered = store.list_notifications(include_delivered=True)
    assert len(delivered) == 1
    assert delivered[0].read_by == ["alice"]
    assert delivered[0].delivered is True


def test_unread_feedback_is_announced_again(tmp_path):
    chats = [Chat(id="chat-1", name="Voice chat", owner_project_id="project-1")]
    session = FakeSession(tmp_path, chats)
    store = VoiceNotificationStore.for_settings(session.settings)
    store.enqueue(
        chat_id="task-1",
        chat_name="Payments report",
        project_id="project-1",
        status="done",
    )
    service = VoiceConversationService(session)
    _response, voice_session, _ = service.start_session(
        VoiceSessionCreateRequest(chat_id="chat-1", announce=True)
    )
    service.end_session(voice_session.session_id, VoiceSessionEndRequest())

    again, _session, _created = service.start_session(
        VoiceSessionCreateRequest(
            chat_id="chat-1",
            session_id=voice_session.session_id,
            announce=True,
        )
    )

    assert [item["chat_id"] for item in again["notifications"]] == ["task-1"]
    pending = store.pending()
    assert len(pending) == 1
    assert pending[0].attempts == 2
    assert (
        session.manager.chats["chat-1"].messages[-1].meta_data[VOICE_NOTIFICATION_KEY][
            "notification_ids"
        ]
        == [pending[0].notification_id]
    )


def test_reading_the_announcement_closes_the_queue(tmp_path):
    chats = [Chat(id="chat-1", name="Voice chat", owner_project_id="project-1")]
    session = FakeSession(tmp_path, chats)
    store = VoiceNotificationStore.for_settings(session.settings)
    store.enqueue(chat_id="task-1", chat_name="Payments report", status="done")
    service = VoiceConversationService(session)
    _response, voice_session, _ = service.start_session(
        VoiceSessionCreateRequest(chat_id="chat-1", announce=True)
    )
    chat = session.manager.find_by_id("chat-1")
    message = chat.messages[-1]

    delivered = acknowledge_message_read(session.settings, message, ["bob"])

    assert [item.chat_id for item in delivered] == ["task-1"]
    assert store.pending() == []
    assert store.list_notifications(include_delivered=True)[0].read_by == ["bob"]


def test_announcement_copy_is_localized(tmp_path):
    settings = _settings(tmp_path)
    store = VoiceNotificationStore.for_settings(settings)
    store.enqueue(chat_id="task-1", chat_name="Payments report", status="done")
    item = store.pending()[0]

    assert "Did you get it" in notification_text(item, "en-US")
    assert "¿La has recibido" in notification_text(item, "es-ES")
    assert notifications_text([], "en") == ""
    assert "Payments report" in notifications_text([item, item], "en")
