"""
Tools that manage a Messenger channel: its summary, its linked resources and
its meetings.

A channel is a Messenger conversation (a ``Chat`` with ``mode='channel'``). The
three tools let the assistant — in particular the ``codx-junior`` profile —
curate what the channel shows next to its messages, using the very same code
the REST API (``codx/junior/api/channels.py``) and therefore the UI use:

    channel_resources  list | link | unlink
    channel_summary    get | set | refresh
    channel_meeting    start

The current chat id is injected by the runtime when the tool declares
``chat_id``, so "pin this file to the channel" works without the model knowing
an opaque id; the model can also name the channel explicitly (id or name).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from codx.junior.channels.manager import ChannelError, ChannelManager
from codx.junior.channels.meetings import start_channel_meeting

from .model import ToolResponse

logger = logging.getLogger(__name__)

CHANNEL_RESOURCES_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "channel_resources",
        "description": (
            "Manage the LINKED RESOURCES pinned to a Messenger channel — they "
            "are shown next to the channel summary. A resource is a file "
            "(kind='file', project path), a URL (kind='url'), or a codx-junior "
            "resource: another chat (kind='chat', chat id), a task, a board, a "
            "calendar event (kind='calendar', event id), a meeting "
            "(kind='meet', meet id), a co-working/shared computer session "
            "(kind='computer', session id) or a workspace. Actions: 'list' "
            "shows what is pinned, 'link' pins a new resource (re-pinning the "
            "same kind+target renames it), 'unlink' removes one. Use it when "
            "the user says 'pin this to the channel', 'add the meet link to "
            "the channel' or 'what is pinned here'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "link", "unlink"],
                    "description": "Operation to perform (default 'list')",
                },
                "kind": {
                    "type": "string",
                    "description": (
                        "Resource kind: file, url, chat, task, board, calendar, "
                        "meet, computer or workspace. Aliases (link, path, "
                        "meeting, coworking, event...) are accepted."
                    ),
                },
                "target": {
                    "type": "string",
                    "description": (
                        "What the resource points to: a project-relative file "
                        "path, a URL, or the id of the chat/task/board/event/"
                        "meet/computer session."
                    ),
                },
                "title": {
                    "type": "string",
                    "description": "Optional label shown in the channel (derived from the target when empty)",
                },
                "description": {
                    "type": "string",
                    "description": "Optional one-line note about the resource",
                },
                "resource_id": {
                    "type": "string",
                    "description": "Id (or target) of the resource to unlink",
                },
                "channel": {
                    "type": "string",
                    "description": (
                        "Channel to act on: exact id, exact name or a "
                        "distinctive part of its name. Defaults to the channel "
                        "of the current conversation."
                    ),
                },
            },
            "required": ["action"],
        },
    },
}

CHANNEL_SUMMARY_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "channel_summary",
        "description": (
            "Read or write the SUMMARY of a Messenger channel, shown in the "
            "same section as the channel's linked resources. The platform "
            "generates an automatic summary; use action='set' to replace it "
            "with a written one (what the channel is about, decisions taken, "
            "open questions — a few short bullet lines), and action='refresh' "
            "to regenerate the automatic one. Use it after a long conversation "
            "in a channel, or when the user asks 'summarize this channel'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["get", "set", "refresh"],
                    "description": "Operation to perform (default 'get')",
                },
                "text": {
                    "type": "string",
                    "description": (
                        "New summary (action='set'). Markdown bullets are "
                        "fine. An empty text regenerates the automatic one."
                    ),
                },
                "channel": {
                    "type": "string",
                    "description": (
                        "Channel to act on: exact id, exact name or a "
                        "distinctive part of its name. Defaults to the channel "
                        "of the current conversation."
                    ),
                },
            },
            "required": ["action"],
        },
    },
}

CHANNEL_MEETING_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "channel_meeting",
        "description": (
            "Start a meeting (video call, recorded and turned into minutes) "
            "FROM a Messenger channel. The meeting inherits the channel and "
            "invites its members: the human participants and the AI profiles "
            "that take part in it. Use it when the user says 'start a meeting "
            "here', 'let's call the channel' or 'get the reviewers in a call'. "
            "Returns the meet id; the user joins it from the Meet app."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["start"],
                    "description": "Operation to perform (only 'start')",
                },
                "name": {
                    "type": "string",
                    "description": "Meeting name (defaults to '#<channel>')",
                },
                "agenda": {
                    "type": "string",
                    "description": "Optional agenda/objective of the meeting",
                },
                "profiles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "AI profiles to invite (defaults to the channel's profiles)",
                },
                "users": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Human usernames to invite (defaults to the channel's users)",
                },
                "channel": {
                    "type": "string",
                    "description": (
                        "Channel to start the meeting in: exact id, exact name "
                        "or a distinctive part of its name. Defaults to the "
                        "channel of the current conversation."
                    ),
                },
            },
            "required": ["action"],
        },
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _resolve_chat_manager(session: Any, settings: Any):
    """Return ``(chat_manager, settings)`` from the injected context."""
    settings = settings if settings is not None else getattr(session, "settings", None)
    owner = session if hasattr(session, "get_chat_manager") else None
    if owner is None:
        owner = getattr(settings, "_active_session", None)
    if owner is not None and hasattr(owner, "get_chat_manager"):
        return owner.get_chat_manager(), settings
    return None, settings


def _channel_manager(session: Any, settings: Any) -> ChannelManager:
    """Build the :class:`ChannelManager` of this project."""
    chat_manager, resolved = _resolve_chat_manager(session, settings)
    return ChannelManager(chat_manager, settings=resolved)


def _match_channel(manager: ChannelManager, value: str) -> Any:
    """
    Resolve a channel by id, exact name or distinctive name fragment.

    Channels (``mode='channel'``) win over tasks with the same name: the tools
    act on channels, and a task with a similar name is only a fallback.

    Args:
        manager: Channel manager bound to the project.
        value: Id, exact name or name fragment.

    Returns:
        The chat, or ``None`` when nothing matches.
    """
    text = str(value or "").strip()
    if not text:
        return None
    direct = manager.get(text)
    if direct is not None:
        return direct
    chat_manager = manager.chat_manager
    if chat_manager is None or not hasattr(chat_manager, "list_chats"):
        return None
    chats = list(chat_manager.list_chats() or [])
    lowered = text.lower()

    def pick(items):
        return items[0] if len(items) == 1 else None

    for predicate in (
        lambda chat: (chat.name or "").strip().lower() == lowered,
        lambda chat: lowered in (chat.name or "").strip().lower(),
    ):
        for selector in (
            lambda chat: (chat.mode or "") == "channel",
            lambda chat: True,
        ):
            found = pick([chat for chat in chats if selector(chat) and predicate(chat)])
            if found is not None:
                return found
    return None


def _target_channel(
    manager: ChannelManager, channel: str, chat_id: Optional[str]
) -> Any:
    """
    Resolve the channel a tool must act on.

    Args:
        manager: Channel manager bound to the project.
        channel: Explicit channel (id/name/fragment) the model named.
        chat_id: Current chat id, injected by the runtime.

    Returns:
        The channel chat.

    Raises:
        ChannelError: The channel could not be resolved.
    """
    if channel:
        found = _match_channel(manager, channel)
        if found is None:
            raise ChannelError(f"Channel '{channel}' not found")
        return found
    if chat_id:
        chat = manager.get(chat_id)
        if chat is not None:
            return chat
    raise ChannelError(
        "No channel to act on: name it with the 'channel' argument (id or name)"
    )


def _note(chat: Any) -> str:
    """Warn when the target is not a Messenger channel."""
    return "" if (getattr(chat, "mode", "") == "channel") else " (this chat is not a Messenger channel)"


def _json(payload: Any) -> str:
    """Stable JSON for the model."""
    return json.dumps(payload, ensure_ascii=False, default=str)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
def channel_resources(
    action: str = "list",
    kind: str = "",
    target: str = "",
    title: str = "",
    description: str = "",
    resource_id: str = "",
    channel: str = "",
    chat_id: Optional[str] = None,
    session: Any = None,
    settings: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """
    List, pin or unlink the resources of a channel.

    Args:
        action: ``list``, ``link`` or ``unlink``.
        kind: Resource kind (see ``RESOURCE_KINDS``); aliases accepted.
        target: Path, URL or codx-junior id the resource points to.
        title: Optional label shown in the channel.
        description: Optional one-line note.
        resource_id: Id (or target) of the resource to unlink.
        channel: Channel id/name/fragment; defaults to the current chat.
        chat_id: Current chat id, injected by the runtime.
        session: Project session, injected by the runtime.
        settings: Project settings, injected by the runtime.

    Returns:
        :class:`ToolResponse` with the human line and the JSON payload.
    """
    verb = str(action or "list").strip().lower()
    manager = _channel_manager(session, settings)
    if manager.chat_manager is None:
        return ToolResponse(
            "I cannot reach the channels of this project.",
            _json({"ok": False, "error": "chat manager not available"}),
        )
    try:
        chat = _target_channel(manager, channel, chat_id)
        if verb == "link":
            resource = manager.link(
                chat,
                kind or "url",
                target,
                title=title,
                description=description,
                added_by="codx-junior",
            )
            name = getattr(chat, "name", "") or chat.id
            return ToolResponse(
                f"Pinned “{resource.label}” ({resource.kind}) to #{name}{_note(chat)}.",
                _json(
                    {
                        "ok": True,
                        "action": "link",
                        "channel": {"id": chat.id, "name": name},
                        "resource": resource.to_payload(),
                        "total": len(manager.resources(chat)),
                    }
                ),
            )
        if verb == "unlink":
            removed = manager.unlink(chat, resource_id or target)
            name = getattr(chat, "name", "") or chat.id
            return ToolResponse(
                f"Removed “{removed.label}” from #{name}.",
                _json(
                    {
                        "ok": True,
                        "action": "unlink",
                        "channel": {"id": chat.id, "name": name},
                        "removed": removed.to_payload(),
                        "total": len(manager.resources(chat)),
                    }
                ),
            )
        resources = [item.to_payload() for item in manager.resources(chat)]
        name = getattr(chat, "name", "") or chat.id
        if not resources:
            message = f"#{name} has no pinned resources yet."
        else:
            message = f"#{name} pins {len(resources)} resource(s): " + ", ".join(
                f"{item['label']} ({item['kind']})" for item in resources[:8]
            )
        return ToolResponse(
            message,
            _json(
                {
                    "ok": True,
                    "action": "list",
                    "channel": {"id": chat.id, "name": name},
                    "resources": resources,
                }
            ),
        )
    except ChannelError as ex:
        return ToolResponse(str(ex), _json({"ok": False, "error": str(ex)}))
    except Exception as ex:  # noqa: BLE001 - a tool must never break the turn
        logger.warning("channel_resources failed: %s", ex)
        return ToolResponse(
            "I could not manage the channel resources.",
            _json({"ok": False, "error": str(ex)}),
        )


def channel_summary(
    action: str = "get",
    text: str = "",
    channel: str = "",
    chat_id: Optional[str] = None,
    session: Any = None,
    settings: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """
    Read or write the summary of a channel.

    Args:
        action: ``get``, ``set`` or ``refresh``.
        text: New summary for ``set`` (empty restores the automatic one).
        channel: Channel id/name/fragment; defaults to the current chat.
        chat_id: Current chat id, injected by the runtime.
        session: Project session, injected by the runtime.
        settings: Project settings, injected by the runtime.

    Returns:
        :class:`ToolResponse` with the human line and the JSON payload.
    """
    verb = str(action or "get").strip().lower()
    manager = _channel_manager(session, settings)
    if manager.chat_manager is None:
        return ToolResponse(
            "I cannot reach the channels of this project.",
            _json({"ok": False, "error": "chat manager not available"}),
        )
    try:
        chat = _target_channel(manager, channel, chat_id)
        if verb == "set":
            summary = manager.set_summary(chat, text, source="ai", author="codx-junior")
        elif verb == "refresh":
            summary = manager.refresh(chat, force=True)
        else:
            summary = manager.summary(chat)
        name = getattr(chat, "name", "") or chat.id
        if verb == "get":
            message = f"Summary of #{name} ({summary['source']}):\n{summary['text']}"
        elif verb == "set":
            message = f"Summary of #{name} updated."
        else:
            message = f"Summary of #{name} regenerated."
        return ToolResponse(
            message,
            _json(
                {
                    "ok": True,
                    "action": verb,
                    "channel": {"id": chat.id, "name": name},
                    "summary": summary,
                    "resources": [item.to_payload() for item in manager.resources(chat)],
                }
            ),
        )
    except ChannelError as ex:
        return ToolResponse(str(ex), _json({"ok": False, "error": str(ex)}))
    except Exception as ex:  # noqa: BLE001
        logger.warning("channel_summary failed: %s", ex)
        return ToolResponse(
            "I could not update the channel summary.",
            _json({"ok": False, "error": str(ex)}),
        )


async def channel_meeting(
    action: str = "start",
    name: str = "",
    agenda: str = "",
    profiles: Optional[List[str]] = None,
    users: Optional[List[str]] = None,
    channel: str = "",
    chat_id: Optional[str] = None,
    session: Any = None,
    settings: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """
    Start a meeting from a channel.

    Args:
        action: Only ``start``.
        name: Meeting name (defaults to ``#<channel>``).
        agenda: Optional agenda/objective.
        profiles: AI profiles to invite (defaults to the channel's).
        users: Human usernames to invite (defaults to the channel's).
        channel: Channel id/name/fragment; defaults to the current chat.
        chat_id: Current chat id, injected by the runtime.
        session: Project session, injected by the runtime.
        settings: Project settings, injected by the runtime.

    Returns:
        :class:`ToolResponse` with the human line and the JSON payload.
    """
    verb = str(action or "start").strip().lower()
    if verb != "start":  # pragma: no cover - schema already restricts it
        return ToolResponse(
            "The only meeting action is 'start'.",
            _json({"ok": False, "error": f"unknown action '{action}'"}),
        )
    manager = _channel_manager(session, settings)
    try:
        chat = _target_channel(manager, channel, chat_id)
        result = await start_channel_meeting(
            session,
            chat,
            name=name,
            agenda=agenda,
            profiles=profiles,
            users=users,
        )
        meet = result.get("meet") or {}
        channel_name = getattr(chat, "name", "") or chat.id
        return ToolResponse(
            f"Meeting “{meet.get('name') or name or channel_name}” started from "
            f"#{channel_name}. Join it from the Meet app.",
            _json(
                {
                    "ok": True,
                    "action": "start",
                    "channel": {"id": chat.id, "name": channel_name},
                    "meetId": result.get("meetId"),
                    "meet": meet,
                }
            ),
        )
    except ChannelError as ex:
        return ToolResponse(str(ex), _json({"ok": False, "error": str(ex)}))
    except Exception as ex:  # noqa: BLE001 - a failed call must not break the turn
        logger.warning("channel_meeting failed: %s", ex)
        return ToolResponse(
            "I could not start the meeting from this channel.",
            _json({"ok": False, "error": str(ex)}),
        )
