"""OpenAI compatible speech adapter suite.

The cases live next to the rest of the voice-agent upgrade work; this module
maps them to ``codx/junior/api/voice_openai.py`` for the change-to-test gate.
"""

from tests.voice.test_voice_agent_upgrade import (  # noqa: F401
    test_openai_models_lists_the_configured_backends,
    test_openai_speech_reports_a_missing_provider,
    test_openai_speech_streams_audio,
    test_openai_transcriptions_returns_the_text,
    test_openai_transcriptions_supports_plain_text,
)
