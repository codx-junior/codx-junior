"""
Engine-level tests of the QUICK chat mode of ``codx.junior.chat.chat_engine``.

The tier itself (rounds, clock, clamping) is covered by
``tests/test_quick_chat_mode.py``; this file proves the WIRING in the engine:

* ``mode="quick"`` resolves to ``is_quick`` and is not a refine turn,
* the turn declares the ``quick`` effort tier to the agent,
* knowledge/RAG is skipped for a quick turn,
* the prompt states the real budget before the model plans.

Run with::

    cd api && .venv/bin/python -m pytest tests/test_chat_engine_quick_mode.py -q
"""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from codx.junior.ai.smol.constants import (
    QUICK_MAX_TOOL_CALLS,
    QUICK_MAX_TOOL_ROUNDS,
    QUICK_WALL_CLOCK_SECONDS,
)
from codx.junior.chat import chat_engine
from codx.junior.chat.chat_engine import (
    CHAT_MODE_QUICK,
    ChatEngine,
    quick_effort_budget,
    quick_system_section,
)


def make_engine() -> ChatEngine:
    """A ChatEngine with no settings, knowledge, analytics or network."""
    engine = ChatEngine.__new__(ChatEngine)
    engine.event_manager = Mock()
    return engine


def mode_flags(mode, chat_mode=None):
    return make_engine()._resolve_chat_mode_flags(
        chat=SimpleNamespace(mode=mode),
        chat_mode=chat_mode,
        task_item=None,
    )


def test_quick_mode_is_resolved_and_is_not_a_refine_turn():
    resolved = mode_flags(CHAT_MODE_QUICK)

    assert resolved["chat_mode"] == "quick"
    assert resolved["is_quick"] is True
    assert resolved["is_refine"] is False


def test_a_quick_turn_declares_the_quick_effort_tier():
    """The engine names the tier; the agent owns the numbers."""
    engine = make_engine()
    headers = engine._build_ai_headers(
        chat=SimpleNamespace(id="chat-1", mode=CHAT_MODE_QUICK),
        chat_mode=CHAT_MODE_QUICK,
        is_vibe=False,
        query_mentions=SimpleNamespace(profiles=[], projects=[]),
        chat_tools=[],
        chat_profile_names=[],
        chat_effort={**quick_effort_budget()},
    )

    assert json.loads(headers["effort"]) == {"name": "quick"}


def test_quick_turns_skip_the_knowledge_search():
    engine = make_engine()

    disabled = engine._evaluate_knowledge_flags(
        chat=SimpleNamespace(id="chat-1", mode=CHAT_MODE_QUICK),
        disable_knowledge=False,
        search_projects=[SimpleNamespace(codx_path="/tmp/p")],
        user_message=SimpleNamespace(disable_knowledge=False),
        quick=True,
    )

    assert disabled is True
    messages = [
        call.kwargs.get("message")
        for call in engine.event_manager.chat_event.call_args_list
    ]
    assert any("quick mode" in (message or "") for message in messages)


def test_a_normal_turn_keeps_the_knowledge_search():
    engine = make_engine()

    disabled = engine._evaluate_knowledge_flags(
        chat=SimpleNamespace(id="chat-1", mode="chat"),
        disable_knowledge=False,
        search_projects=[SimpleNamespace(codx_path="/tmp/p")],
        user_message=SimpleNamespace(disable_knowledge=False),
        quick=False,
    )

    assert disabled is False


def test_the_turn_declares_the_quick_tier_only_when_the_flag_is_set():
    """The effort payload names QUICK only for a quick turn."""
    engine = make_engine()

    assert engine._apply_quick_effort(chat_effort={}, is_quick=True) == {
        "name": "quick"
    }
    assert engine._apply_quick_effort(
        chat_effort={"name": "agile"}, is_quick=False
    ) == {"name": "agile"}
    # Profile effort values are kept: they tune the quick tier on top.
    tuned = engine._apply_quick_effort(
        chat_effort={"reasoning_effort": "high"}, is_quick=True
    )
    assert tuned == {"reasoning_effort": "high", "name": "quick"}


def test_a_quick_chat_declares_the_tier_on_the_ai_headers():
    """The whole chain: resolved mode -> effort payload -> AI request header."""
    engine = make_engine()
    flags = engine._resolve_chat_mode_flags(
        chat=SimpleNamespace(mode=CHAT_MODE_QUICK),
        chat_mode=None,
        task_item=None,
    )
    effort = engine._apply_quick_effort(
        chat_effort={}, is_quick=flags["is_quick"]
    )
    headers = engine._build_ai_headers(
        chat=SimpleNamespace(id="chat-1", mode=CHAT_MODE_QUICK),
        chat_mode=flags["chat_mode"],
        is_vibe=flags["is_vibe"],
        query_mentions=SimpleNamespace(profiles=[], projects=[]),
        chat_tools=[],
        chat_profile_names=[],
        chat_effort=effort,
    )

    assert json.loads(headers["effort"]) == {"name": "quick"}


def test_the_turn_wires_is_quick_from_the_resolved_mode():
    """
    Regression guard for the wiring of the flag inside the turn.

    The flag used to be re-assigned to a literal ``False`` inside the turn, which
    silently disabled the whole mode (no RAG skip, no prompt budget, no effort
    header) while every unit below stayed green.
    """
    source = Path(chat_engine.__file__).read_text(encoding="utf-8")

    assert 'is_quick: bool = mode_flags["is_quick"]' in source
    # No literal assignment may live in the turn: the flag comes from the
    # resolved mode flags, and a hardcoded value silently disables the mode.
    assert not [
        line for line in source.splitlines()
        if re.match(r"^\s*is_quick\s*(:\s*bool\s*)?=\s*(True|False)\s*$", line)
    ]
    assert "TODO: is_quick" not in source


def test_the_prompt_states_the_real_quick_budget():
    section = quick_system_section()

    assert "QUICK MODE" in section
    assert str(QUICK_MAX_TOOL_CALLS) in section
    assert str(QUICK_MAX_TOOL_ROUNDS) in section
    assert f"{QUICK_WALL_CLOCK_SECONDS:.0f}s" in section
