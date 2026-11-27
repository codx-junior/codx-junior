"""
Tests for the global PATs (``security/api_tokens.py``), the OpenAI-compatible
service (``openai_api.py``) and its HTTP surface (``api/chatGPTLikeApi.py``).

Run with::

    PYTHONPATH=api python -m pytest api/tests/test_api_tokens_openai_api_chatGPTLikeApi.py -q

What is proven here:

* a PAT is GLOBAL: it stores no owner and only a digest of its secret;
* a PAT declares the profiles (models) it can reach, and the OpenAI-compatible
  endpoint routes the ``model`` field to that profile;
* a conversation survives between calls (``conversation_id``) and can be
  recovered (``GET /v1/conversations/{id}``) without duplicating its history.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior import openai_api as service
from codx.junior.api import chatGPTLikeApi
from codx.junior.db import Chat, Message
from codx.junior.security import api_tokens as store


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------
class FakeProfile:
    def __init__(self, name, active=False, model_name=None, description=""):
        self.name = name
        self.description = description or f"{name} profile"
        self.api_settings = SimpleNamespace(
            active=active, model_name=model_name, description=None
        )


class FakeProject:
    def __init__(self, project_name, project_id, profiles):
        self.project_name = project_name
        self.project_id = project_id
        self.profiles = profiles


class FakeChatManager:
    """Chat storage of ONE project, like the real per-project chat manager."""

    def __init__(self, state, project_id):
        self.state = state
        self.project_id = project_id

    def find_by_id(self, chat_id):
        return self.state["chats"].get(f"{self.project_id}:{chat_id}")


class FakeSession:
    """Minimal session: persists chats per project and answers with the profile."""

    def __init__(self, settings, state):
        self.settings = settings
        self.state = state
        self.project_id = settings.project_id

    def get_chat_manager(self):
        return FakeChatManager(self.state, self.project_id)

    async def chat_with_project(self, chat):
        self.state["calls"].append(chat)
        if not chat.id:
            self.state["seq"] += 1
            chat.id = f"chat-{self.state['seq']}"
        profile = chat.profiles[0] if chat.profiles else "?"
        chat.messages.append(Message(role="assistant", content=f"reply by {profile}"))
        self.state["chats"][f"{self.project_id}:{chat.id}"] = chat
        return chat, []


@pytest.fixture()
def token_db(monkeypatch):
    """In-memory replacement of the ``api_tokens`` settings section."""
    state = {"sections": {}}

    def read_global_settings(refresh=False):
        return SimpleNamespace(api_tokens=state["sections"].get("api_tokens", []))

    def write_settings_section(section, data):
        state["sections"][section] = data

    monkeypatch.setattr(store, "read_global_settings", read_global_settings)
    monkeypatch.setattr(store, "write_settings_section", write_settings_section)
    store._LAST_TOUCH.clear()
    return state


@pytest.fixture()
def world(token_db):
    state = {"chats": {}, "calls": [], "seq": 0}
    projects = {
        "p1": FakeProject(
            "demo",
            "proj-1",
            [FakeProfile("developer", active=True), FakeProfile("reviewer")],
        ),
        "p2": FakeProject(
            "other", "proj-2", [FakeProfile("coder", active=True, model_name="coder-xl")]
        ),
    }
    return SimpleNamespace(
        state=state,
        projects=projects,
        project_lister=lambda: projects,
        profile_lister=lambda settings: settings.profiles,
        session_factory=lambda settings: FakeSession(settings, state),
    )


def run(coro):
    return asyncio.run(coro)


def chat(world, secret, body):
    return run(
        service.chat_completion(
            secret,
            body,
            project_lister=world.project_lister,
            profile_lister=world.profile_lister,
            session_factory=world.session_factory,
        )
    )


def stored_chat(world, project_id, chat_id):
    return world.state["chats"][f"{project_id}:{chat_id}"]


def models(world, secret):
    return service.list_models(
        secret,
        project_lister=world.project_lister,
        profile_lister=world.profile_lister,
    )


# ---------------------------------------------------------------------------
# The PAT is global
# ---------------------------------------------------------------------------
def test_token_is_global_and_only_its_digest_is_stored(token_db):
    token, secret = store.create_token(name="n8n workflow", profiles=["developer"])

    assert secret.startswith(store.TOKEN_PREFIX)
    assert token.token_hash == store.hash_token(secret)
    assert token.prefix == secret[: store.PREFIX_LENGTH]
    assert secret not in token.token_hash and secret not in token.prefix

    # No owner: a PAT is not tied to a user.
    assert not hasattr(token, "username")
    assert not hasattr(token, "user")

    view = store.public_view(token)
    assert "token" not in view and "token_hash" not in view
    assert view["profiles"] == ["developer"]

    # It lives in the global settings section, not in a project or a user.
    assert token_db["sections"]["api_tokens"][0]["id"] == token.id


def test_find_token_requires_a_live_global_token(token_db):
    token, secret = store.create_token(name="cli", profiles=["developer"])
    assert store.find_token(secret).id == token.id
    assert store.find_token("") is None
    assert store.find_token("cxj_pat_nope") is None

    store.update_token(token.id, enabled=False)
    assert store.find_token(secret) is None

    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    token2, secret2 = store.create_token(name="old", expires_at=expired)
    assert store.find_token(secret2) is None
    assert store.is_expired(token2)

    token3, secret3 = store.create_token(name="fresh")
    assert store.find_token(secret3).id == token3.id


def test_tokens_are_listed_and_revoked(token_db):
    first, _ = store.create_token(name="a")
    second, _ = store.create_token(name="b")
    assert [token.id for token in store.list_tokens()] == [first.id, second.id]

    store.update_token(first.id, name="a renamed", profiles=["developer"])
    assert store.get_token(first.id).name == "a renamed"
    assert store.get_token(first.id).profiles == ["developer"]

    assert store.delete_token(second.id) is True
    assert store.delete_token(second.id) is False
    assert [token.id for token in store.list_tokens()] == [first.id]


# ---------------------------------------------------------------------------
# The PAT defines the models (profiles) it can reach
# ---------------------------------------------------------------------------
def test_models_are_the_profiles_granted_to_the_token(world):
    _, granted = store.create_token(name="explicit", profiles=["developer"])
    assert [model["id"] for model in models(world, granted)["data"]] == ["demo/developer"]

    # A profile is also reachable by the name it publishes in api_settings.
    _, published = store.create_token(name="published", profiles=["coder-xl"])
    assert [model["id"] for model in models(world, published)["data"]] == ["coder-xl"]

    # No grant (or ['*']) means "everything already exposed through the API".
    _, exposed = store.create_token(name="all")
    assert [model["id"] for model in models(world, exposed)["data"]] == [
        "demo/developer",
        "coder-xl",
    ]

    # 'reviewer' is not exposed and not granted: it never appears.
    assert "demo/reviewer" not in [model["id"] for model in models(world, exposed)["data"]]


def test_invalid_token_is_rejected(world):
    with pytest.raises(service.OpenAIApiError) as info:
        models(world, "cxj_pat_wrong")
    assert info.value.status == 401
    assert info.value.code == "invalid_api_key"


# ---------------------------------------------------------------------------
# The model field routes the request to the profile
# ---------------------------------------------------------------------------
def test_chat_completion_routes_the_model_field_to_the_profile(world):
    _, secret = store.create_token(name="chat", profiles=["developer", "coder-xl"])

    payload = chat(
        world, secret, {"model": "developer", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert payload["object"] == "chat.completion"
    assert payload["model"] == "demo/developer"
    assert payload["choices"][0]["message"] == {
        "role": "assistant",
        "content": "reply by developer",
        "refusal": None,
        "annotations": [],
    }
    assert payload["usage"]["total_tokens"] > 0
    chat_id = payload["conversation_id"]
    assert chat_id and stored_chat(world, "proj-1", chat_id).profiles == ["developer"]

    # The same token routed to another profile of another project.
    other = chat(
        world, secret, {"model": "coder-xl", "messages": [{"role": "user", "content": "hi"}]}
    )
    assert other["model"] == "coder-xl"
    assert other["choices"][0]["message"]["content"] == "reply by coder"


def test_model_outside_the_token_grants_is_rejected(world):
    _, secret = store.create_token(name="chat", profiles=["developer"])
    with pytest.raises(service.OpenAIApiError) as info:
        chat(world, secret, {"model": "reviewer", "messages": [{"role": "user", "content": "hi"}]})
    assert info.value.status == 404
    assert info.value.code == "model_not_found"

    with pytest.raises(service.OpenAIApiError) as missing:
        chat(world, secret, {"messages": [{"role": "user", "content": "hi"}]})
    assert missing.value.code == "model_required"


def test_empty_messages_are_rejected(world):
    _, secret = store.create_token(name="chat", profiles=["developer"])
    with pytest.raises(service.OpenAIApiError) as info:
        chat(world, secret, {"model": "developer", "messages": []})
    assert info.value.status == 400
    assert info.value.code == "messages_required"


# ---------------------------------------------------------------------------
# Conversation recovery
# ---------------------------------------------------------------------------
def test_conversation_is_continued_and_recovered_by_its_id(world):
    _, secret = store.create_token(name="chat", profiles=["developer"])

    first = chat(
        world, secret, {"model": "developer", "messages": [{"role": "user", "content": "hi"}]}
    )
    conversation_id = first["conversation_id"]
    assert conversation_id

    # The client resends the whole history: it must NOT be duplicated.
    second = chat(
        world,
        secret,
        {
            "model": "developer",
            "conversation_id": conversation_id,
            "messages": [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "reply by developer"},
                {"role": "user", "content": "again"},
            ],
        },
    )
    assert second["conversation_id"] == conversation_id
    stored = stored_chat(world, "proj-1", conversation_id)
    assert [(message.role, message.content) for message in stored.messages] == [
        ("user", "hi"),
        ("assistant", "reply by developer"),
        ("user", "again"),
        ("assistant", "reply by developer"),
    ]

    # Recovering the conversation returns the stored transcript.
    conversation = service.get_conversation(
        secret,
        conversation_id,
        project_lister=world.project_lister,
        profile_lister=world.profile_lister,
        session_factory=world.session_factory,
    )
    assert conversation["object"] == "conversation"
    assert conversation["id"] == conversation_id
    assert conversation["metadata"]["model"] == "demo/developer"
    assert [message["role"] for message in conversation["messages"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert conversation["data"][0]["type"] == "message"
    assert conversation["data"][1]["content"][0]["type"] == "output_text"


def test_unknown_conversation_is_not_found(world):
    _, secret = store.create_token(name="chat", profiles=["developer"])
    with pytest.raises(service.OpenAIApiError) as info:
        service.get_conversation(
            secret,
            "chat-does-not-exist",
            project_lister=world.project_lister,
            profile_lister=world.profile_lister,
            session_factory=world.session_factory,
        )
    assert info.value.status == 404
    assert info.value.code == "conversation_not_found"


def test_conversation_of_another_project_is_rejected(world):
    _, secret = store.create_token(name="chat", profiles=["developer", "coder-xl"])
    other = chat(
        world, secret, {"model": "coder-xl", "messages": [{"role": "user", "content": "hi"}]}
    )
    with pytest.raises(service.OpenAIApiError) as info:
        chat(
            world,
            secret,
            {
                "model": "developer",
                "conversation_id": other["conversation_id"],
                "messages": [{"role": "user", "content": "hi"}],
            },
        )
    assert info.value.status == 409
    assert info.value.code == "conversation_project_mismatch"


# ---------------------------------------------------------------------------
# HTTP surface
# ---------------------------------------------------------------------------
@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(chatGPTLikeApi.router, prefix="/api")
    return TestClient(app)


def test_models_endpoint_answers_401_without_a_valid_pat(client):
    response = client.get("/api/v1/models", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_models_endpoint_serves_the_token_profiles(client, monkeypatch):
    seen = {}

    def fake_list_models(secret, **kwargs):
        seen["secret"] = secret
        return {"object": "list", "data": [{"id": "demo/developer", "object": "model"}]}

    monkeypatch.setattr(service, "list_models", fake_list_models)
    response = client.get(
        "/api/v1/models", headers={"Authorization": "Bearer cxj_pat_test"}
    )
    assert response.status_code == 200
    assert response.json()["data"][0]["id"] == "demo/developer"
    assert seen["secret"] == "cxj_pat_test"


def test_completions_endpoint_maps_the_prompt_to_a_message(client, monkeypatch):
    captured = {}

    async def fake_chat_completion(secret, body, **kwargs):
        captured["secret"] = secret
        captured["body"] = body
        return {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 0,
            "model": body["model"],
            "conversation_id": "chat-1",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}}],
            "usage": {},
        }

    monkeypatch.setattr(service, "chat_completion", fake_chat_completion)
    response = client.post(
        "/api/v1/completions",
        headers={"Authorization": "Bearer cxj_pat_test"},
        json={"model": "demo/developer", "prompt": "hello"},
    )
    assert response.status_code == 200
    assert captured["body"]["messages"] == [{"role": "user", "content": "hello"}]
    assert response.headers["x-codx-conversation-id"] == "chat-1"


def test_conversation_endpoint_returns_the_stored_transcript(client, monkeypatch):
    monkeypatch.setattr(
        service,
        "get_conversation",
        lambda secret, conversation_id, **kwargs: {
            "id": conversation_id,
            "object": "conversation",
            "messages": [{"role": "user", "content": "hi"}],
        },
    )
    response = client.get(
        "/api/v1/conversations/chat-1", headers={"Authorization": "Bearer cxj_pat_test"}
    )
    assert response.status_code == 200
    assert response.json()["object"] == "conversation"
    assert response.json()["messages"][0]["content"] == "hi"


def test_chat_completions_endpoint_reports_api_errors(client, monkeypatch):
    async def boom(secret, body, **kwargs):
        raise service.OpenAIApiError(
            "Profile 'nope' is not available for this token.",
            status=404,
            code="model_not_found",
        )

    monkeypatch.setattr(service, "chat_completion", boom)
    response = client.post(
        "/api/v1/chat/completions",
        headers={"Authorization": "Bearer cxj_pat_test"},
        json={"model": "nope", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "model_not_found"
