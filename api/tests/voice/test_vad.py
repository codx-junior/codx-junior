"""Server VAD suite.

The cases live next to the rest of the voice-agent upgrade work; this module
maps them to ``codx/junior/voice/vad.py`` for the change-to-test gate.
"""

from tests.voice.test_voice_agent_upgrade import (  # noqa: F401
    test_decode_audio_reads_wav_and_raw_pcm,
    test_decode_audio_rejects_compressed_and_broken_payloads,
    test_server_vad_is_on_by_default_and_has_a_kill_switch,
    test_vad_keeps_a_short_utterance_that_would_fail_a_naive_gate,
    test_vad_reports_no_speech_for_a_silent_clip,
    test_vad_route_rejects_compressed_audio,
    test_vad_route_reports_the_segments,
    test_vad_separates_the_utterance_from_the_silence,
    test_vad_trim_removes_the_dead_air,
)
