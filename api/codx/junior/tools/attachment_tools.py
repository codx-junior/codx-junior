"""Read the attachments of the current chat.

An attachment whose content cannot travel inline is only SUMMARISED in the
``## Attachments`` block of the request (see
``chat/chat_prompt_builder.py``). A recorded voice note is the main case: no
provider decodes audio, so the voice assistant stores the transcription next to
the recording (``voice-note-<stamp>.txt`` + ``voice-note-<stamp>.webm``) and this
tool is what reads the script.

The model decides: the prompt names the transcript and this tool, and calls it
only when the answer depends on what was said. Images are already sent as
``image_url`` parts, so they are listed here and never returned.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Iterator, List, Optional

from codx.junior.chat.voice_notes import (
    CHAT_ATTACHMENT_TOOL,
    MAX_TRANSCRIPT_CHARS,
    attachment_media_type,
    attachment_name,
    decode_transcript,
    is_audio_attachment,
    is_transcript_attachment,
    transcript_for,
)

from .model import ToolResponse

logger = logging.getLogger(__name__)

CHAT_ATTACHMENT_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": CHAT_ATTACHMENT_TOOL,
        "description": (
            "Read the attachments of the current chat. A voice note arrives as "
            "TWO attachments: the audio (which no model can decode) and its "
            "transcript, a text file with what was said. The `## Attachments` "
            "block of the request only NAMES them. Call this tool with "
            "action='read' and the file name to read a transcript (or any other "
            "text attachment) when the answer depends on its content; use "
            "action='list' to see every attachment of the conversation first. "
            "Images are already sent to you as image parts, so they are only "
            "listed, never returned."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "read"],
                    "description": (
                        "'list' the attachments of the chat (default) or 'read' "
                        "one of them."
                    ),
                },
                "file_name": {
                    "type": "string",
                    "description": (
                        "Attachment to read: its exact file name or a "
                        "distinctive part of it. Required by action='read'."
                    ),
                },
                "max_chars": {
                    "type": "integer",
                    "description": (
                        f"Cut the text at this many characters "
                        f"(default {MAX_TRANSCRIPT_CHARS})."
                    ),
                },
            },
            "required": [],
        },
    },
}


def _resolve_manager(session: Any = None, settings: Any = None) -> Any:
    """Return the chat manager of the injected session (``None`` otherwise)."""
    owner = session or getattr(settings, "_active_session", None)
    if owner is not None and hasattr(owner, "get_chat_manager"):
        return owner.get_chat_manager()
    return None


def _iter_attachments(chat: Any) -> Iterator[Any]:
    """Yield every attachment of *chat*, in conversation order."""
    for message in getattr(chat, "messages", None) or []:
        for attachment in getattr(message, "attachments", None) or []:
            yield attachment


def _find_attachment(attachments: List[Any], file_name: str) -> Optional[Any]:
    """Return the attachment named *file_name* (exact, then distinctive part)."""
    value = str(file_name or "").strip()
    if not value:
        return None
    lowered = value.lower()
    for attachment in attachments:
        if attachment_name(attachment).lower() == lowered:
            return attachment
    for attachment in attachments:
        name = attachment_name(attachment).lower()
        if lowered in name or name.endswith(lowered):
            return attachment
    return None


def _kind(attachment: Any) -> str:
    """Human/LLM readable kind of an attachment."""
    if is_transcript_attachment(attachment):
        return "transcript (text)"
    if is_audio_attachment(attachment):
        return "voice note audio (no model decodes it: read its transcript)"
    media_type = attachment_media_type(attachment)
    if media_type.startswith("image/"):
        return "image (already sent to you as an image part)"
    return media_type or "file"


def _failure(reason: str, message: str) -> ToolResponse:
    """Build the tool response of a call that could not read anything."""
    return ToolResponse(
        message,
        json.dumps({"ok": False, "reason": reason}, ensure_ascii=False),
    )


def chat_attachment(
    action: str = "list",
    file_name: Optional[str] = None,
    max_chars: Optional[int] = None,
    chat_id: Optional[str] = None,
    session: Any = None,
    settings: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """List the attachments of the current chat or read one of them.

    Args:
        action: ``list`` (default) or ``read``.
        file_name: Attachment to read (exact name or a distinctive part of it).
        max_chars: Cut the text at this many characters.
        chat_id: Current chat id, injected by the agent runtime.
        session: Project session, injected when available.
        settings: Project settings, injected by the runtime.

    Returns:
        A :class:`ToolResponse`: the text (or the listing) for the model and a
        JSON payload with the outcome.
    """
    manager = _resolve_manager(session=session, settings=settings)
    if manager is None:
        return _failure(
            "no_session",
            "I cannot read the attachments: the project context is not available.",
        )
    if not chat_id:
        return _failure(
            "no_chat",
            "I cannot tell which conversation to read the attachments from.",
        )
    try:
        chat = manager.find_by_id(str(chat_id))
    except Exception as ex:  # noqa: BLE001 - a missing chat is a normal answer
        logger.warning("chat_attachment: could not load chat %s: %s", chat_id, ex)
        return _failure("chat_unavailable", f"I could not load the chat: {ex}")
    if chat is None:
        return _failure(
            "chat_not_found",
            "I cannot find this conversation, so I cannot read its attachments.",
        )

    attachments = list(_iter_attachments(chat))
    if not attachments:
        return _failure(
            "no_attachments",
            "This conversation has no attachments.",
        )

    normalized = str(action or "list").strip().lower()
    if normalized == "list":
        listing = [
            {
                "file_name": attachment_name(attachment),
                "file_type": attachment_media_type(attachment),
                "kind": _kind(attachment),
                "transcript": attachment_name(transcript_for(attachment, attachments) or "")
                if is_audio_attachment(attachment)
                else "",
            }
            for attachment in attachments
        ]
        lines = [f"- {entry['file_name']} ({entry['kind']})" for entry in listing]
        for entry in listing:
            if entry["transcript"]:
                lines.append(
                    f"  the transcript of {entry['file_name']} is "
                    f"{entry['transcript']}"
                )
        lines.append(
            f'Read a transcript with `{CHAT_ATTACHMENT_TOOL}` '
            "(action=\"read\", file_name=\"<file name>\")."
        )
        return ToolResponse(
            "\n".join(lines),
            json.dumps(
                {"ok": True, "action": "list", "attachments": listing},
                ensure_ascii=False,
            ),
        )

    if normalized != "read":
        return _failure(
            "bad_action",
            f"Unknown action '{action}': use 'list' or 'read'.",
        )

    target = _find_attachment(attachments, file_name or "")
    if target is None:
        return _failure(
            "attachment_not_found",
            f"I could not find an attachment called “{file_name}” in this "
            "conversation. Use action='list' to see what is attached.",
        )

    limit = int(max_chars or MAX_TRANSCRIPT_CHARS)
    limit = max(200, min(limit, MAX_TRANSCRIPT_CHARS * 5))

    readable = target
    if is_audio_attachment(target):
        # The audio itself cannot be decoded: the script is what carries the
        # content, and it is stored right next to the recording.
        readable = transcript_for(target, attachments)
        if readable is None:
            return _failure(
                "no_transcript",
                f"“{attachment_name(target)}” is a voice note but it has no "
                "transcript, so I cannot tell what was said. Ask the user to "
                "repeat it in text or to re-record it with speech-to-text "
                "enabled.",
            )

    if not is_transcript_attachment(readable):
        return _failure(
            "not_readable",
            f"“{attachment_name(readable)}” is {_kind(readable)} and cannot be "
            "read as text. Tell the user you cannot read it.",
        )

    text = decode_transcript(readable)
    truncated = len(text) > limit
    body = text[:limit]
    return ToolResponse(
        (
            f"Transcript of “{attachment_name(readable)}”"
            + (" (truncated)" if truncated else "")
            + f":\n\n{body}"
        ),
        json.dumps(
            {
                "ok": True,
                "action": "read",
                "file_name": attachment_name(readable),
                "file_type": attachment_media_type(readable),
                "audio": (
                    attachment_name(target) if is_audio_attachment(target) else ""
                ),
                "chars": len(text),
                "truncated": truncated,
                "text": body,
            },
            ensure_ascii=False,
        ),
    )
