"""Realtime (``/v1/realtime``) adapter suite.

The cases live here so both the API router (``api/voice_realtime.py``) and the
protocol engine (``voice/realtime.py``) have a named suite for the
change-to-test gate; ``test_realtime.py`` re-exports them for the engine module.

No whisper, no LLM and no TTS provider is touched: the engine takes its
transcriber/replier/synthesizer as arguments, so the protocol is exercised with
deterministic fakes and a synthetic ``pcm16`` stream.
"""

import asyncio
import base64
from array import array

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from codx.junior.api import voice_realtime
from codx.junior.voice.realtime import (
    RealtimeEngine,
    RealtimeTicketStore,
    StreamingPcmVad,
    audio_delta_payload,
    decode_audio_base64,
    realtime_capabilities,
    split_sentences,
    text_chunks,
)
from codx.junior.voice.vad import encode_wav

RATE = 24000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def pcm(level: int, ms: int, rate: int = RATE) -> bytes:
    """Mono ``pcm16`` at a constant level (a stand-in for a room or a voice)."""
    samples = max(1, int(rate * ms / 1000))
    return array("h", [level] * samples).tobytes()


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class FakeVoiceService:
    """Stand-in voice service: records what the ticket route asked for."""

    def __init__(self) -> None:
        self.started = []
        self.validated = []

    def get_session_chat(self, session_id):
        self.validated.append(session_id)
        return object(), object()

    def start_session(self, payload):
        self.started.append(payload)
        session = type("FakeSession", (), {"session_id": "vs-new"})()
        return {}, session, True


def fake_factory(seen=None):
    """A Realtime engine with fake speech backends (no model, no network)."""

    def factory(*, codx_path, send, session_id):
        if seen is not None:
            seen.append((codx_path, session_id))

        async def replier(text, language, profile):
            return {
                "message": {"doc_id": "m1", "content": "Hola. ¿Qué tal?", "done": True},
                "session_id": session_id,
                "interrupted": False,
                "latency": {"e2e_ms": 12.0},
            }

        return RealtimeEngine(
            send=send,
            session_id=session_id,
            transcriber=lambda wav, language: {"text": "hola desde el audio"},
            replier=replier,
            synthesizer=lambda text, voice, language: {
                "content": encode_wav([1200] * 480, RATE),
                "mime": "audio/wav",
                "provider": "fake",
            },
            interrupter=lambda message_id, spoken_text: {"interrupted": True},
        )

    return factory


def make_app(service=None, factory=None) -> FastAPI:
    """The realtime router on a bare app, with the project scope faked."""
    app = FastAPI()
    app.include_router(voice_realtime.router, prefix="/api")
    app.dependency_overrides[voice_realtime.get_project_scope] = lambda: {
        "codx_path": "/tmp/project/.codx",
        "username": "tester",
    }
    app.dependency_overrides[voice_realtime.get_voice_service] = (
        lambda: service or FakeVoiceService()
    )
    if factory is not None:
        app.dependency_overrides[voice_realtime.get_engine_factory] = lambda: factory
    return app


def ticket_path(client: TestClient, body=None) -> str:
    response = client.post(
        "/api/v1/realtime/session", json=body or {"voice_session_id": "vs-1"}
    )
    assert response.status_code == 200, response.text
    return response.json()["websocket_path"]


# ---------------------------------------------------------------------------
# Tickets
# ---------------------------------------------------------------------------


def test_ticket_route_opens_a_session_and_returns_a_path():
    service = FakeVoiceService()
    client = TestClient(make_app(service))

    response = client.post(
        "/api/v1/realtime/session", json={"chat_id": "c1", "language": "es-ES"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["websocket_path"].startswith("/api/v1/realtime?ticket=")
    assert body["protocol"] == "openai-realtime"
    assert body["config"]["input_audio_format"] == "pcm16"
    assert service.started and service.started[0].chat_id == "c1"
    assert service.started[0].language == "es-ES"


def test_ticket_route_continues_an_existing_session():
    service = FakeVoiceService()
    client = TestClient(make_app(service))

    path = ticket_path(client, {"voice_session_id": "vs-42"})

    assert "ticket=" in path
    assert service.validated == ["vs-42"]
    assert service.started == []


def test_ticket_route_requires_a_destination():
    client = TestClient(make_app())

    response = client.post("/api/v1/realtime/session", json={})

    assert response.status_code == 422
    assert "chat_id" in response.text


def test_ticket_is_single_use_and_needs_a_project():
    store = RealtimeTicketStore(ttl=30)
    ticket = store.issue(username="u", codx_path="/tmp/p", session_id="vs")

    assert store.consume(ticket.value) is not None
    assert store.consume(ticket.value) is None
    assert store.consume("") is None
    with pytest.raises(ValueError):
        store.issue(username="u", codx_path="", session_id="vs")


def test_websocket_rejects_an_unknown_ticket():
    client = TestClient(make_app())

    with pytest.raises((WebSocketDisconnect, RuntimeError)):
        with client.websocket_connect("/api/v1/realtime?ticket=bogus") as socket:
            socket.receive_json()


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


def test_websocket_round_trip_from_audio_to_audio():
    seen = []
    client = TestClient(make_app(factory=fake_factory(seen)))
    path = ticket_path(client)
    transcripts = []
    audio_formats = []
    statuses = []

    with client.websocket_connect(path) as socket:
        assert socket.receive_json()["type"] == "session.created"
        socket.send_json(
            {
                "type": "session.update",
                "session": {"audio": {"input": {"format": {"rate": RATE}}}},
            }
        )
        assert socket.receive_json()["type"] == "session.updated"

        # A quiet room, then a voice, then silence: the server decides the turn.
        socket.send_json(
            {"type": "input_audio_buffer.append", "audio": b64(pcm(60, 320))}
        )
        socket.send_json(
            {"type": "input_audio_buffer.append", "audio": b64(pcm(4000, 400))}
        )
        socket.send_json(
            {"type": "input_audio_buffer.append", "audio": b64(pcm(60, 900))}
        )

        kinds = []
        while True:
            event = socket.receive_json()
            kinds.append(event["type"])
            if event["type"] == "conversation.item.input_audio_transcription.completed":
                transcripts.append(event["transcript"])
            if event["type"] == "response.audio.delta":
                audio_formats.append(event["format"])
            if event["type"] == "response.done":
                statuses.append(event["response"]["status"])
                break
            assert len(kinds) < 40, kinds

    assert "input_audio_buffer.speech_started" in kinds
    assert "input_audio_buffer.speech_stopped" in kinds
    assert transcripts == ["hola desde el audio"]
    assert audio_formats and set(audio_formats) == {"pcm16"}
    assert statuses == ["completed"]
    assert seen == [("/tmp/project/.codx", "vs-1")]


def test_websocket_answers_a_typed_item():
    client = TestClient(make_app(factory=fake_factory()))
    path = ticket_path(client)
    answer = ""

    with client.websocket_connect(path) as socket:
        assert socket.receive_json()["type"] == "session.created"
        socket.send_json(
            {
                "type": "conversation.item.create",
                "item": {"content": [{"type": "input_text", "text": "hola"}]},
            }
        )
        assert socket.receive_json()["type"] == "conversation.item.created"
        socket.send_json({"type": "response.create"})
        while True:
            event = socket.receive_json()
            if event["type"] == "response.audio_transcript.done":
                answer = event["transcript"]
            if event["type"] == "response.done":
                break

    assert answer == "Hola. ¿Qué tal?"


def test_websocket_reports_an_unknown_event_without_closing():
    client = TestClient(make_app(factory=fake_factory()))
    path = ticket_path(client)

    with client.websocket_connect(path) as socket:
        socket.receive_json()
        socket.send_json({"type": "nope.unknown"})
        error = socket.receive_json()
        assert error["type"] == "error"
        assert error["error"]["code"] == "unsupported_event_type"
        # The socket is still usable: a bad frame never kills the call.
        socket.send_json({"type": "input_audio_buffer.clear"})
        assert socket.receive_json()["type"] == "input_audio_buffer.cleared"


# ---------------------------------------------------------------------------
# Engine internals
# ---------------------------------------------------------------------------


def test_streaming_vad_finds_the_turn_boundaries():
    vad = StreamingPcmVad(sample_rate=RATE, silence_ms=400, min_speech_ms=100)

    assert vad.feed(pcm(60, 300))["speech_started"] is False
    assert vad.feed(pcm(4000, 300))["speech_started"] is True
    stopped = vad.feed(pcm(60, 700))
    assert stopped["speech_stopped"] is True
    # A boundary is reported once, not on every following frame.
    assert vad.feed(pcm(60, 400))["speech_stopped"] is False


def test_streaming_vad_keeps_a_quiet_room_quiet():
    vad = StreamingPcmVad(sample_rate=RATE)

    for _ in range(5):
        assert vad.feed(pcm(50, 400))["speech_started"] is False

    assert vad.noise_floor is not None and vad.noise_floor < 200


def test_barge_in_cancels_the_answer_and_marks_it_interrupted():
    async def scenario():
        events = []
        interrupted = []
        started = asyncio.Event()

        async def send(event):
            events.append(event)

        async def slow_replier(text, language, profile):
            started.set()
            await asyncio.sleep(5)
            return {"message": {"doc_id": "m1", "content": "nunca llega"}}

        engine = RealtimeEngine(
            send=send,
            session_id="vs-1",
            transcriber=lambda wav, language: {"text": "hola"},
            replier=slow_replier,
            interrupter=lambda message_id, spoken_text: interrupted.append(message_id),
        )
        await engine.start()
        await engine.handle(
            {
                "type": "conversation.item.create",
                "item": {"content": [{"type": "input_text", "text": "hola"}]},
            }
        )
        await engine.handle({"type": "response.create"})
        await asyncio.wait_for(started.wait(), timeout=2)
        engine.last_message_id = "m1"

        await engine._barge_in()

        statuses = [
            event["response"]["status"]
            for event in events
            if event["type"] == "response.done"
        ]
        assert statuses == ["cancelled"]
        assert interrupted == ["m1"]

    asyncio.run(scenario())


def test_split_sentences_groups_and_bounds_the_chunks():
    parts = split_sentences("Hola. ¿Que tal? " + "palabra " * 120)

    assert parts[0] == "Hola. ¿Que tal?"
    assert all(len(part) <= 280 for part in parts)
    assert split_sentences("") == []


def test_text_chunks_are_word_aligned():
    chunks = text_chunks("uno dos tres cuatro cinco seis", size=12)

    assert " ".join(chunks) == "uno dos tres cuatro cinco seis"
    assert all(len(chunk) <= 12 for chunk in chunks)


def test_audio_delta_turns_wav_into_pcm16():
    payload = audio_delta_payload(encode_wav([1000] * 480, RATE), "audio/wav")

    assert payload["format"] == "pcm16"
    assert payload["sample_rate"] == RATE
    assert len(payload["payload"]) == 960


def test_audio_delta_passes_compressed_audio_through():
    payload = audio_delta_payload(b"ID3fake", "audio/mpeg")

    assert payload == {
        "format": "audio/mpeg",
        "payload": b"ID3fake",
        "sample_rate": RATE,
    }


def test_decode_audio_base64_tolerates_missing_padding():
    assert decode_audio_base64(b64(b"abc")) == b"abc"
    assert decode_audio_base64("data:audio/pcm;base64," + b64(b"abc")) == b"abc"
    assert decode_audio_base64("") == b""
    with pytest.raises(ValueError):
        decode_audio_base64("%%%not-base64%%%")


def test_capabilities_describe_the_protocol():
    caps = realtime_capabilities()

    assert caps["protocol"] == "openai-realtime"
    assert caps["path"] == "/api/v1/realtime"
    assert "response.audio.delta" in caps["events_out"]
    assert caps["turn_detection"] == ["server_vad", "none"]


def test_ticket_route_answers_401_without_a_project_session():
    """An unauthenticated probe is a 401, not a 500 from a missing attribute.

    External engines ask for a ticket before they are configured, so this route
    is the first thing they touch; a 500 there reads as "the server is broken".
    """
    app = FastAPI()
    app.include_router(voice_realtime.router, prefix="/api")
    client = TestClient(app)

    response = client.post(
        "/api/v1/realtime/session", json={"voice_session_id": "vs-1"}
    )

    assert response.status_code == 401, response.text
    assert "authentication required" in response.text
