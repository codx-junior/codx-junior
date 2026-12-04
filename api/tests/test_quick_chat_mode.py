"""
Tests for the QUICK chat mode (``mode="quick"``).

QUICK exists because a request that needs one file took minutes: the turn ran
the full harness loop (RAG search, a plan, 24 tool calls, a post-turn summary
call). Quick mode is a bounded, answer-first turn:

* the effort TIER is ``quick`` (``codx.junior.ai.smol.effort.quick_policy``):
  few rounds, few tool calls, no course correction and an ENFORCED clock;
* the engine stops pre-loading knowledge (no RAG) and skips the post-turn
  summary model call;
* the system prompt states the budget before the model plans.

Nothing here calls a model, the database or the network: the engine is built
with ``ChatEngine.__new__`` exactly like ``tests/test_model_fallback.py``.

Run with::

    cd api && .venv/bin/python -m pytest tests/test_quick_chat_mode.py -q
"""

from types import SimpleNamespace

from codx.junior.ai.smol.constants import (
    QUICK_MAX_ITERATIONS,
    QUICK_MAX_TOOL_CALLS,
    QUICK_MAX_TOOL_ROUNDS,
    QUICK_TARGET_SECONDS,
    QUICK_WALL_CLOCK_SECONDS,
)
from codx.junior.ai.smol.effort import (
    QUICK_NAME,
    QUICK_VALIDATION,
    effort_for,
    quick_policy,
)
from codx.junior.chat.chat_engine import (
    CHAT_MODE_QUICK,
    ChatEngine,
    quick_effort_budget,
    quick_system_section,
)


def make_engine() -> ChatEngine:
    """Build a ChatEngine without settings, knowledge, analytics or tools."""
    return ChatEngine.__new__(ChatEngine)


def flags(mode, task_item=None, chat_mode=None):
    return make_engine()._resolve_chat_mode_flags(
        chat=SimpleNamespace(mode=mode),
        chat_mode=chat_mode,
        task_item=task_item,
    )


# ── The chat mode is recognised and does NOT behave like a task ──────────────
def test_quick_mode_flag_is_resolved():
    resolved = flags(CHAT_MODE_QUICK)

    assert resolved["chat_mode"] == "quick"
    assert resolved["is_quick"] is True
    # A quick chat is NOT a document/task turn: no refine prompt, no archive.
    assert resolved["is_refine"] is False
    assert resolved["is_vibe"] is False


def test_quick_mode_can_be_selected_per_turn():
    resolved = flags("chat", chat_mode=CHAT_MODE_QUICK)

    assert resolved["is_quick"] is True
    assert resolved["chat_mode"] == "quick"


def test_other_modes_are_not_quick():
    assert flags("chat")["is_quick"] is False
    assert flags("task")["is_quick"] is False
    assert flags("vibe")["is_quick"] is False


# ── The turn declares the quick TIER to the agent ────────────────────────────
def test_quick_turn_declares_the_quick_tier():
    assert quick_effort_budget() == {"name": "quick"}
    # The agent takes the name out of the payload and resolves that tier.
    assert effort_for(["codx-junior"], effort_name=quick_effort_budget()["name"]).name == QUICK_NAME


# ── The effort tier is bounded and its clock is ENFORCED ────────────────────
def test_quick_policy_is_the_tightest_tier():
    policy = quick_policy()
    agile = effort_for(["codx-junior"])
    maxi = effort_for(["codx-junior-max"])

    assert policy.name == QUICK_NAME
    assert policy.validation == QUICK_VALIDATION
    assert policy.max_iterations == QUICK_MAX_ITERATIONS
    assert policy.max_tool_calls == QUICK_MAX_TOOL_CALLS
    assert policy.max_tool_rounds == QUICK_MAX_TOOL_ROUNDS
    assert policy.max_iterations < agile.max_iterations
    assert policy.max_tool_calls < agile.max_tool_calls
    assert policy.wall_clock_seconds < agile.wall_clock_seconds < maxi.wall_clock_seconds


def test_quick_policy_never_renews_its_budget():
    """No course correction: a renewed budget is what made turns take minutes."""
    policy = quick_policy()

    assert policy.continuations == 0
    assert policy.continue_on_tool_limit is False


def test_quick_policy_clock_is_enforced_and_fast():
    policy = quick_policy()

    assert policy.enforces_wall_clock is True
    assert policy.has_deadline is True
    assert policy.wall_clock_seconds == QUICK_WALL_CLOCK_SECONDS
    assert policy.target_seconds == QUICK_TARGET_SECONDS
    assert QUICK_WALL_CLOCK_SECONDS <= 120.0


def test_quick_policy_lowers_the_reasoning_effort():
    assert quick_policy().reasoning_effort == "low"
    assert effort_for(["codx-junior"], effort_name=QUICK_NAME).reasoning_effort == "low"


def test_profile_effort_cannot_reopen_the_quick_budget():
    """A profile may tune quick, never turn it back into a long investigation."""
    policy = quick_policy(
        {
            "max_iterations": 200,
            "max_tool_calls": 50,
            "max_tool_rounds": 500,
            "wall_clock_seconds": 3600,
            "continue_on_tool_limit": True,
            "continuations": 9,
        }
    )

    assert policy.max_iterations == QUICK_MAX_ITERATIONS
    assert policy.max_tool_calls == QUICK_MAX_TOOL_CALLS
    assert policy.max_tool_rounds == QUICK_MAX_TOOL_ROUNDS
    assert policy.wall_clock_seconds == QUICK_WALL_CLOCK_SECONDS
    assert policy.continuations == 0
    assert policy.continue_on_tool_limit is False
    assert policy.enforces_wall_clock is True


def test_profile_effort_can_still_tighten_quick():
    policy = quick_policy({"max_tool_calls": 1, "wall_clock_seconds": 30})

    assert policy.max_tool_calls == 1
    assert policy.wall_clock_seconds == 30


# ── The prompt states the real budget ───────────────────────────────────────
def test_quick_system_section_quotes_the_real_budget():
    section = quick_system_section()

    assert "QUICK MODE" in section
    assert str(QUICK_MAX_TOOL_CALLS) in section
    assert str(QUICK_MAX_TOOL_ROUNDS) in section
    assert f"{QUICK_WALL_CLOCK_SECONDS:.0f}s" in section
    # The delivery-report loop of the task/harness contract is explicitly off.
    assert "delivery report" in section.lower()
