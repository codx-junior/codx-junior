"""Tests for the voice-agent upgrades.

Three capabilities are proven here, all offline (no model, no provider):

* server VAD: a clip of silence + speech + silence is separated into the
  utterance and the dead air around it (the trim that speeds transcription),
* turn latency: the timer turns streaming marks into stage milliseconds and the
  store aggregates them (``GET /api/voice/metrics``),
* the OpenAI compatible ``/v1/audio/{transcriptions,speech}`` adapter, which is
  what lets an external speech pipeline point at this deployment.
"""

import math
from array import array

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior.api import voice as voice_api
from codx.junior.api import voice_openai
from codx.junior.voice.conversation import conversation_capabilities
from codx.junior.voice.latency import (
    TurnTimer,
    VoiceLatencyStore,
    has_sentence,
    latency_capabilities,
)
from codx.junior.voice.vad import (
    VoiceActivityDetector,
    decode_audio,
    encode_wav,
    server_vad_enabled,
    vad_capabilities,
)


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------


def tone(ms, amplitude=6000, sample_rate=16000, frequency=220.0):
    """A loud tone, standing in for a spoken vowel."""
    count = int(sample_rate * ms / 1000)
    return array(
        "h",
        [
            int(amplitude * math.sin(2 * math.pi * frequency * index / sample_rate))
            for index in range(count)
        ],
    )


def quiet(ms, sample_rate=16000, amplitude=20):
    """A quiet room: a constant low floor, not digital silence."""
    count = int(sample_rate * ms / 1000)
    return array("h", [amplitude if index % 2 else -amplitude for index in range(count)])


def clip(*parts):
    joined = array("h")
    for part in parts:
        joined.extend(part)
    return joined


# ---------------------------------------------------------------------------
# Server VAD
# ---------------------------------------------------------------------------


def test_vad_separates_the_utterance_from_the_silence():
    samples = clip(quiet(600), tone(500), quiet(600))
    detector = VoiceActivityDetector()

    segments = detector.detect(samples)

    assert len(segments) == 1
    segment = segments[0]
    # The speech starts ~600 ms in; padding may pull it slightly earlier but it
    # must never swallow the whole leading silence.
    assert 400 <= segment["start_ms"] <= 700
    assert segment["duration_ms"] >= 400
    assert segment["peak_rms"] > 1000


def test_vad_trim_removes_the_dead_air():
    samples = clip(quiet(800), tone(500), quiet(800))
    detector = VoiceActivityDetector()

    trimmed, segments = detector.trim(samples)

    assert segments
    assert 0 < len(trimmed) < len(samples)
    # Trimming must keep the words: at least the tone itself survives.
    assert len(trimmed) >= len(tone(400))


def test_vad_reports_no_speech_for_a_silent_clip():
    samples = quiet(1200)

    detector = VoiceActivityDetector()

    assert detector.detect(samples) == []
    trimmed, segments = detector.trim(samples)
    assert segments == []
    assert len(trimmed) == 0


def test_vad_keeps_a_short_utterance_that_would_fail_a_naive_gate():
    # 300 ms is shorter than the default min_speech_ms window is wide, but it is
    # a real word ("sí"), so the detector must still report it.
    samples = clip(quiet(400), tone(300), quiet(400))
    detector = VoiceActivityDetector(min_speech_ms=240)

    assert detector.has_speech(samples) is True


def test_decode_audio_reads_wav_and_raw_pcm():
    samples = tone(200)
    payload = encode_wav(samples, 16000)

    decoded, rate = decode_audio(payload, filename="clip.wav")
    assert rate == 16000
    assert len(decoded) == len(samples)

    raw, rate = decode_audio(samples.tobytes(), sample_rate=16000)
    assert rate == 16000
    assert len(raw) == len(samples)


def test_decode_audio_rejects_compressed_and_broken_payloads():
    with pytest.raises(ValueError):
        decode_audio(b"not a wav", filename="clip.webm")
    with pytest.raises(ValueError):
        decode_audio(b"", filename="clip.wav")


def test_server_vad_is_on_by_default_and_has_a_kill_switch(monkeypatch):
    monkeypatch.delenv("CODX_JUNIOR_VOICE_SERVER_VAD", raising=False)
    assert server_vad_enabled() is True
    assert vad_capabilities()["enabled"] is True

    monkeypatch.setenv("CODX_JUNIOR_VOICE_SERVER_VAD", "0")
    assert server_vad_enabled() is False
    capabilities = vad_capabilities()
    assert capabilities["available"] is True
    assert capabilities["enabled"] is False
    assert "CODX_JUNIOR_VOICE_SERVER_VAD" in capabilities["reason"]


# ---------------------------------------------------------------------------
# Turn latency
# ---------------------------------------------------------------------------


def test_has_sentence_detects_the_first_speakable_sentence():
    assert has_sentence("Claro, ahora te lo cuento.") is True
    assert has_sentence("Claro") is False
    assert has_sentence("") is False
    # A single word plus a period is not a whole sentence worth speaking first.
    assert has_sentence("Ok.") is False


def test_turn_timer_reports_stage_milliseconds():
    timer = TurnTimer(session_id="s-1", chat_id="c-1", client_stt_ms=120.0)

    timer.mark_first_token()
    timer.mark_first_sentence()
    timer.mark_done(chars=42)

    report = timer.to_dict()
    assert report["session_id"] == "s-1"
    assert report["stt_ms"] == 120.0
    assert report["llm_first_token_ms"] is not None
    assert report["llm_first_sentence_ms"] >= report["llm_first_token_ms"]
    assert report["e2e_ms"] >= report["llm_first_sentence_ms"]
    assert report["chars"] == 42
    assert report["interrupted"] is False


def test_turn_timer_keeps_the_first_mark_of_each_stage():
    timer = TurnTimer()

    timer.mark_first_token()
    first = timer.elapsed_ms("first_token")
    timer.mark_first_token()

    assert timer.elapsed_ms("first_token") == first


def test_latency_store_aggregates_the_last_turns(tmp_path):
    store = VoiceLatencyStore(tmp_path / "voice" / "latency.jsonl")

    for value in (100.0, 200.0, 300.0):
        store.record({"session_id": "s", "e2e_ms": value, "interrupted": False})
    store.record({"session_id": "s", "source": "client", "tts_ttfa_ms": 90.0})

    summary = store.summarize(limit=50)

    assert summary["turns"] == 4
    assert summary["metrics"]["e2e_ms"]["count"] == 3
    assert summary["metrics"]["e2e_ms"]["p50"] == 200.0
    assert summary["metrics"]["tts_ttfa_ms"]["count"] == 1
    assert summary["interrupted"] == 0
    assert summary["path"].endswith("latency.jsonl")


def test_latency_store_survives_a_corrupt_line(tmp_path):
    path = tmp_path / "latency.jsonl"
    path.write_text('{"e2e_ms": 10}\nnot json\n', encoding="utf-8")
    store = VoiceLatencyStore(path)

    assert store.summarize()["metrics"]["e2e_ms"]["count"] == 1


def test_capabilities_announce_the_new_mechanisms():
    conversation = conversation_capabilities()
    assert conversation["turn_latency"]["available"] is True
    assert "e2e_ms" in latency_capabilities()["metrics"]
    assert vad_capabilities()["frame_ms"] == 20


# ---------------------------------------------------------------------------
# HTTP: metrics + VAD routes
# ---------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    return VoiceLatencyStore(tmp_path / "latency.jsonl")


@pytest.fixture
def client(store):
    app = FastAPI()
    app.include_router(voice_api.router, prefix="/api")
    app.include_router(voice_openai.router, prefix="/api")
    app.dependency_overrides[voice_api.get_latency_store] = lambda: store
    return TestClient(app)


def test_metrics_route_returns_the_aggregate(client, store):
    store.record({"session_id": "s", "e2e_ms": 250.0})

    response = client.get("/api/voice/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["turns"] == 1
    assert body["metrics"]["e2e_ms"]["p50"] == 250.0


def test_vad_route_reports_the_segments(client):
    payload = encode_wav(clip(quiet(500), tone(400), quiet(500)), 16000)

    response = client.post(
        "/api/voice/vad",
        files={"file": ("clip.wav", payload, "audio/wav")},
        data={"aggressiveness": "2"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["has_speech"] is True
    assert body["backend"] == "energy"
    assert body["trimmed_ms"] < body["duration_ms"]
    assert len(body["segments"]) == 1


def test_vad_route_rejects_compressed_audio(client):
    response = client.post(
        "/api/voice/vad",
        files={"file": ("clip.webm", b"webm-bytes", "audio/webm")},
    )

    assert response.status_code == 422


def test_client_latency_report_is_stored(client, store):
    response = client.post(
        "/api/voice/sessions/s-1/latency",
        json={"message_id": "m-1", "tts_ttfa_ms": 180.0, "e2e_ms": 900.0},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["recorded"] is True
    assert body["report"]["source"] == "client"
    assert store.summarize()["metrics"]["tts_ttfa_ms"]["count"] == 1


# ---------------------------------------------------------------------------
# HTTP: OpenAI compatible adapter
# ---------------------------------------------------------------------------


class FakeStt:
    def info(self):
        return {"available": True, "provider": "fake", "model": "fake-whisper"}

    def transcribe(self, content, filename=None, content_type=None, language=None):
        return {"text": "hola desde el audio", "language": language or "es"}


class FakeSynthesizer:
    def info(self):
        return {
            "available": True,
            "providers": [{"name": "fake", "available": True, "model": "fake-tts"}],
        }

    def synthesize(self, **kwargs):
        return {
            "content": b"ID3fake",
            "mime": "audio/mpeg",
            "provider": "fake",
            "model": "fake-tts",
        }


@pytest.fixture
def openai_client(store):
    app = FastAPI()
    app.include_router(voice_openai.router, prefix="/api")
    app.dependency_overrides[voice_api.get_latency_store] = lambda: store
    app.dependency_overrides[voice_openai.get_speech_to_text] = lambda: FakeStt()
    app.dependency_overrides[voice_openai.get_synthesizer] = (
        lambda: FakeSynthesizer()
    )
    return TestClient(app)


def test_openai_transcriptions_returns_the_text(openai_client):
    response = openai_client.post(
        "/api/v1/audio/transcriptions",
        files={"file": ("clip.wav", encode_wav(tone(300), 16000), "audio/wav")},
        data={"model": "whisper-1", "language": "es", "response_format": "json"},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "hola desde el audio"


def test_openai_transcriptions_supports_plain_text(openai_client):
    response = openai_client.post(
        "/api/v1/audio/transcriptions",
        files={"file": ("clip.wav", encode_wav(tone(200), 16000), "audio/wav")},
        data={"response_format": "text"},
    )

    assert response.status_code == 200
    assert response.text == "hola desde el audio"


def test_openai_speech_streams_audio(openai_client):
    response = openai_client.post(
        "/api/v1/audio/speech",
        json={"model": "tts-1", "input": "Hola", "voice": "alloy"},
    )

    assert response.status_code == 200
    assert response.content == b"ID3fake"
    assert response.headers["content-type"].startswith("audio/")
    assert response.headers["x-voice-provider"] == "fake"


def test_openai_speech_reports_a_missing_provider(openai_client):
    from codx.junior.voice.speech import SpeechUnavailable

    def broken(**kwargs):
        raise SpeechUnavailable("synthesis", "no provider configured")

    openai_client.app.dependency_overrides[voice_openai.get_synthesizer] = (
        lambda: type("Broken", (), {"info": lambda self: {}, "synthesize": staticmethod(broken)})()
    )

    response = openai_client.post("/api/v1/audio/speech", json={"input": "Hola"})

    assert response.status_code == 503
    assert response.json()["detail"]["error"]["code"] == "synthesis"


def test_openai_models_lists_the_configured_backends(openai_client):
    response = openai_client.get("/api/v1/audio/models")

    assert response.status_code == 200
    ids = {model["id"] for model in response.json()["data"]}
    assert "fake-whisper" in ids
    assert "fake-tts" in ids


def test_openai_models_reports_whether_a_key_is_required(openai_client, monkeypatch):
    monkeypatch.delenv(voice_openai.VOICE_API_KEY_ENV, raising=False)
    assert openai_client.get("/api/v1/audio/models").json()["auth"]["mode"] == "open"

    monkeypatch.setenv(voice_openai.VOICE_API_KEY_ENV, "test-speech-key")
    body = openai_client.get("/api/v1/audio/models").json()
    assert body["auth"]["mode"] == "api_key"


def test_openai_speech_requires_the_configured_api_key(openai_client, monkeypatch):
    monkeypatch.setenv(voice_openai.VOICE_API_KEY_ENV, "test-speech-key")

    response = openai_client.post("/api/v1/audio/speech", json={"input": "Hola"})

    assert response.status_code == 401
    error = response.json()["detail"]["error"]
    assert error["code"] == "invalid_api_key"
    assert "Authorization: Bearer" in error["message"]


def test_openai_speech_accepts_the_configured_api_key(openai_client, monkeypatch):
    monkeypatch.setenv(voice_openai.VOICE_API_KEY_ENV, "test-speech-key")

    response = openai_client.post(
        "/api/v1/audio/speech",
        json={"input": "Hola"},
        headers={"authorization": "Bearer test-speech-key"},
    )

    assert response.status_code == 200
    assert response.content == b"ID3fake"


def test_openai_transcriptions_accepts_the_api_key_header(openai_client, monkeypatch):
    monkeypatch.setenv(voice_openai.VOICE_API_KEY_ENV, "test-speech-key")

    response = openai_client.post(
        "/api/v1/audio/transcriptions",
        headers={"x-api-key": "test-speech-key"},
        files={"file": ("clip.wav", encode_wav(tone(200), 16000), "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "hola desde el audio"


def test_openai_speech_rejects_a_wrong_api_key(openai_client, monkeypatch):
    monkeypatch.setenv(voice_openai.VOICE_API_KEY_ENV, "test-speech-key")

    response = openai_client.post(
        "/api/v1/audio/speech",
        json={"input": "Hola"},
        headers={"authorization": "Bearer not-the-key"},
    )

    assert response.status_code == 401


def test_openai_speech_rejects_an_unknown_personal_access_token(openai_client):
    response = openai_client.post(
        "/api/v1/audio/speech",
        json={"input": "Hola"},
        headers={"authorization": "Bearer cxj_pat_this_token_does_not_exist"},
    )

    assert response.status_code == 401
    body = response.json()["detail"]["error"]
    assert body["code"] in {"invalid_credentials", "missing_credentials"}
