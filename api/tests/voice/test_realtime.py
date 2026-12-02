"""Protocol engine suite (``codx/junior/voice/realtime.py``).

The cases live in ``test_voice_realtime.py`` next to the router suite; this
module maps them to the engine file for the change-to-test gate.
"""

from tests.voice.test_voice_realtime import (  # noqa: F401
    test_audio_delta_passes_compressed_audio_through,
    test_audio_delta_turns_wav_into_pcm16,
    test_barge_in_cancels_the_answer_and_marks_it_interrupted,
    test_capabilities_describe_the_protocol,
    test_decode_audio_base64_tolerates_missing_padding,
    test_split_sentences_groups_and_bounds_the_chunks,
    test_streaming_vad_finds_the_turn_boundaries,
    test_streaming_vad_keeps_a_quiet_room_quiet,
    test_text_chunks_are_word_aligned,
    test_ticket_is_single_use_and_needs_a_project,
)
