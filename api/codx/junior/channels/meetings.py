"""
Start a meeting from a Messenger channel.

A channel is where a group of people already is, so it is the natural place to
start a call: the meeting inherits the channel (``source='channel'``,
``channel_id``/``channel_name``) and invites the channel members — the human
participants and the AI profiles that take part in it.

The helper is shared by the REST endpoint (``POST /api/channels/{chat_id}/meet``)
and by the ``channel_meeting`` tool, so the button and the assistant produce the
exact same meeting.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.meets.meet_manager import get_meet_manager
from codx.junior.meets.service import MeetingService

logger = logging.getLogger(__name__)

#: Socket event carrying the meeting lifecycle (kept in sync with
#: ``codx/junior/api/meets.py`` and with the client meet store).
MEET_EVENT = "codx-junior-meet"


async def _emit_event(event: str, data: Dict[str, Any]) -> None:
    """Emit a Socket.IO event, best effort (never breaks the HTTP response)."""
    try:
        from codx.junior.sio.sio import sio_send_event

        await sio_send_event(event, data)
    except Exception as ex:  # noqa: BLE001 - no socket in tests/background runs
        logger.warning("Channel: could not emit '%s': %s", event, ex)


def channel_members(chat: Any) -> Tuple[List[str], List[str]]:
    """
    Return the meeting invitees of a channel.

    Args:
        chat: The channel chat.

    Returns:
        ``(profiles, users)``: the AI profile members and the human usernames.
    """
    profiles = [str(item) for item in (getattr(chat, "profiles", None) or []) if item]
    users = [str(item) for item in (getattr(chat, "users", None) or []) if item]
    return profiles, users


def _meeting_name(chat: Any, name: str = "") -> str:
    """Human readable meeting name, derived from the channel when empty."""
    value = str(name or "").strip()
    if value:
        return value
    channel = str(getattr(chat, "name", "") or "").strip()
    return f"#{channel}" if channel else "Channel meeting"


async def start_channel_meeting(
    session: Any,
    chat: Any,
    *,
    name: str = "",
    agenda: Any = "",
    profiles: Optional[List[str]] = None,
    users: Optional[List[str]] = None,
    create_chat: bool = True,
    emit: Any = None,
) -> Dict[str, Any]:
    """
    Create (or reactivate) the meeting of a channel and announce it.

    Args:
        session: The project session (``None`` outside a request).
        chat: The channel chat the meeting starts from.
        name: Meeting name; derived from the channel when empty.
        agenda: Optional agenda (Markdown accepted).
        profiles: AI profiles to invite; defaults to the channel's profiles.
        users: Human usernames to invite; defaults to the channel's users.
        create_chat: Create the meeting chat (transcript/tasks anchor).
        emit: Optional coroutine used to publish socket events.

    Returns:
        ``{meetId, meet, chat}`` where ``meet`` is the serialized meeting.
    """
    channel_profiles, channel_users = channel_members(chat)
    invite_profiles = [p for p in (profiles if profiles is not None else channel_profiles) if p]
    invite_users = [u for u in (users if users is not None else channel_users) if u]

    manager = get_meet_manager()
    settings = getattr(session, "settings", None)
    meet = manager.initiate_meet(
        name=_meeting_name(chat, name),
        participants=[{"username": user, "kind": "user"} for user in invite_users],
        invited_users=invite_users,
        profiles=invite_profiles,
        project_id=getattr(settings, "project_id", None),
        agenda=str(agenda or ""),
        source="channel",
        channel_id=str(getattr(chat, "id", "") or ""),
        channel_name=str(getattr(chat, "name", "") or ""),
    )

    service = MeetingService(session, emit=emit or _emit_event)
    meeting_chat = None
    if create_chat:
        meeting_chat = await service.start_meeting(meet)
    if meeting_chat is None:
        service.persist(meet)
        await service.emit_meet("started", meet)

    payload = service.serialize(meet, chat=meeting_chat)
    await service.emit(
        MEET_EVENT,
        {
            "type": "initiated",
            "meetId": meet.meet_id,
            "meet": payload,
            "chatId": meet.chat_id,
            "chat": payload.get("chat"),
        },
    )
    logger.info(
        "Channel '%s': meeting '%s' started (%d profile(s), %d user(s))",
        getattr(chat, "id", ""),
        meet.meet_id,
        len(invite_profiles),
        len(invite_users),
    )
    return {"meetId": meet.meet_id, "meet": payload, "chat": payload.get("chat")}
