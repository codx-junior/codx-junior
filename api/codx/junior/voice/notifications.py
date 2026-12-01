"""Pending feedback the voice assistant still owes the user.

The problem this module solves
------------------------------
The assistant creates a task during a call and the work runs in the background,
inside the task chat. The user closes the call and never learns the task
finished, because the result lives in a transcript nobody is watching.

The loop
--------
1. A task created by the voice assistant is **stamped** with
   ``Chat.meta_data['voice_notify']`` (:func:`stamp_task_notification`). The
   stamp records which project owns the call, so the notification is written
   where the call will look for it, even when the task lives in another project.
2. When the background turn ends, :func:`notify_task_finished` **enqueues** a
   :class:`VoiceNotification` in the voice project's notification store.
3. The next time the assistant starts (or the client asks), the voice service
   announces the pending items in the call chat as an ordinary assistant
   message and the client speaks it, so the assistant asks the user about them.
4. The announcement is a normal chat message, therefore it has ``read_by``: the
   UI fills it when the user actually sees the message. A non-empty ``read_by``
   is the proof the feedback reached the user, and it closes the notification
   (:func:`acknowledge_message_read` / the store's ``mark_delivered``). Anything
   still unread is announced again on the next start.

Storage
-------
``<data_root>/voice/notifications.json`` with the same conventions as
:mod:`codx.junior.voice.store`: atomic writes, a cross-process ``flock`` around
every read-modify-write and tolerant reads (one broken record never blanks the
whole queue).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field

from codx.junior.runtime import data_dir
from codx.junior.utils.file_lock import interprocess_lock

from .model import utc_now

logger = logging.getLogger(__name__)

NOTIFICATIONS_FILENAME = "notifications.json"
LOCK_FILENAME = ".voice-notifications.lock"
STORE_VERSION = 1

#: Keep the document bounded; undelivered notifications always survive pruning.
MAX_NOTIFICATIONS = 200

#: ``Chat.meta_data`` key that marks a task created by the voice assistant.
VOICE_NOTIFY_KEY = "voice_notify"

#: ``Message.meta_data`` key of the message that announces pending feedback.
VOICE_NOTIFICATION_KEY = "voice_notification"

#: Statuses that close a task (mirrors the board statuses used elsewhere).
DONE_STATUSES = {"done", "closed", "completed", "released"}


def _language_family(language: Optional[str]) -> str:
    """Return the ISO-639-1 base of a locale (``es-ES`` -> ``es``)."""
    value = str(language or "").strip().lower().replace("_", "-")
    return value.split("-")[0] if value else "en"


class VoiceNotification(BaseModel):
    """One piece of feedback the assistant must give the user.

    It is created when a task the assistant created finishes and it survives
    until the user has *read* the announcement (``delivered_at`` / ``read_by``).
    """

    notification_id: str = Field(description="Stable notification id")
    project_id: str = Field(default="", description="Project the call belongs to")
    chat_id: str = Field(default="", description="Task chat that finished")
    chat_name: str = Field(default="", description="Task name (spoken copy)")
    board: str = Field(default="", description="Board of the task")
    column: str = Field(default="", description="Column of the task")
    status: str = Field(default="", description="Task status when it finished")
    summary: str = Field(default="", description="Short result preview")
    error: str = Field(default="", description="Failure reason, when the run failed")
    voice_session_id: str = Field(default="", description="Call that created the task")
    voice_chat_id: str = Field(default="", description="Chat where the call was running")
    user: str = Field(default="", description="Username that asked for the work")
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)
    announced_at: Optional[str] = Field(
        default=None, description="When the assistant told the user about it"
    )
    announce_chat_id: str = Field(default="", description="Chat of the announcement")
    announce_message_id: str = Field(
        default="", description="Message whose read_by proves the user saw it"
    )
    attempts: int = Field(default=0, description="How many times it was announced")
    read_by: List[str] = Field(
        default=[], description="Users that read the announcement message"
    )
    delivered_at: Optional[str] = Field(
        default=None, description="When the user received the feedback"
    )

    @property
    def delivered(self) -> bool:
        """True once the user has read the announcement."""
        return bool(self.delivered_at)

    @property
    def announced(self) -> bool:
        """True when the assistant has already told the user about it."""
        return bool(self.announce_message_id)

    def touch(self) -> "VoiceNotification":
        """Update the modification instant."""
        self.updated_at = utc_now()
        return self


class VoiceNotificationStore:
    """Filesystem store of pending voice notifications for one project."""

    def __init__(self, root: Union[str, Path], max_items: int = MAX_NOTIFICATIONS):
        self.root = Path(root)
        self.path = self.root / NOTIFICATIONS_FILENAME
        self.lock_path = self.root / LOCK_FILENAME
        self.max_items = max(1, int(max_items))
        self.root.mkdir(parents=True, exist_ok=True)

    @classmethod
    def for_settings(cls, settings) -> "VoiceNotificationStore":
        """Store of the project described by ``settings``."""
        codx_path = getattr(settings, "codx_path", None)
        if not codx_path:
            raise ValueError("settings has no codx_path")
        return cls(data_dir(codx_path, "voice"))

    @classmethod
    def for_codx_path(cls, codx_path: str) -> "VoiceNotificationStore":
        """Store of an explicit ``codx_path`` (cross-project notifications)."""
        if not codx_path:
            raise ValueError("codx_path is required")
        return cls(data_dir(codx_path, "voice"))

    # ------------------------------------------------------------------ io
    def _read(self) -> Dict[str, VoiceNotification]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        raw_items = payload.get("notifications") if isinstance(payload, dict) else None
        if not isinstance(raw_items, dict):
            return {}
        items: Dict[str, VoiceNotification] = {}
        for notification_id, data in raw_items.items():
            try:
                item = VoiceNotification.model_validate(data)
            except Exception as ex:  # noqa: BLE001 - one bad record must not blank all
                logger.warning(
                    "Ignoring unreadable voice notification '%s': %s", notification_id, ex
                )
                continue
            items[item.notification_id] = item
        return items

    def _write(self, items: Dict[str, VoiceNotification]) -> None:
        payload = {
            "version": STORE_VERSION,
            "updated_at": utc_now(),
            "notifications": {
                notification_id: item.model_dump(mode="json")
                for notification_id, item in items.items()
            },
        }
        data = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.root), prefix="notifications-", suffix=".tmp"
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(data + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.path)
        except BaseException:
            try:
                tmp_path.unlink()
            except OSError:
                pass
            raise

    def _prune(self, items: Dict[str, VoiceNotification]) -> Dict[str, VoiceNotification]:
        """Bound the document: pending items first, then the newest delivered."""
        if len(items) <= self.max_items:
            return items
        pending = [item for item in items.values() if not item.delivered]
        delivered = sorted(
            (item for item in items.values() if item.delivered),
            key=lambda item: item.updated_at,
            reverse=True,
        )
        keep = pending + delivered[: max(0, self.max_items - len(pending))]
        return {item.notification_id: item for item in keep}

    # ------------------------------------------------------------------ reads
    def get(self, notification_id: str) -> Optional[VoiceNotification]:
        """Return one notification by id."""
        if not notification_id:
            return None
        return self._read().get(str(notification_id))

    def list_notifications(
        self,
        include_delivered: bool = False,
        chat_id: str = "",
        limit: int = 50,
    ) -> List[VoiceNotification]:
        """Notifications, oldest first (the order they must be told)."""
        items = list(self._read().values())
        if not include_delivered:
            items = [item for item in items if not item.delivered]
        if chat_id:
            items = [item for item in items if item.chat_id == str(chat_id)]
        items.sort(key=lambda item: item.created_at)
        return items[: max(1, min(int(limit or 50), MAX_NOTIFICATIONS))]

    def pending(self, limit: int = 20) -> List[VoiceNotification]:
        """Undelivered notifications, oldest first."""
        return self.list_notifications(include_delivered=False, limit=limit)

    # ----------------------------------------------------------------- writes
    def enqueue(
        self,
        *,
        chat_id: str,
        chat_name: str = "",
        project_id: str = "",
        board: str = "",
        column: str = "",
        status: str = "",
        summary: str = "",
        error: str = "",
        voice_session_id: str = "",
        voice_chat_id: str = "",
        user: str = "",
    ) -> Optional[VoiceNotification]:
        """Queue the feedback of ``chat_id`` (idempotent while undelivered)."""
        chat_id = str(chat_id or "").strip()
        if not chat_id:
            return None
        with interprocess_lock(str(self.lock_path)):
            items = self._read()
            existing = next(
                (
                    item
                    for item in items.values()
                    if item.chat_id == chat_id and not item.delivered
                ),
                None,
            )
            if existing is not None:
                # A task can run more than once before the user hears about it:
                # keep the SAME record (and its announcement/read state) and
                # refresh what it says.
                existing.chat_name = chat_name or existing.chat_name
                existing.project_id = project_id or existing.project_id
                existing.board = board or existing.board
                existing.column = column or existing.column
                existing.status = status or existing.status
                existing.summary = summary or existing.summary
                existing.error = error or existing.error
                existing.voice_session_id = (
                    voice_session_id or existing.voice_session_id
                )
                existing.voice_chat_id = voice_chat_id or existing.voice_chat_id
                existing.user = user or existing.user
                existing.touch()
                items[existing.notification_id] = existing
                self._write(self._prune(items))
                return existing

            now = utc_now()
            item = VoiceNotification(
                notification_id=f"vn-{uuid.uuid4().hex[:16]}",
                project_id=project_id,
                chat_id=chat_id,
                chat_name=chat_name,
                board=board,
                column=column,
                status=status,
                summary=summary,
                error=error,
                voice_session_id=voice_session_id,
                voice_chat_id=voice_chat_id,
                user=user,
                created_at=now,
                updated_at=now,
            )
            items[item.notification_id] = item
            self._write(self._prune(items))
            logger.info(
                "Voice notification '%s' queued for task '%s'", item.notification_id, chat_id
            )
            return item

    def mark_announced(
        self,
        notification_id: str,
        *,
        chat_id: str,
        message_id: str,
    ) -> Optional[VoiceNotification]:
        """Remember the message that told the user (its ``read_by`` closes it)."""
        with interprocess_lock(str(self.lock_path)):
            items = self._read()
            item = items.get(str(notification_id))
            if item is None:
                return None
            item.announced_at = utc_now()
            item.announce_chat_id = str(chat_id or "")
            item.announce_message_id = str(message_id or "")
            item.attempts += 1
            item.touch()
            items[item.notification_id] = item
            self._write(self._prune(items))
            return item

    def mark_delivered(
        self,
        notification_id: str,
        *,
        read_by: Optional[List[str]] = None,
        reason: str = "read",
    ) -> Optional[VoiceNotification]:
        """Close a notification because the user received the feedback."""
        with interprocess_lock(str(self.lock_path)):
            items = self._read()
            item = items.get(str(notification_id))
            if item is None:
                return None
            if item.delivered:
                return item
            users = [str(user) for user in (read_by or []) if str(user or "").strip()]
            if users:
                item.read_by = sorted({*item.read_by, *users})
            item.delivered_at = utc_now()
            item.touch()
            items[item.notification_id] = item
            self._write(self._prune(items))
            logger.info(
                "Voice notification '%s' delivered to the user (%s)", item.notification_id, reason
            )
            return item

    def mark_message_read(
        self, message_id: str, read_by: Optional[List[str]] = None
    ) -> List[VoiceNotification]:
        """Deliver every notification announced by ``message_id``."""
        if not message_id:
            return []
        delivered: List[VoiceNotification] = []
        for item in self.list_notifications(include_delivered=False, limit=MAX_NOTIFICATIONS):
            if item.announce_message_id != str(message_id):
                continue
            updated = self.mark_delivered(
                item.notification_id, read_by=read_by, reason="read_by"
            )
            if updated is not None:
                delivered.append(updated)
        return delivered


# ---------------------------------------------------------------------------
# Task stamping: tasks created by the assistant must report back
# ---------------------------------------------------------------------------


def stamp_task_notification(
    settings: Any,
    chat_id: str,
    *,
    chat_manager: Any = None,
    voice_session_id: str = "",
    voice_chat_id: str = "",
    user: str = "",
) -> Optional[Dict[str, Any]]:
    """Mark ``chat_id`` as created by the voice assistant.

    The stamp carries the ``codx_path`` of the project that owns the call: that
    is where the notification is written when the task finishes, so a task
    executed in another project still reports to the call's project.
    """
    chat_id = str(chat_id or "").strip()
    if not chat_id or settings is None:
        return None
    try:
        if chat_manager is None:
            from codx.junior.chat_manager import ChatManager

            chat_manager = ChatManager(settings=settings)
        chat = chat_manager.find_by_id(chat_id=chat_id)
        if chat is None:
            return None
        marker = {
            "codx_path": str(getattr(settings, "codx_path", "") or ""),
            "project_id": str(getattr(settings, "project_id", "") or ""),
            "project_name": str(getattr(settings, "project_name", "") or ""),
            "session_id": str(voice_session_id or ""),
            "chat_id": str(voice_chat_id or ""),
            "user": str(user or ""),
            "requested_at": utc_now(),
        }
        meta = dict(getattr(chat, "meta_data", None) or {})
        meta[VOICE_NOTIFY_KEY] = marker
        chat_manager.update_chat_metadata(chat, {"meta_data": meta})
        return marker
    except Exception as ex:  # noqa: BLE001 - a stamp must never break the call
        logger.debug("Could not stamp task '%s' for voice feedback: %s", chat_id, ex)
        return None


def task_summary(chat: Any, max_chars: int = 280) -> str:
    """Short, speakable preview of the last assistant message of ``chat``."""
    for message in reversed(getattr(chat, "messages", None) or []):
        if getattr(message, "hide", False) or getattr(message, "unsent", False):
            continue
        if getattr(message, "role", "") != "assistant":
            continue
        text = " ".join(str(getattr(message, "content", "") or "").split())
        if text:
            return text[: max(20, int(max_chars))]
    return ""


def notify_task_finished(
    settings: Any,
    chat: Any,
    *,
    chat_manager: Any = None,
    status: str = "",
    summary: str = "",
    error: str = "",
) -> Optional[VoiceNotification]:
    """Queue the feedback of a stamped task once its run has finished.

    No stamp, no notification: only the tasks the assistant created (and told
    the user it would report back about) are announced.
    """
    if chat is None:
        return None
    marker = (getattr(chat, "meta_data", None) or {}).get(VOICE_NOTIFY_KEY)
    if not isinstance(marker, dict) or not marker:
        return None
    try:
        codx_path = str(marker.get("codx_path") or getattr(settings, "codx_path", "") or "")
        store = (
            VoiceNotificationStore.for_codx_path(codx_path)
            if codx_path
            else VoiceNotificationStore.for_settings(settings)
        )
    except Exception as ex:  # noqa: BLE001 - a store problem must never fail a run
        logger.debug("Voice notification store unavailable: %s", ex)
        return None

    task_status = str(status or getattr(chat, "status", "") or "")
    notification = store.enqueue(
        chat_id=str(getattr(chat, "id", "") or ""),
        chat_name=str(getattr(chat, "name", "") or ""),
        project_id=str(marker.get("project_id") or ""),
        board=str(getattr(chat, "board", "") or ""),
        column=str(getattr(chat, "column", "") or ""),
        status=task_status,
        summary=summary or task_summary(chat),
        error=error,
        voice_session_id=str(marker.get("session_id") or ""),
        voice_chat_id=str(marker.get("chat_id") or ""),
        user=str(marker.get("user") or ""),
    )
    if notification is not None and chat_manager is not None:
        # Leave a trace on the card so an operator can see the feedback fired.
        try:
            stored = chat_manager.find_by_id(chat_id=str(getattr(chat, "id", ""))) or chat
            meta = dict(getattr(stored, "meta_data", None) or {})
            marker = dict(meta.get(VOICE_NOTIFY_KEY) or {})
            marker.update(
                {
                    "notified_at": notification.updated_at,
                    "notification_id": notification.notification_id,
                }
            )
            meta[VOICE_NOTIFY_KEY] = marker
            chat_manager.update_chat_metadata(stored, {"meta_data": meta})
        except Exception as ex:  # noqa: BLE001 - best effort bookkeeping
            logger.debug("Could not record the notification on task '%s': %s", chat.id, ex)
    return notification


# ---------------------------------------------------------------------------
# Announcement copy
# ---------------------------------------------------------------------------


def _status_label(notification: VoiceNotification) -> str:
    return (notification.status or "").strip() or "done"


def notification_text(
    notification: VoiceNotification, language: Optional[str] = None
) -> str:
    """One short, speakable sentence per notification."""
    family = _language_family(language)
    name = notification.chat_name or notification.chat_id or "the task"
    status = _status_label(notification)
    summary = " ".join(str(notification.summary or "").split())
    if family == "es":
        text = f"Mientras no estabas terminé la tarea «{name}» ({status})."
        if summary:
            text += f" {summary}"
        return text + " ¿La has recibido? Dime si quieres que te la lea o que la descarte."
    text = f"While you were away I finished the task “{name}” ({status})."
    if summary:
        text += f" {summary}"
    return text + " Did you get it? Tell me if you want me to read it or drop it."


def notifications_text(
    notifications: List[VoiceNotification], language: Optional[str] = None
) -> str:
    """Spoken announcement of the whole pending queue."""
    items = [item for item in (notifications or []) if item is not None]
    if not items:
        return ""
    if len(items) == 1:
        return notification_text(items[0], language)
    family = _language_family(language)
    if family == "es":
        header = f"Mientras no estabas terminé {len(items)} tareas:"
        body = " ".join(
            f"«{item.chat_name or item.chat_id}» ({_status_label(item)})." for item in items
        )
        return (
            f"{header} {body} ¿Las has recibido? Dime cuáles quieres que te lea o "
            "si las descarto."
        )
    header = f"While you were away I finished {len(items)} tasks:"
    body = " ".join(
        f"“{item.chat_name or item.chat_id}” ({_status_label(item)})." for item in items
    )
    return f"{header} {body} Did you get them? Tell me which ones to read or drop."


def acknowledge_message_read(
    settings: Any, message: Any, read_by: Optional[List[str]] = None
) -> List[VoiceNotification]:
    """Close the notifications announced by ``message`` (``read_by`` fired).

    Called by the chat API when a message is marked as seen: ``read_by`` is the
    evidence the user actually received the feedback, so the assistant does not
    repeat it on the next call.
    """
    meta = getattr(message, "meta_data", None) or {}
    record = meta.get(VOICE_NOTIFICATION_KEY)
    if not record:
        return []
    if isinstance(record, dict):
        ids = record.get("notification_ids") or []
    elif isinstance(record, (list, tuple)):
        ids = list(record)
    else:
        ids = [record]
    ids = [str(item) for item in ids if str(item or "").strip()]
    if not ids:
        return []
    users = [str(user) for user in (read_by or []) if str(user or "").strip()]
    try:
        store = VoiceNotificationStore.for_settings(settings)
    except Exception as ex:  # noqa: BLE001 - the chat write already succeeded
        logger.debug("Cannot close voice notifications: %s", ex)
        return []
    delivered = []
    for notification_id in ids:
        updated = store.mark_delivered(
            notification_id, read_by=users, reason="read_by"
        )
        if updated is not None:
            delivered.append(updated)
    return delivered
