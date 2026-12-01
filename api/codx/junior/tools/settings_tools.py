"""
Settings assistant tools.

Three capabilities, one rule: the model can READ the configuration, PROPOSE a
change and — only after an explicit human confirmation — APPLY that proposal.
``settings_propose`` stores a pending change; the human approves it in the
settings assistant panel (``POST /api/settings-assistant/changes/{id}/apply``)
or by telling the voice assistant to confirm (``settings_apply`` with
``confirm=true``).

That split is what makes "codx-junior, enable the voice feature" safe: the
answer is a proposal with the before/after of every setting, and nothing
changes until the human clicks Apply or explicitly says yes.
"""

from __future__ import annotations

import json
import logging
from typing import Any, List, Optional

from .model import ToolResponse

logger = logging.getLogger(__name__)


def _settings_of(kwargs) -> Any:
    """Return the project settings injected by the runtime (may be ``None``)."""
    settings = kwargs.get("settings")
    if settings is None:
        settings = getattr(kwargs.get("session"), "settings", None)
    return settings


def _chat_id(kwargs) -> Optional[str]:
    """Best-effort chat id of the running turn, for the proposal audit trail."""
    session = kwargs.get("session")
    if session is None:
        return None
    for attribute in ("_current_chat", "chat", "current_chat"):
        candidate = getattr(session, attribute, None)
        chat_id = getattr(candidate, "id", None)
        if chat_id:
            return chat_id
    return getattr(session, "chat_id", None)


def _user_of(kwargs) -> Any:
    session = kwargs.get("session")
    return getattr(session, "user", None) if session is not None else None


def _truncate(text: str, limit: int = 12000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[truncated]"


def settings_read(
    scope: str = "global",
    section: Optional[str] = None,
    path: Optional[str] = None,
    **kwargs,
) -> ToolResponse:
    """
    Read the current settings (global or project), optionally narrowed down.

    Args:
        scope: ``global`` (installation) or ``project`` (this project).
        section: Top-level settings section, e.g. ``ai_models`` or ``features``.
        path: Dotted path inside the section, e.g. ``ai_models.default``.

    Returns:
        ToolResponse: JSON snapshot for the model, a short note for the user.
    """
    from codx.junior import settings_assistant as assistant

    settings = _settings_of(kwargs)
    normalized = assistant.normalize_scope(scope)
    if normalized == assistant.SCOPE_PROJECT and settings is None:
        return ToolResponse(
            user_response="No project is selected: project settings are unavailable.",
            llm_response="Error: no project session, project settings cannot be read.",
        )

    snapshot = assistant.settings_snapshot(
        settings, normalized, section=section, path=path
    )
    label = "global settings" if normalized == assistant.SCOPE_GLOBAL else "project settings"
    if section:
        label += " › %s" % section
    if path:
        label += " › %s" % path
    return ToolResponse(
        user_response="Read %s." % label,
        llm_response=_truncate(snapshot),
    )


def settings_schema(
    scope: str = "global",
    section: Optional[str] = None,
    path: Optional[str] = None,
    **kwargs,
) -> ToolResponse:
    """
    Read the FIELD DOCUMENTATION of the settings models.

    ``settings_read`` returns the current values; this tool returns the model
    behind them: every field of ``GlobalSettings`` (or ``CODXJuniorSettings``)
    and of the models they nest (``AIModel``, ``AIProvider``, ``MCPServer``...)
    with its type, default, whether it is required, what it means and the API
    file/line that declares it. Use it before proposing a change so the dotted
    path is a real field and the value has the right type.

    Args:
        scope: ``global`` (installation settings) or ``project``.
        section: Top-level field name, e.g. ``ai_models`` or ``git``.
        path: Dotted path of nested fields, e.g. ``ai_models.tool_timeout_seconds``.

    Returns:
        ToolResponse: the field documentation as JSON for the model.
    """
    from codx.junior import settings_assistant as assistant

    settings = _settings_of(kwargs)
    normalized = assistant.normalize_scope(scope)
    if normalized == assistant.SCOPE_PROJECT and settings is None:
        return ToolResponse(
            user_response="No project is selected: project settings are unavailable.",
            llm_response="Error: no project session, the project settings model cannot be read.",
        )

    schema = assistant.settings_schema(
        normalized, section=section, path=path
    )
    label = "global settings" if normalized == assistant.SCOPE_GLOBAL else "project settings"
    label += " model"
    if section:
        label += " › %s" % section
    if path:
        label += " › %s" % path
    if schema.get("error"):
        return ToolResponse(
            user_response="%s: %s" % (label, schema["error"]),
            llm_response=_truncate(
                json.dumps(schema, indent=2, ensure_ascii=False, default=str)
            ),
        )
    return ToolResponse(
        user_response="Read the field documentation of %s." % label,
        llm_response=_truncate(
            json.dumps(schema, indent=2, ensure_ascii=False, default=str)
        ),
    )


def settings_propose(
    changes: List[dict],
    reason: str = "",
    scope: str = "global",
    **kwargs,
) -> ToolResponse:
    """
    Propose settings changes for the user to approve. NOTHING is written yet.

    Args:
        changes: List of ``{"path": "ai_models.default", "value": ..., "why": ""}``.
        reason: Why the change is needed; it is shown with the approval buttons.
        scope: ``global`` or ``project``.

    Returns:
        ToolResponse: the proposal summary for the user and, for the model, the
        id of the pending change plus the instruction to wait for approval.
    """
    from codx.junior import settings_assistant as assistant

    settings = _settings_of(kwargs)
    try:
        change = assistant.create_change(
            settings,
            scope=scope,
            changes=changes,
            reason=reason,
            chat_id=_chat_id(kwargs),
            user=_user_of(kwargs),
        )
    except ValueError as ex:
        return ToolResponse(
            user_response="The settings change could not be proposed: %s" % ex,
            llm_response="Error: %s" % ex,
        )

    summary = assistant.render_change(change)
    return ToolResponse(
        user_response=summary,
        llm_response=(
            "%s\n\nChange id: %s. Do not claim the settings were changed: the user "
            "must click Apply in the settings assistant panel. You may keep "
            "explaining the proposal while it waits." % (summary, change["id"])
        ),
    )


def settings_apply(
    change_id: Optional[str] = None,
    confirm: bool = False,
    reason: str = "",
    **kwargs,
) -> ToolResponse:
    """
    Apply the pending settings proposal after the user explicitly confirmed.

    ``settings_propose`` only stores a proposal. This tool is the voice
    confirmation step: it requires ``confirm=True``, applies the newest pending
    change of this conversation (or ``change_id``), and never touches a
    proposal that belongs to another chat/user.

    Args:
        change_id: Optional exact proposal id. Omitted uses the newest pending
            change created by this conversation.
        confirm: Must be True. The model sets it only after the user said yes.
        reason: Why the change is confirmed (audit only).
        **kwargs: Injected settings/session/chat context.

    Returns:
        ToolResponse with the applied change and a spoken summary.
    """
    from codx.junior import settings_assistant as assistant

    if not confirm:
        return ToolResponse(
            "Nothing changed: I need your explicit confirmation before applying "
            "the settings proposal.",
            "Error: confirm=true is required. Ask the user to confirm first.",
        )

    settings = _settings_of(kwargs)
    user = _user_of(kwargs)
    username = str(getattr(user, "username", "") or "")
    change = None
    if change_id:
        change = assistant.get_change(settings, str(change_id))
    else:
        pending = assistant.list_changes(settings, status="pending")
        chat_id = _chat_id(kwargs)
        candidates = [
            item for item in pending
            if chat_id and str(item.get("chat_id") or "") == str(chat_id)
        ]
        if not candidates and username:
            candidates = [
                item for item in pending
                if str(item.get("user") or "") == username
            ]
        change = candidates[-1] if candidates else None

    if change is None:
        return ToolResponse(
            "There is no pending settings change for this conversation.",
            "Error: no pending settings proposal found for this chat/user.",
        )
    if change.get("status") != "pending":
        return ToolResponse(
            "That settings change is already %s." % change.get("status"),
            "Error: the proposal is not pending.",
        )
    owner = str(change.get("user") or "")
    if owner and username and owner != username and getattr(user, "role", "") != "admin":
        return ToolResponse(
            "That settings change belongs to another user, so I did not apply it.",
            "Error: proposal belongs to another user.",
        )
    if change.get("scope") == assistant.SCOPE_GLOBAL and getattr(user, "role", "") != "admin":
        return ToolResponse(
            "Only an administrator can apply global settings changes.",
            "Error: global settings require an admin user.",
        )

    try:
        applied = assistant.apply_change(settings, str(change.get("id")), user)
    except (KeyError, ValueError) as ex:
        return ToolResponse(
            "I could not apply the settings change: %s" % ex,
            "Error: %s" % ex,
        )
    except Exception as ex:  # noqa: BLE001 - surface the real reason
        return ToolResponse(
            "I could not apply the settings change: %s" % ex,
            "Error: %s" % ex,
        )

    # Project settings are cached on the live settings object; refresh it so the
    # next turn sees the applied values without waiting for a process restart.
    if applied.get("scope") == assistant.SCOPE_PROJECT and settings is not None:
        for key, value in (applied.get("document") or {}).items():
            if hasattr(settings, key) and not str(key).startswith("$"):
                try:
                    setattr(settings, key, value)
                except Exception:  # noqa: BLE001 - a read-only computed field
                    pass

    payload = {
        "ok": True,
        "change_id": applied.get("id"),
        "scope": applied.get("scope"),
        "status": applied.get("status"),
        "entries": applied.get("entries", []),
        "reason": reason or applied.get("reason", ""),
    }
    return ToolResponse(
        "Settings applied. The change is now active.",
        json.dumps(payload, indent=2, ensure_ascii=False, default=str),
    )


SETTINGS_APPLY_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "settings_apply",
        "description": (
            "Apply the settings proposal created by settings_propose AFTER the "
            "user explicitly confirms it (for example they say 'yes', 'apply it' "
            "or 'do it'). NEVER call with confirm=true without that confirmation. "
            "Nothing is written when confirm is false. Applies the newest pending "
            "proposal of this conversation, or an exact change_id."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "change_id": {
                    "type": "string",
                    "description": "Optional exact proposal id.",
                },
                "confirm": {
                    "type": "boolean",
                    "description": "True only after the user explicitly confirmed.",
                },
                "reason": {
                    "type": "string",
                    "description": "Short confirmation note (audit only).",
                },
            },
            "required": ["confirm"],
        },
    },
}


SETTINGS_READ_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "settings_read",
        "description": (
            "Read the current codx-junior settings so you can answer questions "
            "about them or prepare a change: `scope='global'` for the "
            "installation settings (AI models, prompts, efforts, presets, users) "
            "and `scope='project'` for this project's settings. Narrow the "
            "result with `section` and a dotted `path` instead of reading "
            "everything. For the documentation of the fields themselves (type, "
            "default, meaning, which API model declares them) use "
            "`settings_schema`."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["global", "project"],
                    "description": "Which settings to read (default: global).",
                },
                "section": {
                    "type": "string",
                    "description": "Top-level section, e.g. 'ai_models' or 'features'.",
                },
                "path": {
                    "type": "string",
                    "description": "Dotted path, e.g. 'ai_models.default'.",
                },
            },
            "required": [],
        },
    },
}


SETTINGS_SCHEMA_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "settings_schema",
        "description": (
            "Read the FIELD DOCUMENTATION of the codx-junior settings models "
            "(read-only). `settings_read` gives the current values; this tool "
            "gives the model behind them: every field of `GlobalSettings` "
            "(scope='global', the installation settings) or `CODXJuniorSettings` "
            "(scope='project'), including the models they nest (ai_models -> "
            "AIModel, ai_providers -> AIProvider, mcp_servers -> MCPServer...) "
            "with its type, default, whether it is required, what it means and "
            "the API file:line that declares it. Use it to learn the exact field "
            "name and its type before proposing a change, and to explain what a "
            "setting does. Narrow it with `section` (a top-level field such as "
            "'ai_models' or 'git') and `path` (nested fields such as "
            "'ai_models.tool_timeout_seconds')."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["global", "project"],
                    "description": "Which settings model to read (default: global).",
                },
                "section": {
                    "type": "string",
                    "description": (
                        "Top-level field to describe, e.g. 'ai_models', 'features' "
                        "or 'git'."
                    ),
                },
                "path": {
                    "type": "string",
                    "description": (
                        "Dotted path of nested fields, e.g. "
                        "'ai_models.tool_timeout_seconds'."
                    ),
                },
            },
            "required": [],
        },
    },
}


SETTINGS_PROPOSE_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "settings_propose",
        "description": (
            "Propose one or more settings changes for the USER TO APPROVE. "
            "Nothing is written: the proposal appears in the settings assistant "
            "panel with Apply / Discard buttons and the settings only change "
            "when the user clicks Apply. Use dotted paths "
            "('ai_models.default', 'features.voice', 'git.branch'). After "
            "calling it, tell the user what you proposed and that it waits for "
            "their approval — never state that the settings were already "
            "changed."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "scope": {
                    "type": "string",
                    "enum": ["global", "project"],
                    "description": "Which settings the change targets (default: global).",
                },
                "reason": {
                    "type": "string",
                    "description": "Short explanation shown with the approval buttons.",
                },
                "changes": {
                    "type": "array",
                    "description": "The changes to apply, in order.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Dotted settings path, e.g. 'features.voice'.",
                            },
                            "value": {
                                "description": "The new value (any JSON value).",
                            },
                            "why": {
                                "type": "string",
                                "description": "Why this specific value, optional.",
                            },
                        },
                        "required": ["path", "value"],
                    },
                },
            },
            "required": ["changes"],
        },
    },
}
