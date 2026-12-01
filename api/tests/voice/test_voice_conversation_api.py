"""HTTP contract of the fluent conversation endpoints.

The router is mounted on a bare FastAPI app with a fake conversation service, so
the test only exercises the request/response shapes and the error translation.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior.api import voice as voice_api


class FakeConversation:
    def __init__(self):
        self.reply_calls = []
        self.interrupt_calls = []
        self.error = None

    async def reply(self, session_id, payload):
        self.reply_calls.append((session_id, payload))
        if self.error:
            raise self.error
        return {
            "message": {
                "doc_id": "a1",
                "role": "assistant",
                "content": "Hola.",
                "done": True,
            },
            "session_id": session_id,
            "interrupted": False,
            "profile": payload.profile or "analyst",
        }

    def interrupt(self, session_id, payload):
        self.interrupt_calls.append((session_id, payload))
        return {
            "interrupted": True,
            "session_id": session_id,
            "message": {"doc_id": payload.message_id, "done": True},
            "reason": payload.reason,
        }


def make_client(service):
    app = FastAPI()
    app.include_router(voice_api.router, prefix="/api")
    app.dependency_overrides[voice_api.get_conversation_service] = lambda: service
    return TestClient(app)


def test_reply_route_forwards_the_user_message_and_profile():
    service = FakeConversation()
    client = make_client(service)

    response = client.post(
        "/api/voice/sessions/vs-1/reply",
        json={
            "user_message_id": "u1",
            "text": "Hola",
            "language": "es-ES",
            "profile": "analyst",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["message"]["content"] == "Hola."
    session_id, payload = service.reply_calls[0]
    assert session_id == "vs-1"
    assert payload.user_message_id == "u1"
    assert payload.profile == "analyst"
    assert payload.language == "es-ES"


def test_interrupt_route_defaults_to_barge_in():
    service = FakeConversation()
    client = make_client(service)

    response = client.post(
        "/api/voice/sessions/vs-1/interrupt",
        json={"message_id": "a1", "spoken_text": "Hola"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["interrupted"] is True
    _, payload = service.interrupt_calls[0]
    assert payload.reason == "barge_in"
    assert payload.spoken_text == "Hola"


def test_a_running_task_turn_is_reported_as_conflict():
    service = FakeConversation()
    service.error = ValueError(
        "a task turn is already running in this chat; stop it first"
    )
    client = make_client(service)

    response = client.post(
        "/api/voice/sessions/vs-1/reply",
        json={"text": "Hola"},
    )

    assert response.status_code == 409
    assert "already running" in response.json()["detail"]


def test_conversation_capabilities_are_announced():
    # The capability payload is pure and can be checked without a session.
    from codx.junior.voice.conversation import conversation_capabilities

    payload = conversation_capabilities()
    assert payload["mode"] == "conversation"
    assert payload["available"] is True
    assert payload["interruptible"] is True
    assert set(payload["languages"]) == {"en", "es"}
    assert payload["max_tokens"] >= 60

