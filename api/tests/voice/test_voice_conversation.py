"""Tests of the fluent conversation mode.

The pure prompt/history helpers are tested directly; the service is driven with
a fake AI so the test never calls a provider. What is asserted is the product
contract: short profile-aware answers, everything persisted as chat messages,
and interruption leaving a marker the next turn can understand.
"""

import uuid
from types import SimpleNamespace

import pytest
from langchain.messages import AIMessage, HumanMessage

from codx.junior.db import Chat, Message
from codx.junior.model.agent import CostInfo
from codx.junior.voice.conversation import (
    ASSISTANT_TOOL_NAMES,
    VOICE_INTERRUPTION_KEY,
    ConversationService,
    build_assistant_system,
    build_conversation_system,
    conversation_history,
    spoken_answer,
)
from codx.junior.voice.model import (
    VoiceConversationRequest,
    VoiceInterruptRequest,
    VoiceSessionCreateRequest,
)
from codx.junior.voice.service import VoiceConversationService


class FakeChatManager:
    """Minimal merge-safe manager: enough for the conversation service."""

    def __init__(self, chats):
        self.chats = {chat.id: chat for chat in chats}

    def find_by_id(self, chat_id):
        chat = self.chats.get(str(chat_id))
        return chat.model_copy(deep=True) if chat else None

    def add_message(self, chat, message):
        stored = self.chats[chat.id]
        if not message.doc_id:
            message.doc_id = str(uuid.uuid4())
        if not any(item.doc_id == message.doc_id for item in stored.messages):
            stored.messages.append(message)
        return stored.model_copy(deep=True)

    def update_message(self, chat, message):
        stored = self.chats[chat.id]
        for index, existing in enumerate(stored.messages):
            if existing.doc_id == message.doc_id:
                stored.messages[index] = message
                break
        else:
            stored.messages.append(message)
        return stored.model_copy(deep=True)

    def update_chat_metadata(self, chat, metadata):
        stored = self.chats[chat.id]
        for key, value in metadata.items():
            if key != "messages" and hasattr(stored, key):
                setattr(stored, key, value)
        return stored.model_copy(deep=True)

    def save_chat(self, chat, chat_only=False):
        self.chats[chat.id] = chat
        return chat


class FakeProfile:
    def __init__(self, name="analyst", content="You are a careful analyst.", model=None):
        self.name = name
        self.content = content
        self.parsed_content = content
        self.llm_model = model


class FakeProfileManager:
    def __init__(self, profiles):
        self.profiles = {profile.name: profile for profile in profiles}

    def read_profile(self, name):
        return self.profiles.get(str(name))


class FakeSession:
    def __init__(self, tmp_path, chats, profiles=None):
        self.settings = SimpleNamespace(
            codx_path=str(tmp_path / ".codx"),
            project_id="project-1",
            project_name="Test project",
        )
        self.project_id = "project-1"
        self.user = SimpleNamespace(username="alice")
        self.manager = FakeChatManager(chats)
        self.profile_manager = FakeProfileManager(profiles or [])

    def get_chat_manager(self):
        return self.manager

    def get_profile_manager(self):
        return self.profile_manager

    def switch_project(self, project_id):
        return self


class FakeAI:
    """Streams a fixed answer through the callback, like SmolAgent does."""

    def __init__(self, chunks=None, error=None, delay=0, cancelled_error=None):
        self.chunks = chunks or ["Hola. ", "¿En qué te ayudo?"]
        self.error = error
        self.delay = delay
        self.cancelled_error = cancelled_error
        self.calls = []
        self.started = None

    async def a_chat_run(self, **kwargs):
        self.calls.append(kwargs)
        callback = kwargs.get("callback")
        token = kwargs.get("cancellation_token")
        if self.delay:
            import asyncio

            self.started = asyncio.Event()
            self.started.set()
        accumulated = ""
        for chunk in self.chunks:
            if self.delay:
                import asyncio

                await asyncio.sleep(self.delay)
            if token is not None and token.is_cancelled:
                if self.cancelled_error:
                    raise self.cancelled_error
                raise RuntimeError("cancelled")
            accumulated += chunk
            # SmolAgent's callback sender hands over the FULL answer so far.
            callback(accumulated, False)
        if self.error:
            raise self.error
        return SimpleNamespace(
            content=accumulated,
            cost=CostInfo(iteration_cost_cxjcoins=0.004, output_tokens=12),
        )


@pytest.fixture
def chat():
    return Chat(
        id="chat-1",
        name="Conversation",
        owner_project_id="project-1",
        mode="chat",
        profiles=["analyst"],
        messages=[],
    )


def make_service(tmp_path, chat, ai=None, profiles=None):
    session = FakeSession(
        tmp_path,
        [chat],
        profiles=profiles or [FakeProfile()],
    )
    voice = VoiceConversationService(session)
    _, voice_session, _ = voice.start_session(
        VoiceSessionCreateRequest(chat_id=chat.id, announce=False)
    )
    ai = ai or FakeAI()
    service = ConversationService(
        session,
        voice_service=voice,
        ai_factory=lambda *args, **kwargs: ai,
    )
    return service, voice_session, session, ai


# ---------------------------------------------------------------------------
# Prompt and history
# ---------------------------------------------------------------------------


def test_conversation_overlay_keeps_the_profile_and_speaks_spanish():
    system = build_conversation_system(
        [FakeProfile()], "es-ES", project_name="Payments", user_name="Ana"
    )

    assert "You are a careful analyst." in system
    assert "CONVERSACIÓN DE VOZ EN DIRECTO" in system
    assert "Responde en español" in system
    assert "You are talking with Ana." in system
    assert "Project: Payments" in system


def test_assistant_system_includes_duties_and_workspace():
    system = build_assistant_system(
        [],
        "en-US",
        user_name="Ana",
        user_role="admin",
        screen_path="/acme/workspace/payments/tasks",
        screen_title="Tasks",
        workspace="Active project: Payments\nProjects: Payments (p1)",
    )

    assert "YOUR JOB AS THE CODx-JUNIOR ASSISTANT" in system
    assert "settings_apply(confirm=true)" in system
    assert "Active project: Payments" in system
    assert "looking at: /acme/workspace/payments/tasks" in system
    assert "admin" in system


def test_conversation_overlay_uses_a_fallback_language_rule():
    system = build_conversation_system([], "fr-FR")
    assert "Answer in French." in system
    assert "LIVE VOICE CONVERSATION" in system


def test_history_clips_old_turns_and_marks_interruptions():
    current = Message(doc_id="u2", role="user", content="¿Y el presupuesto?")
    interrupted = Message(
        doc_id="a1",
        role="assistant",
        content="El estado es verde pero",
        meta_data={
            VOICE_INTERRUPTION_KEY: {
                "reason": "barge_in",
                "spoken_text": "El estado es verde",
            }
        },
    )
    chat = Chat(
        id="chat-1",
        messages=[
            Message(doc_id="u1", role="user", content="¿Cómo va el proyecto?"),
            interrupted,
            current,
        ],
    )

    history = conversation_history(chat, current)

    assert len(history) == 2
    assert isinstance(history[0], HumanMessage)
    assert isinstance(history[1], AIMessage)
    assert "interrupted by the user after" in history[1].content
    assert "El estado es verde" in history[1].content
    assert all("¿Y el presupuesto?" != item.content for item in history)


def test_history_ignores_notices_and_hidden_messages():
    current = Message(doc_id="u2", role="user", content="sigue")
    chat = Chat(
        id="chat-1",
        messages=[
            Message(
                doc_id="n1",
                role="assistant",
                content="Call started",
                meta_data={"voice_notice": "started"},
            ),
            Message(doc_id="h1", role="assistant", content="secret", hide=True),
            current,
        ],
    )

    assert conversation_history(chat, current) == []


def test_spoken_answer_removes_markdown_and_bounds_the_monologue():
    value = spoken_answer(
        "## Plan\n\n- **Uno**: abre el archivo `app.py`\n- Dos: ejecuta los tests\n"
        + ("palabra " * 300)
    )

    assert "##" not in value
    assert "**" not in value
    assert "`" not in value
    assert len(value) <= 901
    assert value.endswith("…")


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_reply_streams_and_persists_a_short_profile_answer(tmp_path, chat):
    service, voice_session, session, ai = make_service(tmp_path, chat)

    response = await service.reply(
        voice_session.session_id,
        VoiceConversationRequest(text="Hola, ¿cómo va todo?"),
    )

    assert response["interrupted"] is False
    assert response["message"]["content"] == "Hola. ¿En qué te ayudo?"
    assert response["message"]["done"] is True
    assert response["message"]["meta_data"]["voice"]["mode"] == "conversation"
    assert response["message"]["meta_data"]["conversation"]["finished_at"]
    assert response["message"]["profiles"] == ["analyst"]
    # The answer is a normal chat message, next to the user message.
    stored = session.manager.chats["chat-1"]
    assert [message.role for message in stored.messages][-2:] == ["user", "assistant"]
    assert stored.messages[-1].reply_to == stored.messages[-2].doc_id
    # The turn is recorded in the call session.
    assert service.store.get(voice_session.session_id).turn_count == 1
    # The profile is used and the budget is forwarded to the provider.
    assert ai.calls[0]["max_response_length"] == service.max_tokens
    assert ai.calls[0]["chat_id"] == "chat-1"
    assert response["profile"] == "analyst"
    # The assistant turn is tool-enabled but keeps the voice system prompt only.
    assert ai.calls[0]["minimal_system"] is True
    assert "assistant_workspace" in ai.calls[0]["tools"]
    assert set(ai.calls[0]["tools"]) == set(ASSISTANT_TOOL_NAMES)
    assert "effort" in ai.calls[0]["headers"]


@pytest.mark.asyncio
async def test_reply_uses_the_account_language_when_the_request_has_none(
    tmp_path, chat
):
    session = FakeSession(tmp_path, [chat], profiles=[FakeProfile()])
    session.user.language = "es"
    voice = VoiceConversationService(session)
    _, voice_session, _ = voice.start_session(
        VoiceSessionCreateRequest(chat_id=chat.id, language="en-US", announce=False)
    )
    captured = {}

    def factory(_settings, _model, _user, system, _session):
        captured["system"] = system
        return FakeAI()

    service = ConversationService(session, voice_service=voice, ai_factory=factory)
    await service.reply(
        voice_session.session_id,
        VoiceConversationRequest(text="Hola, ¿cómo va todo?"),
    )

    assert "Responde en español" in captured["system"]
    assert "Respond in English" not in captured["system"]


@pytest.mark.asyncio
async def test_reply_persists_a_failure_but_does_not_leave_a_dead_bubble(tmp_path, chat):
    service, voice_session, session, _ = make_service(
        tmp_path, chat, ai=FakeAI(chunks=["No puedo "], error=RuntimeError("provider down"))
    )

    response = await service.reply(
        voice_session.session_id,
        VoiceConversationRequest(text="Hola"),
    )

    assert "provider down" in response["error"]
    stored = session.manager.chats["chat-1"]
    message = stored.messages[-1]
    assert message.done is True
    assert message.error == "provider down"
    assert message.content == "No puedo"


@pytest.mark.asyncio
async def test_interrupt_cancels_a_live_generation_and_keeps_the_partial(
    tmp_path, chat
):
    from codx.junior.ai.cancellation import CancelledError

    ai = FakeAI(chunks=["Uno. ", "Dos. ", "Tres."], delay=0.02, cancelled_error=CancelledError("stop"))
    service, voice_session, session, _ = make_service(tmp_path, chat, ai=ai)

    import asyncio

    task = asyncio.create_task(
        service.reply(voice_session.session_id, VoiceConversationRequest(text="Hola"))
    )
    for _ in range(100):
        if ai.started is not None:
            break
        await asyncio.sleep(0.01)
    await ai.started.wait()
    await asyncio.sleep(0.03)
    stored = session.manager.chats["chat-1"]
    live = next(
        message
        for message in stored.messages
        if message.role == "assistant" and message.done is False
    )

    response = service.interrupt(
        voice_session.session_id,
        VoiceInterruptRequest(message_id=live.doc_id, reason="barge_in"),
    )
    result = await task

    assert response["interrupted"] is True
    assert result["interrupted"] is True
    assert result["message"]["done"] is True
    assert VOICE_INTERRUPTION_KEY in result["message"]["meta_data"]
    assert "Uno." in result["message"]["content"] or result["message"]["content"] == ""


def test_interrupt_marks_the_partial_answer_and_creates_the_flag(tmp_path, chat):
    service, voice_session, session, _ = make_service(tmp_path, chat)
    message = Message(
        doc_id="a-live",
        role="assistant",
        content="Te estaba contando que",
        done=False,
        meta_data={"voice": {"session_id": voice_session.session_id}},
    )
    session.manager.chats["chat-1"].messages.append(message)

    response = service.interrupt(
        voice_session.session_id,
        VoiceInterruptRequest(
            message_id="a-live",
            spoken_text="Te estaba contando",
            spoken_chars=19,
            reason="barge_in",
        ),
    )

    assert response["interrupted"] is True
    stored = session.manager.chats["chat-1"].messages[-1]
    assert stored.done is True
    record = stored.meta_data[VOICE_INTERRUPTION_KEY]
    assert record["spoken_text"] == "Te estaba contando"
    assert record["reason"] == "barge_in"
    # The flag file survives for a cross-worker generator to observe.
    assert service.store.root.joinpath("interrupts", "a-live.json").exists()


def test_interrupt_hides_an_empty_partial(tmp_path, chat):
    service, voice_session, session, _ = make_service(tmp_path, chat)
    message = Message(
        doc_id="a-empty",
        role="assistant",
        content="",
        done=False,
        meta_data={"voice": {"session_id": voice_session.session_id}},
    )
    session.manager.chats["chat-1"].messages.append(message)

    service.interrupt(
        voice_session.session_id,
        VoiceInterruptRequest(message_id="a-empty", reason="user_spoke"),
    )

    stored = session.manager.chats["chat-1"].messages[-1]
    assert stored.hide is True
    assert stored.meta_data[VOICE_INTERRUPTION_KEY]["reason"] == "user_spoke"


# ---------------------------------------------------------------------------
# Profile resolution of a turn
# ---------------------------------------------------------------------------


def test_the_requested_profile_takes_precedence_when_it_exists(tmp_path, chat):
    service, _voice_session, _session, _ai = make_service(
        tmp_path, chat, profiles=[FakeProfile("analyst"), FakeProfile("Canvas")]
    )

    names = [profile.name for profile in service._profiles(chat, "Canvas")]

    assert names == ["Canvas", "analyst"]


@pytest.mark.asyncio
async def test_unknown_requested_profile_keeps_the_chat_profile(tmp_path, chat):
    """A pinned profile this project cannot resolve must not kill the turn.

    Regression: a call started in a chat pinned to ``Canvas`` — a profile that
    only exists in another project, or one renamed/deleted since — failed every
    turn with ``profile 'Canvas' not found``, which the voice overlay spoke to
    the user as "Something went wrong".
    """
    service, voice_session, _session, ai = make_service(tmp_path, chat)

    response = await service.reply(
        voice_session.session_id,
        VoiceConversationRequest(text="show me the tasks board", profile="Canvas"),
    )

    assert ai.calls, "the turn must still reach the model"
    assert response["profile"] == "analyst"
    assert response["message"]["profiles"] == ["analyst"]
