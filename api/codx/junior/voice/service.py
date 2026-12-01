"""Business operations of the voice conversation mode.

The service owns the interactions that are more than storage:

* attach a call to a chat (new, continue or resume),
* move a running call to another chat and tell both chats about the move,
* end a call,
* mirror the call state into ``Chat.meta_data['voice_session']`` so the chat
  header/sidebar can show it without reading the voice store.

The conversation itself is NEVER copied here: utterances remain normal chat
messages (``Message.meta_data['voice']`` marks the spoken ones). The notice
messages created on switch/end are ordinary assistant messages with a
``voice_notice`` marker, so they are visible in the transcript and part of the
context the model sees afterwards.

Everything is synchronous and receives the request's ``CODXJuniorSession``, so
the API router is a thin layer and the tests can drive the service with a fake
session.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Tuple

from codx.junior.db import ROLE_ASSISTANT, Chat, Message
from codx.junior.voice.model import (
    VoiceSession,
    VoiceLanguageRequest,
    VoiceSessionCreateRequest,
    VoiceSessionEndRequest,
    VoiceSessionStatus,
    VoiceSessionSwitchRequest,
    VoiceTurnRecord,
)
from codx.junior.voice.notifications import (
    VOICE_NOTIFICATION_KEY,
    VoiceNotificationStore,
    notifications_text,
)
from codx.junior.voice.store import VoiceSessionStore

logger = logging.getLogger(__name__)

VOICE_META_KEY = "voice_session"
VOICE_NOTICE_KEY = "voice_notice"
VOICE_USER = "codx-junior"

START_NOTICE = (
    "codx-junior assistant is listening. Ask about your projects, task status, "
    "settings or support, and I will answer in short turns. Speak naturally: I "
    "stop talking as soon as you do. Everything we say is kept in this chat."
)
RESUME_NOTICE = "Voice call resumed in this chat. I am listening again."
END_NOTICE = "Voice call ended. The conversation stays in this chat."

#: Localized notice text. The assistant must speak the user's language, and the
#: notice is a normal chat message the user reads (and may hear through a
#: screen reader). English and Spanish are native; other locales fall back to
#: English until they get a translation.
NOTICES = {
    "en": {"started": START_NOTICE, "resumed": RESUME_NOTICE, "ended": END_NOTICE},
    "es": {
        "started": (
            "El asistente de codx-junior está escuchando. Pregunta por tus "
            "proyectos, el estado de las tareas, la configuración o la ayuda, y "
            "responderé en turnos cortos. Habla con naturalidad: callo en cuanto "
            "empiezas a hablar. Todo lo que digamos queda en este chat."
        ),
        "resumed": "Llamada reanudada en este chat. Vuelvo a escuchar.",
        "ended": "Llamada finalizada. La conversación queda en este chat.",
    },
}


def _language_family(language: Optional[str]) -> str:
    """Return the ISO-639-1 base of a locale (``es-ES`` -> ``es``)."""
    value = str(language or "").strip().lower().replace("_", "-")
    return value.split("-")[0] if value else "en"


def notice_for(language: Optional[str], key: str) -> str:
    """Return the localized call notice for *language* / *key*."""
    family = _language_family(language)
    return (
        NOTICES.get(family, {}).get(key)
        or NOTICES["en"].get(key)
        or ""
    )


class VoiceConversationService:
    """Voice session operations for one project session."""

    def __init__(self, session, store: Optional[VoiceSessionStore] = None):
        self.session = session
        self.settings = getattr(session, "settings", None)
        if store is None:
            store = VoiceSessionStore.for_settings(self.settings)
        self.store = store
        try:
            self.notifications = VoiceNotificationStore.for_settings(self.settings)
        except Exception:  # noqa: BLE001 - feedback is best effort, the call is not
            logger.debug("Voice notifications are unavailable", exc_info=True)
            self.notifications = None

    # ------------------------------------------------------------------ helpers
    def _resolve_session(self, owner_project_id: Optional[str] = None):
        """Return the session whose project owns ``owner_project_id``."""
        if not owner_project_id:
            return self.session
        current = getattr(self.settings, "project_id", None)
        if owner_project_id == current:
            return self.session
        try:
            return self.session.switch_project(project_id=owner_project_id)
        except Exception:  # noqa: BLE001 - fall back to the request project
            logger.debug(
                "Could not switch to project '%s' for voice chat", owner_project_id
            )
            return self.session

    def _manager(self, owner_project_id: Optional[str] = None):
        return self._resolve_session(owner_project_id).get_chat_manager()

    def _find_chat(
        self,
        chat_id: str,
        owner_project_id: Optional[str] = None,
        required: bool = True,
    ) -> Optional[Chat]:
        if not chat_id:
            if required:
                raise ValueError("chat_id is required")
            return None
        chat = self._manager(owner_project_id).find_by_id(chat_id=str(chat_id))
        if chat is None and required:
            raise ValueError(f"chat '{chat_id}' not found")
        return chat

    @staticmethod
    def _chat_name(chat: Optional[Chat], fallback: str = "") -> str:
        if chat is None:
            return fallback
        return (chat.name or fallback or chat.id or "chat").strip()

    def get_session_chat(self, session_id: str) -> Tuple[VoiceSession, Optional[Chat]]:
        """Return one session and the chat it is currently talking to.

        The pair is used by the fluent conversation service: the session owns
        the call state (language, profile override, counters) and the chat owns
        the transcript. Raises ``VoiceSessionNotFound`` for an unknown id.

        :param session_id: Voice session id.
        :return: ``(session, chat)``; ``chat`` is ``None`` when it was deleted.
        """
        session = self.store.get(session_id, required=True)
        chat = self._find_chat(
            session.chat_id,
            session.owner_project_id,
            required=False,
        )
        return session, chat

    def _meta_for(
        self,
        session: VoiceSession,
        status: str,
        moved_to: Optional[Dict[str, str]] = None,
        moved_from: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "session_id": session.session_id,
            "status": status,
            "chat_id": session.chat_id,
            "language": session.language,
            "started_at": session.created_at,
            "updated_at": session.updated_at,
        }
        if moved_to:
            payload["moved_to"] = moved_to
        if moved_from:
            payload["moved_from"] = moved_from
        return payload

    def _set_chat_voice_meta(
        self,
        chat: Chat,
        session: VoiceSession,
        status: str,
        moved_to: Optional[Dict[str, str]] = None,
        moved_from: Optional[Dict[str, str]] = None,
    ) -> Chat:
        """Mirror the session state into the chat metadata (best effort)."""
        if chat is None:
            return chat
        manager = self._manager(chat.owner_project_id or chat.project_id)
        stored = manager.find_by_id(chat_id=chat.id) or chat
        meta = dict(stored.meta_data or {})
        meta[VOICE_META_KEY] = self._meta_for(
            session, status, moved_to=moved_to, moved_from=moved_from
        )
        try:
            return manager.update_chat_metadata(stored, {"meta_data": meta})
        except Exception as ex:  # noqa: BLE001 - the call must survive metadata issues
            logger.warning(
                "Could not mirror voice session '%s' into chat '%s': %s",
                session.session_id,
                chat.id,
                ex,
            )
            return stored

    def _add_notice(
        self,
        chat: Chat,
        session: VoiceSession,
        text: str,
        notice: str,
    ) -> Optional[Message]:
        """Persist a visible assistant notice in ``chat`` (best effort)."""
        if chat is None:
            return None
        manager = self._manager(chat.owner_project_id or chat.project_id)
        stored = manager.find_by_id(chat_id=chat.id)
        if stored is None:
            return None
        message = Message(
            role=ROLE_ASSISTANT,
            content=text,
            user=VOICE_USER,
            done=True,
            meta_data={
                "voice_session_id": session.session_id,
                VOICE_NOTICE_KEY: notice,
            },
        )
        try:
            manager.add_message(chat=stored, message=message)
            session.add_message_ids(message.doc_id)
            self.store.add_message_ids(session.session_id, message.doc_id)
            return message
        except Exception as ex:  # noqa: BLE001 - a notice is never worth a 500
            logger.warning(
                "Could not add voice notice to chat '%s': %s", chat.id, ex
            )
            return None

    # ---------------------------------------------------------- notifications
    def pending_notifications(self, limit: int = 20) -> list:
        """Undelivered feedback the assistant still owes the user."""
        if self.notifications is None:
            return []
        return [
            item.model_dump(mode="json")
            for item in self.notifications.pending(limit=limit)
        ]

    def list_notifications(
        self, include_delivered: bool = False, limit: int = 50
    ) -> list:
        """Feedback queue of the project (delivered items only when asked)."""
        if self.notifications is None:
            return []
        return [
            item.model_dump(mode="json")
            for item in self.notifications.list_notifications(
                include_delivered=include_delivered, limit=limit
            )
        ]

    def pending_feedback(self, limit: int = 50) -> dict:
        """Pending feedback grouped by the task it talks about.

        This is the same queue the call announces, reduced to the identity of
        the tasks it refers to, so a board card or a task row can show a
        "feedback pending" chip without loading the whole spoken copy.
        """
        notifications = self.list_notifications(
            include_delivered=False, limit=limit
        )
        chat_ids: List[str] = []
        tasks = []
        for item in notifications:
            chat_id = str(item.get("chat_id") or "")
            if chat_id and chat_id not in chat_ids:
                chat_ids.append(chat_id)
            tasks.append(
                {
                    "chat_id": chat_id,
                    "chat_name": item.get("chat_name") or "",
                    "status": item.get("status") or "",
                    "summary": item.get("summary") or "",
                    "created_at": item.get("created_at") or "",
                    "announced": bool(item.get("announce_message_id")),
                }
            )
        return {"chat_ids": chat_ids, "tasks": tasks, "count": len(tasks)}

    def _reconcile_notifications(self, chat: Optional[Chat]) -> list:
        """Close what the user already read and return what is still owed.

        The announcement is a normal assistant message, so the UI fills its
        ``read_by`` when the user sees it. A non-empty ``read_by`` is the proof
        the feedback reached the user and closes the notification; a message
        nobody read is returned so it is told again.
        """
        if self.notifications is None:
            return []
        messages: Dict[str, Message] = {}
        if chat is not None:
            manager = self._manager(chat.owner_project_id or chat.project_id)
            stored = manager.find_by_id(chat_id=chat.id) or chat
            messages = {
                str(message.doc_id): message
                for message in (stored.messages or [])
                if message.doc_id
            }
        pending = []
        for item in self.notifications.pending(limit=50):
            if not item.announced:
                pending.append(item)
                continue
            message = messages.get(str(item.announce_message_id))
            if message is None:
                # Announced in another chat (or the message is gone): tell it again.
                pending.append(item)
                continue
            read_by = [str(user) for user in (getattr(message, "read_by", None) or [])]
            if read_by:
                self.notifications.mark_delivered(
                    item.notification_id, read_by=read_by, reason="read_by"
                )
                continue
            pending.append(item)
        return pending

    def announce_notifications(
        self, chat: Optional[Chat], session: Optional[VoiceSession] = None
    ) -> dict:
        """Tell the user, in ``chat``, everything the assistant still owes them.

        The announcement is persisted as an assistant message carrying the
        notification ids in its metadata: the client speaks it, the transcript
        keeps the record and the message's ``read_by`` later closes the loop.
        """
        empty = {"notifications": [], "announced": [], "notice": "", "message_id": ""}
        if chat is None or self.notifications is None:
            return empty
        pending = self._reconcile_notifications(chat)
        if not pending:
            return empty
        language = getattr(session, "language", "") or "en"
        text = notifications_text(pending, language)
        manager = self._manager(chat.owner_project_id or chat.project_id)
        stored = manager.find_by_id(chat_id=chat.id) or chat
        message = Message(
            role=ROLE_ASSISTANT,
            content=text,
            user=VOICE_USER,
            done=True,
            meta_data={
                "voice_session_id": getattr(session, "session_id", "") or "",
                VOICE_NOTIFICATION_KEY: {
                    "notification_ids": [item.notification_id for item in pending],
                },
            },
        )
        payload = {
            "notifications": [item.model_dump(mode="json") for item in pending],
            "notice": text,
            "message_id": "",
        }
        try:
            manager.add_message(chat=stored, message=message)
        except Exception as ex:  # noqa: BLE001 - the call must survive
            logger.warning(
                "Could not announce voice notifications in chat '%s': %s", chat.id, ex
            )
            return {**payload, "announced": []}
        announced = []
        for item in pending:
            updated = self.notifications.mark_announced(
                item.notification_id,
                chat_id=str(chat.id),
                message_id=str(message.doc_id or ""),
            )
            announced.append(updated.notification_id if updated else item.notification_id)
        return {
            **payload,
            "announced": announced,
            "message_id": str(message.doc_id or ""),
        }

    def announce_session_notifications(self, session_id: str) -> dict:
        """Announce the pending feedback inside an open call."""
        session, chat = self.get_session_chat(session_id)
        if chat is None:
            raise ValueError(f"chat '{session.chat_id}' not found")
        result = self.announce_notifications(chat, session)
        result["session"] = session.model_dump(mode="json")
        return result

    @staticmethod
    def serialize_chat(chat: Optional[Chat]) -> Optional[dict]:
        """Return the compact chat summary the voice client needs.

        The call responses are frequent (start/switch/get) and the chat can be
        huge (messages, base64 attachments). The conversation is loaded by the
        client with the normal chat endpoint, so only identity/metadata is
        returned here; drafts therefore never leave the server either.
        """
        if chat is None:
            return None
        fields = (
            "id",
            "doc_id",
            "name",
            "description",
            "owner_project_id",
            "project_id",
            "parent_id",
            "root_id",
            "mode",
            "status",
            "board",
            "column",
            "meta_data",
            "created_at",
            "updated_at",
        )
        summary = {}
        for field in fields:
            value = getattr(chat, field, None)
            if hasattr(value, "model_dump"):
                value = value.model_dump(mode="json")
            summary[field] = value
        return summary

    # ------------------------------------------------------------------ start
    def start_session(
        self, payload: VoiceSessionCreateRequest
    ) -> Tuple[dict, VoiceSession, bool]:
        """Create, continue or resume the call of ``payload.chat_id``.

        Returns:
            ``(response, session, created)`` where ``response`` is ready for the
            HTTP layer (session + serialized chat + notice text).
        """
        chat = self._find_chat(payload.chat_id, payload.owner_project_id)
        if getattr(chat, "harness", None) or getattr(chat, "external_source", None):
            raise ValueError(
                "this task is executed by an external harness: its transcript is "
                "read-only, so a voice call cannot run here"
            )
        title = (payload.title or self._chat_name(chat)).strip()
        before = self.store.get(payload.session_id) if payload.session_id else None
        resumed = bool(before and before.status == VoiceSessionStatus.ENDED)
        meta = dict(payload.meta or {})
        if payload.profile:
            meta["profile"] = payload.profile

        session, created = self.store.create_or_resume(
            chat_id=chat.id,
            owner_project_id=payload.owner_project_id or chat.owner_project_id,
            language=payload.language,
            title=title,
            session_id=payload.session_id,
            project_id=chat.project_id,
            meta=meta,
        )
        if payload.language:
            session.language = payload.language
        chat = self._set_chat_voice_meta(chat, session, "active")

        notice = None
        if payload.announce and created:
            notice = notice_for(session.language, "started")
            self._add_notice(chat, session, notice, "started")
        elif payload.announce and resumed:
            notice = notice_for(session.language, "resumed")
            self._add_notice(chat, session, notice, "resumed")
        # Refresh: the notice/meta writes changed the persisted chat.
        chat = self._find_chat(chat.id, required=False) or chat

        # Feedback owed to the user: a task the assistant created finished while
        # the call was closed. Announcing it here is what makes the assistant
        # ask the user about it as soon as the call starts again; anything the
        # user already read (``read_by``) is closed instead of repeated.
        pending = []
        if getattr(payload, "announce", True):
            announced = self.announce_notifications(chat, session)
            pending = announced.get("notifications") or []
            if announced.get("notice"):
                chat = self._find_chat(chat.id, required=False) or chat
                notice = (
                    f"{notice} {announced['notice']}".strip()
                    if notice
                    else announced["notice"]
                )

        response = {
            "session": session.model_dump(mode="json"),
            "chat": self.serialize_chat(chat),
            "created": created,
            "resumed": resumed,
            "notice": notice,
            "notifications": pending,
        }
        return response, session, created

    # ----------------------------------------------------------------- switch
    def switch_session(
        self,
        session_id: str,
        payload: VoiceSessionSwitchRequest,
    ) -> dict:
        """Move an active call to another chat, telling both chats."""
        session = self.store.get(session_id, required=True)
        if not session.is_active:
            raise ValueError("voice session is not active")
        target = self._find_chat(payload.chat_id)
        if getattr(target, "harness", None) or getattr(target, "external_source", None):
            raise ValueError(
                "the destination task is executed by an external harness: its "
                "transcript is read-only, so the call cannot move there"
            )
        if target.id == session.chat_id:
            return {
                "session": session.model_dump(mode="json"),
                "chat": self.serialize_chat(target),
                "previous_chat_id": session.chat_id,
                "notice": f"The call is already in “{self._chat_name(target)}”.",
                "switched": False,
            }

        source = self._find_chat(session.chat_id, required=False)
        source_name = self._chat_name(source, "the previous chat")
        target_name = self._chat_name(target)
        session = self.store.switch(
            session_id=session.session_id,
            chat_id=target.id,
            chat_name=target_name,
        )

        moved_to = {"chat_id": target.id, "name": target_name}
        moved_from = {"chat_id": source.id if source else "", "name": source_name}
        target = self._set_chat_voice_meta(
            target,
            session,
            "active",
            moved_from=moved_from,
        )
        if source is not None:
            source = self._set_chat_voice_meta(
                source,
                session,
                "switched",
                moved_to=moved_to,
            )

        reason = (payload.reason or "").strip()
        target_notice = f"Voice conversation switched here from “{source_name}”."
        if reason:
            target_notice += f" Reason: {reason}."
        source_notice = f"Voice conversation moved to “{target_name}”."
        if payload.announce:
            self._add_notice(target, session, target_notice, "switch_target")
            if source is not None:
                self._add_notice(source, session, source_notice, "switch_source")
        return {
            "session": session.model_dump(mode="json"),
            "chat": self.serialize_chat(target),
            "previous_chat_id": source.id if source else None,
            "notice": target_notice,
            "switched": True,
        }

    # --------------------------------------------------------------- language
    def set_language(self, session_id: str, payload: VoiceLanguageRequest) -> dict:
        """Change the language of a call and mirror it into the chat metadata."""
        session = self.store.set_language(session_id, payload.language)
        chat = self._find_chat(session.chat_id, required=False)
        if chat is not None:
            chat = self._set_chat_voice_meta(
                chat,
                session,
                "active" if session.is_active else "ended",
            )
        return {"session": session.model_dump(mode="json"), "chat": self.serialize_chat(chat)}

    # -------------------------------------------------------------------- end
    def end_session(self, session_id: str, payload: VoiceSessionEndRequest) -> dict:
        session = self.store.get(session_id, required=True)
        was_active = session.is_active
        session = self.store.end(session.session_id, reason=payload.reason)
        chat = self._find_chat(session.chat_id, required=False)
        if chat is not None:
            chat = self._set_chat_voice_meta(chat, session, "ended")
            if payload.announce and was_active:
                self._add_notice(
                    chat, session, notice_for(session.language, "ended"), "ended"
                )
            chat = self._find_chat(chat.id, required=False) or chat
        return {
            "session": session.model_dump(mode="json"),
            "chat": self.serialize_chat(chat),
            "notice": (
                notice_for(session.language, "ended")
                if payload.announce and was_active
                else None
            ),
        }

    # ------------------------------------------------------------------ turns
    def record_turn(self, session_id: str, payload: VoiceTurnRecord) -> dict:
        session = self.store.record_turn(
            session_id=session_id,
            user_message_id=payload.user_message_id,
            assistant_message_id=payload.assistant_message_id,
            user_text=payload.user_text,
            assistant_text=payload.assistant_text,
            at=payload.at,
        )
        return {"session": session.model_dump(mode="json")}

    # ------------------------------------------------------------------- read
    def get_session(self, session_id: str) -> dict:
        session = self.store.get(session_id, required=True)
        chat = self._find_chat(session.chat_id, required=False)
        return {
            "session": session.model_dump(mode="json"),
            "chat": self.serialize_chat(chat),
        }

    def list_sessions(
        self,
        status: Optional[str] = None,
        chat_id: Optional[str] = None,
        limit: int = 20,
    ) -> list:
        return [
            session.model_dump(mode="json")
            for session in self.store.list_sessions(
                status=status, chat_id=chat_id, limit=limit
            )
        ]
