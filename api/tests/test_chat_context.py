"""
Tests for the per-chat CONTEXT policy (settings assistant).

The settings screen opens a chat that must NOT be able to touch the machine:
it can read the configuration and leave an approval-gated proposal, nothing
else. The restriction is enforced server-side from ``chat.meta_data['context']``
so it does not depend on the profile (editable data) nor on the client.
"""

import json
import os

from codx.junior.db import Chat
from codx.junior.chat.chat_context import (
    SETTINGS_CONTEXT,
    SETTINGS_PROFILE,
    SETTINGS_CONTEXT_TOOLS,
    apply_context_tools,
    chat_context,
    context_profile_name,
    context_system_content,
    context_tool_allowlist,
    normalize_chat_context,
)

PROFILES_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "codx",
    "junior",
    "profiles",
)
SETTINGS_PROFILE_PATH = os.path.join(
    PROFILES_DIR, SETTINGS_PROFILE, f"{SETTINGS_PROFILE}.profile"
)

#: Read-only public web lookups a settings chat may use.
WEB_TOOLS = ["fetch_webpage", "web_search"]

#: Tools a settings chat must never receive.
DANGEROUS_TOOLS = [
    "run_command",
    "project_write_file",
    "project_manager",
    "repository_commit",
    "restore_changes",
    "delegate",
    "start_computer",
    "security_audit",
]


def settings_chat(**kwargs):
    return Chat(
        profiles=kwargs.pop("profiles", ["codx-junior"]),
        meta_data={"context": SETTINGS_CONTEXT},
        **kwargs,
    )


# ── The profile ships restricted ────────────────────────────────────────────
def test_settings_profile_grants_only_the_settings_tools():
    with open(SETTINGS_PROFILE_PATH) as file:
        profile = json.load(file)

    assert profile["name"] == SETTINGS_PROFILE
    assert set(profile["tools"]) == set(SETTINGS_CONTEXT_TOOLS)
    for tool in DANGEROUS_TOOLS:
        assert tool not in profile["tools"]

    # Every granted tool must exist in the registry, otherwise the profile
    # would grant nothing at all.
    from codx.junior.tools import TOOLS

    registered = {tool["tool_json"]["function"]["name"] for tool in TOOLS}
    assert set(profile["tools"]) <= registered


def test_settings_profile_has_its_instructions():
    content_path = SETTINGS_PROFILE_PATH.replace(".profile", ".md")
    assert os.path.isfile(content_path)
    with open(content_path) as file:
        content = file.read()
    assert "settings_read" in content
    assert "settings_propose" in content
    assert "Apply" in content


# ── The chat is bound to the restricted profile ─────────────────────────────
def test_chat_model_forces_the_context_profile():
    chat = settings_chat()
    assert chat_context(chat) == SETTINGS_CONTEXT
    assert chat.profiles == [SETTINGS_PROFILE]
    assert context_profile_name(chat) == SETTINGS_PROFILE

    # Idempotent: normalizing twice changes nothing.
    assert normalize_chat_context(chat).profiles == [SETTINGS_PROFILE]


def test_chat_without_context_keeps_its_profiles():
    chat = Chat(profiles=["codx-junior"])
    assert chat_context(chat) == ""
    assert chat.profiles == ["codx-junior"]
    assert context_profile_name(chat) is None


def test_chat_with_meta_data_but_no_context_is_unrestricted():
    chat = Chat(profiles=["codx-junior"], meta_data={"browser": {"id": "x"}})
    assert chat_context(chat) == ""
    assert chat.profiles == ["codx-junior"]


def test_context_helpers_tolerate_a_malformed_meta_data():
    class _Stub:
        meta_data = "not-a-dict"
        profiles = ["codx-junior"]

    assert chat_context(_Stub()) == ""
    assert context_tool_allowlist(_Stub()) is None


# ── The tool gate ───────────────────────────────────────────────────────────
def test_allowlist_keeps_settings_tools_and_profile_knowledge():
    allowed = context_tool_allowlist(settings_chat())
    assert {"settings_read", "settings_propose"} <= allowed
    assert "profile_knowledge_search" in allowed


def test_all_tools_marker_cannot_smuggle_a_dangerous_tool():
    chat = settings_chat()
    kept = apply_context_tools(chat, ["*"])
    assert "settings_read" in kept
    assert "settings_propose" in kept
    for tool in DANGEROUS_TOOLS:
        assert tool not in kept


def test_each_dangerous_tool_is_dropped():
    chat = settings_chat()
    kept = apply_context_tools(chat, DANGEROUS_TOOLS + ["settings_read"])
    assert kept == ["settings_read"]


def test_no_context_means_no_restriction():
    chat = Chat(profiles=[], meta_data={"context": "kanban"})
    assert context_tool_allowlist(chat) is None
    assert apply_context_tools(chat, DANGEROUS_TOOLS) == DANGEROUS_TOOLS
    assert context_system_content(chat) == ""


def test_system_content_explains_the_restriction():
    content = context_system_content(settings_chat())
    assert "settings_read" in content
    assert "settings_propose" in content
    assert "RESTRICTED" in content


# ── The read-only web lookups stay available ─────────────────────────
def test_web_lookup_tools_are_allowed_in_a_settings_chat():
    allowed = context_tool_allowlist(settings_chat())
    assert set(WEB_TOOLS) <= allowed

    kept = apply_context_tools(
        settings_chat(), ["settings_read", *WEB_TOOLS, "run_command"]
    )
    assert kept == ["settings_read", *WEB_TOOLS]


def test_system_content_mentions_the_web_lookups():
    content = context_system_content(settings_chat())
    for tool in WEB_TOOLS:
        assert tool in content
    assert "public web" in content.lower()


def test_dropping_a_tool_is_logged_so_the_profile_author_sees_why(caplog):
    with caplog.at_level("INFO"):
        kept = apply_context_tools(settings_chat(), ["settings_read", "run_command"])

    assert kept == ["settings_read"]
    assert "run_command" in caplog.text
