"""Shared fixtures of the voice test suite.

The voice-agent upgrade cases are imported by the per-module suites
(``test_vad.py``, ``test_latency.py``, ``test_voice_openai.py``), so the
fixtures they use have to live in the package, not inside one module.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior.api import voice as voice_api
from codx.junior.api import voice_openai
from codx.junior.voice.latency import VoiceLatencyStore


class FakeStt:
    """Stand-in transcription backend (no whisper, no download)."""

    def info(self):
        return {"available": True, "provider": "fake", "model": "fake-whisper"}

    def transcribe(self, content, filename=None, content_type=None, language=None):
        return {"text": "hola desde el audio", "language": language or "es"}


class FakeSynthesizer:
    """Stand-in synthesis provider."""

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
def store(tmp_path):
    """A latency log isolated per test."""
    return VoiceLatencyStore(tmp_path / "latency.jsonl")


@pytest.fixture
def client(store):
    """The voice router mounted on a bare app, with the latency store faked."""
    app = FastAPI()
    app.include_router(voice_api.router, prefix="/api")
    app.include_router(voice_openai.router, prefix="/api")
    app.dependency_overrides[voice_api.get_latency_store] = lambda: store
    return TestClient(app)


@pytest.fixture
def openai_client(store):
    """The OpenAI compatible adapter with fake speech backends."""
    app = FastAPI()
    app.include_router(voice_openai.router, prefix="/api")
    app.dependency_overrides[voice_api.get_latency_store] = lambda: store
    app.dependency_overrides[voice_openai.get_speech_to_text] = lambda: FakeStt()
    app.dependency_overrides[voice_openai.get_synthesizer] = (
        lambda: FakeSynthesizer()
    )
    return TestClient(app)
