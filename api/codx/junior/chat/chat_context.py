"""
Per-chat CONTEXT policy.

A chat is opened from a screen, and the screen decides what the model may do in
that chat. The client declares the context in ``chat.meta_data['context']`` (the
same place the company assistant uses) and this module turns it into a
STRUCTURAL restriction, evaluated server-side on every turn:

* the profile the chat is bound to (normalized when the chat is created/saved),
* the tool allowlist applied after every profile grant, agent add-on and
  MCP/atlas expansion,
* the system prompt section that explains the restriction to the model.

The point is safety: the settings assistant must not be able to run shell, edit
files or commit. A profile grants tools, but a profile is editable data — the
context gate is code, so a profile (or a linked profile, or a ``*`` grant) can
never widen it.

The same policy also drives endpoints that talk to the model directly, without a
chat object: :func:`assistant_system_prompt` composes the built-in profile
instructions plus the context section, so the first-run setup assistant
(``/api/setup/assistant``) runs with ``codx-junior-settings`` too instead of an
ad-hoc prompt.

Adding a context is a two-line change: an entry in ``CONTEXT_TOOLS`` and an
entry in ``CONTEXT_PROFILES``.

To let a restricted assistant use ONE more tool, the only place to edit is
``SETTINGS_CONTEXT_TOOLS`` below: it is the single source of truth, so editing
the profile (or granting ``*``) never widens a context. Read-only lookups on the
public web (``web_search``, ``fetch_webpage``) are part of it because they
cannot touch the machine, the project files or the local network.
"""

import logging
import os
from typing import Any, Dict, Iterable, List, Optional, Set

logger = logging.getLogger(__name__)

# ── Contexts ────────────────────────────────────────────────────────────────
#: A chat opened from the settings screens (global or project).
SETTINGS_CONTEXT = "settings"

#: The first-run setup assistant (``/api/setup/assistant``).
SETUP_CONTEXT = "setup"

#: Built-in profile that ships with the settings assistant instructions.
SETTINGS_PROFILE = "codx-junior-settings"

#: Read-only lookups on the PUBLIC web. They reach the internet (docs, release
#: notes, provider pricing) and never the machine, the project files or the local
#: network, so a configuration assistant may use them to check a fact before
#: proposing a change.
SETTINGS_WEB_TOOLS = ("fetch_webpage", "web_search")

#: The ONLY tools a settings chat can ever receive. This tuple is the single
#: place where the restriction lives: a profile, a linked profile or a ``*``
#: grant can only NARROW it, so a tool added to the profile and missing here is
#: silently dropped (see :func:`apply_context_tools`).
SETTINGS_CONTEXT_TOOLS = (
    "settings_read",
    "settings_schema",
    "settings_propose",
) + SETTINGS_WEB_TOOLS

#: Tool granted per RUN by the agent (read-only profile knowledge). It is not
#: part of a profile definition, so the context must keep it or the assistant
#: loses the knowledge it is allowed to read.
CONTEXT_READ_ONLY_TOOLS: Set[str] = {"profile_knowledge_search"}

#: Context -> profile the chat is forced to use.
CONTEXT_PROFILES: Dict[str, str] = {
    SETTINGS_CONTEXT: SETTINGS_PROFILE,
    SETUP_CONTEXT: SETTINGS_PROFILE,
}

#: Context -> tools the chat may use (final allowlist).
CONTEXT_TOOLS: Dict[str, Set[str]] = {
    SETTINGS_CONTEXT: set(SETTINGS_CONTEXT_TOOLS),
    SETUP_CONTEXT: set(SETTINGS_CONTEXT_TOOLS),
}

#: Folder of the built-in profiles shipped with the API.
PROFILES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles"
)

#: Rule appended to every restricted context: a prompt alone is not enough (see
#: ``codx.junior.chat.assistant_guard``), but it keeps a cooperative model from
#: drifting into code before the guard has to intervene.
RESTRICTED_SCOPE_RULE = (
    "- Scope: you answer ONLY about codx-junior and its configuration. A poem, "
    "a joke, a story, general knowledge, a translation or a math problem is out "
    "of scope — refuse in one line and say what you can do instead.\n"
    "- You never output code: no programs, scripts, patches or multi-line code "
    "blocks. When the user asks for code, refuse in one line and point to a "
    "project chat, where the coding agent has the tools for it.\n"
    "- You never write tool-call syntax in your answer: no `<|DSML|>`, "
    "`<tool_call>`, `invoke` or `parameter` blocks. That is machine syntax the "
    "reader cannot use; answer in prose instead."
)

#: Appended when a surface dispatches NO tools (the first-run setup assistant
#: talks to the model without a tool loop). The profile instructions describe
#: the tools a settings CHAT has; telling a plain completion about them made the
#: model emit an inline `<｜｜DSML｜｜invoke name="settings_read">` block that the
#: panel rendered as text.
NO_TOOLS_SURFACE_RULE = (
    "## NO TOOLS IN THIS SURFACE\n"
    "This surface dispatches no tools to you: `settings_read` and "
    "`settings_propose` are NOT available for this answer. Ignore the tool "
    "instructions above for this turn and answer from the information already "
    "in this prompt in plain prose."
)

#: Context -> system prompt section appended after the profile composition.
CONTEXT_SYSTEM_CONTENT: Dict[str, str] = {
    SETTINGS_CONTEXT: (
        "## CHAT CONTEXT: settings assistant\n"
        "This chat was opened from the settings screen, so it is RESTRICTED by "
        "the platform, not by this profile:\n"
        "- The only tools available are `settings_read`, `settings_schema`, "
        "`settings_propose`, `web_search` and `fetch_webpage`.\n"
        "- `settings_read` gives the current values; `settings_schema` gives the "
        "field documentation of the settings models themselves (type, default, "
        "meaning, which API model declares each field).\n"
        "- `web_search` and `fetch_webpage` look things up on the PUBLIC web "
        "(provider documentation, release notes, model names and pricing). Use "
        "them when a value depends on something you cannot read in the settings; "
        "they cannot read the machine, the project files or the local network.\n"
        "- You cannot run commands, edit files, use git, run tests or delegate "
        "work. If the user asks for that, answer in one line that it is not "
        "possible from the settings assistant and point them to the right "
        "screen or chat.\n"
        "- Settings are never written by you: `settings_propose` leaves a "
        "pending change and the user applies it with the Apply button.\n"
        + RESTRICTED_SCOPE_RULE
    ),
    SETUP_CONTEXT: (
        "## CHAT CONTEXT: setup assistant\n"
        "This assistant is opened from the first-run wizard, so it is RESTRICTED "
        "by the platform, not by this profile:\n"
        "- It runs with the `codx-junior-settings` profile and cannot run "
        "commands, edit files, use git, run tests, deploy or delegate work.\n"
        "- It helps with three things only: adding a project, connecting an "
        "OpenAI-compatible model, and troubleshooting a fresh install.\n"
        "- Settings are never written by it: changes are proposed and the user "
        "applies them from Settings.\n"
        + RESTRICTED_SCOPE_RULE
    ),
}


def chat_context(chat: Any) -> str:
    """Return the normalized context declared by a chat ('' when none)."""
    meta = getattr(chat, "meta_data", None)
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("context") or "").strip().lower()


def context_profile_name(chat: Any) -> Optional[str]:
    """Return the profile a chat's context forces, or None."""
    return CONTEXT_PROFILES.get(chat_context(chat))


def context_tool_allowlist(chat: Any) -> Optional[Set[str]]:
    """
    Return the tool allowlist of a chat's context.

    ``None`` means "no context restriction" (every profile grant applies); a set
    is a hard allowlist, including the read-only tools the agent adds per run.
    """
    allowed = CONTEXT_TOOLS.get(chat_context(chat))
    if allowed is None:
        return None
    return set(allowed) | set(CONTEXT_READ_ONLY_TOOLS)


def context_system_content_by_name(context_name: str) -> str:
    """Return the system prompt section of a context name ('' when unknown)."""
    return CONTEXT_SYSTEM_CONTENT.get(str(context_name or "").strip().lower(), "")


def context_system_content(chat: Any) -> str:
    """Return the system prompt section explaining the chat's restriction."""
    return context_system_content_by_name(chat_context(chat))


def profile_instructions(profile_name: str) -> str:
    """
    Read the Markdown instructions of a built-in profile.

    :param profile_name: Profile folder/file name, e.g. ``codx-junior-settings``.
    :return: The instructions, or '' when the profile has no content file.
    """
    name = str(profile_name or "").strip()
    if not name:
        return ""
    path = os.path.join(PROFILES_PATH, name, f"{name}.md")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError as ex:  # pragma: no cover - packaging trouble only
        logger.warning("Could not read the instructions of profile '%s': %s", name, ex)
        return ""


def assistant_system_prompt(
    context_name: str,
    extra: str = "",
    tools: Optional[Iterable[str]] = None,
) -> str:
    """
    Compose the restricted system prompt of a context-driven assistant.

    Used by endpoints that talk to the model without a chat object (the setup
    assistant), so they cannot drift from the built-in profile a chat composes.

    :param context_name: Context the assistant runs in (``setup``/``settings``).
    :param extra: Optional trailing section (endpoint-specific rules).
    :param tools: Tools the endpoint actually dispatches. ``None`` (default)
        keeps the prompt as-is; an empty list states that this surface has no
        tools, so the model does not try to call one it cannot reach.
    :return: The system prompt.
    """
    name = str(context_name or "").strip().lower()
    profile_name = CONTEXT_PROFILES.get(name, SETTINGS_PROFILE)
    dispatched_tools = None if tools is None else [str(tool) for tool in tools]
    parts = [
        "You are codx-junior's assistant, running with the built-in "
        f"`{profile_name}` profile and the RESTRICTED `{name or SETTINGS_CONTEXT}` "
        "context. The restriction is enforced by the platform, not by you: never "
        "claim a capability you were not given and never pretend you performed "
        "an action.",
        profile_instructions(profile_name),
        context_system_content_by_name(name),
        NO_TOOLS_SURFACE_RULE if dispatched_tools == [] else "",
        extra,
    ]
    return "\n\n".join(part for part in parts if part)


def apply_context_tools(chat: Any, chat_tools: Optional[Iterable[str]]) -> List[str]:
    """
    Apply a chat's context allowlist to the collected tool names.

    The ``*`` (every tool) marker is expanded first, so a profile that grants
    everything cannot smuggle a dangerous tool past a restricted context.

    :param chat: Chat being processed.
    :param chat_tools: Tool names collected from the profiles and add-ons.
    :return: The allowed tool names (unchanged when the chat has no context).
    """
    tools = [str(tool) for tool in (chat_tools or [])]
    allowed = context_tool_allowlist(chat)
    if allowed is None:
        return tools
    if "*" in tools:
        from codx.junior.tools import expand_tool_allowlist

        tools = sorted(expand_tool_allowlist(tools))
    filtered = [tool for tool in tools if tool in allowed]
    if len(filtered) != len(tools):
        logger.info(
            "Chat context '%s': tool policy kept %s and removed %s",
            chat_context(chat),
            filtered,
            [tool for tool in tools if tool not in allowed],
        )
    return filtered


def normalize_chat_context(chat: Any) -> Any:
    """
    Bind a chat to the profile its context requires.

    Called whenever a chat is built from client input (and by the ``Chat`` model
    validator), so a settings chat can never be saved with the full-access
    ``codx-junior`` profile — even if the client sends it explicitly.

    :param chat: Chat to normalize (mutated and returned).
    :return: The same chat.
    """
    profile_name = context_profile_name(chat)
    if not profile_name:
        return chat
    if list(getattr(chat, "profiles", None) or []) != [profile_name]:
        logger.info(
            "Chat context '%s': profiles %s -> ['%s']",
            chat_context(chat),
            getattr(chat, "profiles", None),
            profile_name,
        )
        chat.profiles = [profile_name]
    return chat
