"""
An edited picture of an ALREADY STORED message is really persisted.

The client re-saves the whole message when the image editor closes
(``ChatEntry`` → ``chats.updateMessageMedia`` → ``chats.updateMessage`` →
``PUT /api/chats/message``). This file walks that backend path against a real
``ChatManager`` on disk:

* the message is saved with its attachment;
* one attachment is replaced by the bytes coming out of the editor;
* the chat is reloaded FROM THE FILE and must hold the edited bytes.

The last test pins the other half of the bug: ``api_update_message`` used to
answer ``200`` with ``{"error": ...}`` when it could not write, so the client
had no way to tell a saved edit from a lost one (no toast, no retry, and the
original picture came back on reload).
"""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from codx.junior.api import chat as chat_api
from codx.junior.chat_manager import ChatManager
from codx.junior.db import Chat, ChatAttachment, Message
from codx.junior.settings import CODXJuniorSettings

ORIGINAL = "b3JpZ2luYWw="  # "original"
EDITED = "ZWRpdGVk"  # "edited"


class _EventManager:
    """Collects the events a change announces to the connected clients."""

    def __init__(self):
        self.messages = []

    def message_event(self, chat=None, message=None, **kwargs):
        self.messages.append(message)

    def chat_event(self, chat=None, **kwargs):
        return None

    def __getattr__(self, name):
        def _noop(*args, **kwargs):
            return None

        return _noop


@pytest.fixture
def events():
    return _EventManager()


@pytest.fixture
def manager(tmp_path, events):
    root = tmp_path / "project"
    (root / ".codx").mkdir(parents=True, exist_ok=True)
    settings = CODXJuniorSettings(
        project_id="p1",
        project_name="project",
        abs_project_path=str(root),
        codx_path=str(root / ".codx"),
        task_workspace_isolation=False,
    )
    return ChatManager(settings=settings, event_manager=events)


def _attachment(base64_data):
    return ChatAttachment(
        file_name="screenshot.png",
        file_type="image/png",
        file_size=max(len(base64_data) * 3 // 4, 1),
        base64_data=base64_data,
        uploaded_at="2026-01-01T00:00:00",
    )


def _saved_chat(manager, **message_data):
    """Persist a chat with one user message and return the stored copy."""
    message = Message(doc_id="m-1", role="user", content="see", **message_data)
    manager.save_chat(chat=Chat(id="chat-1", name="chat", messages=[message]))
    return manager.find_by_id(chat_id="chat-1")


def test_an_edited_attachment_survives_a_real_message_save(manager, events):
    stored = _saved_chat(manager, attachments=[_attachment(ORIGINAL)])
    assert stored.messages[0].attachments[0].base64_data == ORIGINAL

    # Exactly what the client sends: the whole message, with the edited list.
    payload = {
        **stored.messages[0].model_dump(),
        "attachments": [_attachment(EDITED).model_dump()],
        "updated_at": "2026-01-02T00:00:00",
    }
    manager.update_message(chat=stored, message=Message(**payload))

    reloaded = manager.find_by_id(chat_id="chat-1")
    assert len(reloaded.messages) == 1, "the message was replaced, never duplicated"
    assert reloaded.messages[0].attachments[0].base64_data == EDITED
    # The change is announced, so other clients refresh without a reload.
    assert events.messages, "the edit must be announced to the connected clients"


def test_an_edited_message_picture_survives_a_real_message_save(manager):
    old = '{"src": "data:image/png;base64,b2xk", "alt": "a"}'
    new = '{"src": "data:image/png;base64,bmV3", "alt": "b"}'
    stored = _saved_chat(manager, images=[old])

    payload = {**stored.messages[0].model_dump(), "images": [new]}
    manager.update_message(chat=stored, message=Message(**payload))

    reloaded = manager.find_by_id(chat_id="chat-1")
    assert reloaded.messages[0].images == [new]


def test_a_write_that_cannot_happen_is_an_error_not_a_200_body(manager):
    """The client must be able to tell a saved edit from a lost one."""
    request = SimpleNamespace(
        json=lambda: asyncio.sleep(0, {"chat_id": "missing", "message": {"doc_id": "m-1"}}),
        state=SimpleNamespace(codx_junior_session=SimpleNamespace(get_chat_manager=lambda: manager)),
        query_params={},
    )

    async def _json():
        return {"chat_id": "missing", "message": {"doc_id": "m-1", "role": "user", "content": ""}}

    request.json = _json
    with pytest.raises(HTTPException) as error:
        asyncio.run(chat_api.api_update_message(request))
    assert error.value.status_code == 404
