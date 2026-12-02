"""Turn latency suite.

The cases live next to the rest of the voice-agent upgrade work; this module
maps them to ``codx/junior/voice/latency.py`` for the change-to-test gate.
"""

from tests.voice.test_voice_agent_upgrade import (  # noqa: F401
    test_capabilities_announce_the_new_mechanisms,
    test_client_latency_report_is_stored,
    test_has_sentence_detects_the_first_speakable_sentence,
    test_latency_store_aggregates_the_last_turns,
    test_latency_store_survives_a_corrupt_line,
    test_metrics_route_returns_the_aggregate,
    test_turn_timer_keeps_the_first_mark_of_each_stage,
    test_turn_timer_reports_stage_milliseconds,
)
