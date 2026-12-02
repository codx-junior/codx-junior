"""OpenAI compatible speech adapter suite.

The cases live next to the rest of the voice-agent upgrade work; this module
maps them to ``codx/junior/api/voice_openai.py`` for the change-to-test gate.
"""

from tests.voice.test_voice_agent_upgrade import (  # noqa: F401
    test_openai_models_lists_the_configured_backends,
    test_openai_models_reports_whether_a_key_is_required,
    test_openai_speech_accepts_the_configured_api_key,
    test_openai_speech_rejects_a_wrong_api_key,
    test_openai_speech_rejects_an_unknown_personal_access_token,
    test_openai_speech_reports_a_missing_provider,
    test_openai_speech_requires_the_configured_api_key,
    test_openai_speech_streams_audio,
    test_openai_transcriptions_accepts_the_api_key_header,
    test_openai_transcriptions_returns_the_text,
    test_openai_transcriptions_supports_plain_text,
)
