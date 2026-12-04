"""
Summary and pinned resources of a Messenger channel.

The manager owns the only two operations a channel exposes on top of its
messages, and keeps them on the chat document itself (``Chat.summary`` and
``Chat.linked_resources``) so the channel section, the REST API and the
assistant tools all read and write the same thing:

    * the **summary** — written by the platform (``auto``), by the assistant
      (``ai``) or by a person (``user``);
    * the **linked resources** — files, URLs and codx-junior resources such as
      a co-working session, a calendar event, a meeting or another chat.

Nothing here talks HTTP: :mod:`codx.junior.api.channels` and
:mod:`codx.junior.tools.channel_tools` are thin adapters over this class, which
is what makes the behaviour testable with a real :class:`ChatManager` on a
temporary project.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.channels.model import (
    MAX_RESOURCES,
    MAX_SUMMARY_CHARS,
    MAX_TITLE_CHARS,
    RESOURCE_KINDS,
    SUMMARY_SOURCES,
    ChannelResource,
    default_title,
    kind_icon,
    normalize_kind,
    normalize_source,
)

logger = logging.getLogger(__name__)


class ChannelError(ValueError):
    """A channel request that cannot be applied (unknown chat, bad resource)."""


def _now() -> str:
    """Current instant as an ISO string (second resolution)."""
    return datetime.now().isoformat(timespec="seconds")


def _message_time(message: Any) -> str:
    """Best timestamp of a message (fallback to its creation time)."""
    return str(
        getattr(message, "updated_at", "")
        or getattr(message, "created_at", "")
        or ""
    )


#: Resource kinds that point at a task (a kanban chat): their chip carries the
#: live state of that task instead of a frozen label.
TASK_KINDS: Tuple[str, ...] = ("task", "chat")

#: Human label of each board status, mirrored by the client task lists.
STATUS_LABELS: Dict[str, str] = {
    "todo": "To do",
    "doing": "In progress",
    "onhold": "On hold",
    "done": "Done",
    "rejected": "Rejected",
}


def _snippet(value: Any, max_chars: int = 120) -> str:
    """One-line excerpt of a message content."""
    return " ".join(str(value or "").split())[:max_chars]


class ChannelManager:
    """
    Read and write the summary and the pinned resources of a channel chat.

    Args:
        chat_manager: The project :class:`~codx.junior.chat_manager.ChatManager`
            the channel lives in.
        settings: Optional project settings (used to resolve project paths).
    """

    def __init__(self, chat_manager: Any, *, settings: Any = None) -> None:
        self.chat_manager = chat_manager
        self.settings = settings

    # ---------------------------------------------------------------------
    # Chat access
    # ---------------------------------------------------------------------
    def get(self, chat_id: Optional[str]) -> Any:
        """Return the chat with *chat_id*, or ``None`` when it does not exist."""
        if not chat_id or self.chat_manager is None:
            return None
        try:
            return self.chat_manager.find_by_id(str(chat_id))
        except Exception as ex:  # noqa: BLE001 - a broken card must not 500
            logger.warning("Channel: could not load chat '%s': %s", chat_id, ex)
            return None

    def require(self, chat_id: Optional[str]) -> Any:
        """Return the chat with *chat_id* or raise :class:`ChannelError`."""
        chat = self.get(chat_id)
        if chat is None:
            raise ChannelError(f"Chat '{chat_id}' not found")
        return chat

    def _save(self, chat: Any) -> Any:
        """Persist the chat metadata, preserving its messages.

        Stamps ``channel_updated_at`` first: it is the watermark that tells a
        later full write of a stale chat snapshot (the assistant saving its
        in-memory conversation) that its summary/resources are OLDER than the
        stored ones, so the pin or the summary the user just made survives.
        """
        if hasattr(chat, "channel_updated_at"):
            # Microsecond precision: two channel writes in the same second must
            # still order against a snapshot taken in between.
            chat.channel_updated_at = datetime.now().isoformat(timespec="microseconds")
        if self.chat_manager is None:
            return chat
        return self.chat_manager.save_chat(chat=chat, chat_only=True)

    # ---------------------------------------------------------------------
    # Resources
    # ---------------------------------------------------------------------
    def resources(self, chat: Any) -> List[ChannelResource]:
        """Pinned resources of *chat* (never ``None``)."""
        return list(getattr(chat, "linked_resources", None) or [])

    def resource_payload(self, resource: ChannelResource) -> Dict[str, Any]:
        """
        Serialise one pinned resource for the REST API and the tools.

        A ``task``/``chat`` resource is a LINK to a codx-junior task, so beyond
        the stored chip it also carries the LIVE state of that task: its name,
        its board status and when its last message was written. The client
        renders the chip with those values and reloads this payload when the
        task changes (socket events), which is what keeps the link honest
        instead of frozen at pin time.

        Args:
            resource: The pinned resource.

        Returns:
            The ``to_payload()`` mapping, enriched for task-like kinds.
        """
        payload = resource.to_payload()
        if resource.kind not in TASK_KINDS:
            return payload
        task = self._task_chat(resource.target)
        if task is None:
            payload["task_missing"] = True
            return payload
        status = str(getattr(task, "status", "") or "todo").strip().lower()
        messages = list(getattr(task, "messages", None) or [])
        last = messages[-1] if messages else None
        payload.update(
            {
                "task_name": str(getattr(task, "name", "") or "").strip(),
                "task_status": status,
                "task_status_label": STATUS_LABELS.get(status, status.replace("_", " ").title()),
                "task_last_message_at": _message_time(last) if last is not None else "",
                "task_last_message_from": str(getattr(last, "role", "") or ""),
            }
        )
        return payload

    def _task_chat(self, chat_id: str) -> Any:
        """Return the chat of a task id, or ``None`` when it cannot be read."""
        value = str(chat_id or "").strip()
        if not value:
            return None
        try:
            return self.get(value)
        except Exception:  # noqa: BLE001 - a stale pin must never break the section
            logger.debug("channel resource: cannot resolve task '%s'", value, exc_info=True)
            return None

    def find_resource(self, chat: Any, resource_id: str) -> Optional[ChannelResource]:
        """Return the resource with *resource_id* (or matching target)."""
        value = str(resource_id or "").strip()
        if not value:
            return None
        for resource in self.resources(chat):
            if resource.id == value or resource.target == value:
                return resource
        return None

    def link(
        self,
        chat: Any,
        kind: str,
        target: str,
        *,
        title: str = "",
        description: str = "",
        added_by: Optional[str] = None,
        save: bool = True,
    ) -> ChannelResource:
        """
        Pin a resource to *chat*.

        Pinning the same ``(kind, target)`` twice updates the existing entry
        instead of duplicating it, so a user can rename a chip.

        Args:
            chat: The channel chat (mutated in place).
            kind: Resource kind, aliases accepted (see ``RESOURCE_KINDS``).
            target: Path, URL or codx-junior id.
            title: Optional label; derived from the target when empty.
            description: Optional one-line note.
            added_by: Who pins it (username or ``codx-junior``).
            save: Persist the chat (``False`` for a batched write).

        Returns:
            The pinned (or updated) resource.

        Raises:
            ChannelError: Unknown kind, empty target or a full channel.
        """
        canonical = normalize_kind(kind)
        if canonical not in RESOURCE_KINDS:
            raise ChannelError(
                f"Unknown resource kind '{kind}'. Use one of: "
                + ", ".join(RESOURCE_KINDS)
            )
        value = self._normalize_target(canonical, target)
        resources = self.resources(chat)

        existing = next(
            (item for item in resources if item.matches(canonical, value)), None
        )
        if existing is not None:
            existing.title = (" ".join(str(title).split())[:MAX_TITLE_CHARS]) or existing.title
            if description:
                existing.description = " ".join(str(description).split())[:500]
            if added_by:
                existing.added_by = str(added_by)[:120]
            if save:
                self._save(chat)
            return existing

        if len(resources) >= MAX_RESOURCES:
            raise ChannelError(
                f"Channel '{getattr(chat, 'name', '') or chat.id}' already has "
                f"{MAX_RESOURCES} pinned resources; unlink one first."
            )

        resource = ChannelResource(
            kind=canonical,
            target=value,
            title=title or default_title(canonical, value),
            description=description,
            added_by=added_by,
        )
        chat.linked_resources = resources + [resource]
        if save:
            self._save(chat)
        logger.info(
            "Channel '%s': pinned %s '%s'", getattr(chat, "id", ""), canonical, value
        )
        return resource

    def unlink(self, chat: Any, resource_id: str, *, save: bool = True) -> ChannelResource:
        """
        Remove a resource from *chat*.

        Args:
            chat: The channel chat (mutated in place).
            resource_id: Id of the resource (its target is accepted too).
            save: Persist the chat.

        Returns:
            The removed resource.

        Raises:
            ChannelError: The channel does not pin such a resource.
        """
        resources = self.resources(chat)
        removed = self.find_resource(chat, resource_id)
        if removed is None:
            raise ChannelError(
                f"Channel '{getattr(chat, 'name', '') or chat.id}' does not pin "
                f"'{resource_id}'"
            )
        chat.linked_resources = [item for item in resources if item.id != removed.id]
        if save:
            self._save(chat)
        logger.info(
            "Channel '%s': unpinned '%s'", getattr(chat, "id", ""), removed.target
        )
        return removed

    @staticmethod
    def _normalize_target(kind: str, target: Any) -> str:
        """Validate and normalize the target of a resource."""
        value = str(target or "").strip()
        if not value:
            raise ChannelError("A resource needs a target (path, URL or id)")
        if kind == "url":
            if "://" not in value:
                value = f"https://{value}"
            from urllib.parse import urlparse

            parsed = urlparse(value)
            if not parsed.netloc:
                raise ChannelError(f"'{target}' is not a valid URL")
        return value

    # ---------------------------------------------------------------------
    # Summary
    # ---------------------------------------------------------------------
    def stats(self, chat: Any) -> Dict[str, Any]:
        """
        Deterministic counters of the channel, used by the summary and the UI.

        Args:
            chat: The channel chat.

        Returns:
            Dict with ``messages``, ``participants``, ``resources``,
            ``last_activity_at`` and ``last_activity_by``.
        """
        messages = [
            message
            for message in (getattr(chat, "messages", None) or [])
            if not getattr(message, "hide", False)
        ]
        users = {u for u in (getattr(chat, "users", None) or []) if u}
        profiles = {p for p in (getattr(chat, "profiles", None) or []) if p}
        last = messages[-1] if messages else None
        return {
            "messages": len(messages),
            "participants": len(users | profiles),
            "resources": len(self.resources(chat)),
            "last_activity_at": _message_time(last) if last else "",
            "last_activity_by": str(
                (getattr(last, "user", "") or getattr(last, "role", "")) if last else ""
            ),
        }

    def auto_summary(self, chat: Any) -> str:
        """
        Build the automatic summary of a channel.

        Deterministic by design: no model call, so opening a channel is free
        and the same conversation always renders the same text. The assistant
        can replace it with a written summary through ``channel_summary``.

        Args:
            chat: The channel chat.

        Returns:
            A short Markdown-ish digest (never empty).
        """
        stats = self.stats(chat)
        name = str(getattr(chat, "name", "") or "").strip() or "this channel"
        lines = [
            f"#{name} — {stats['messages']} message(s) · "
            f"{stats['participants']} participant(s) · "
            f"{stats['resources']} pinned resource(s)"
        ]

        messages = [
            message
            for message in (getattr(chat, "messages", None) or [])
            if not getattr(message, "hide", False)
        ]
        if stats["last_activity_at"]:
            who = stats["last_activity_by"] or "somebody"
            lines.append(f"Last activity: {who} · {stats['last_activity_at']}")

        # Who is talking: the two most active human participants.
        counters: Dict[str, int] = {}
        for message in messages:
            user = getattr(message, "user", "") or ""
            if user and getattr(message, "role", "") == "user":
                counters[user] = counters.get(user, 0) + 1
        if counters:
            top = sorted(counters.items(), key=lambda item: (-item[1], item[0]))[:2]
            lines.append(
                "Most active: " + ", ".join(f"{user} ({count})" for user, count in top)
            )

        # The latest human messages are the best "what are we talking about".
        recent = [
            message
            for message in messages
            if getattr(message, "role", "") == "user"
            and not getattr(message, "hide", False)
            and _snippet(getattr(message, "content", ""))
        ][-3:]
        for message in recent:
            author = getattr(message, "user", "") or "user"
            lines.append(f"- {author}: {_snippet(getattr(message, 'content', ''))}")

        resources = self.resources(chat)
        if resources:
            lines.append(
                "Pinned: "
                + ", ".join(f"{item.label} ({item.kind})" for item in resources[:5])
                + (" …" if len(resources) > 5 else "")
            )
        elif stats["messages"] == 0:
            lines.append("No messages yet — pin the resources this channel is about.")
        else:
            lines.append("No resources pinned yet.")
        return "\n".join(lines)[:MAX_SUMMARY_CHARS]

    def summary(self, chat: Any) -> Dict[str, Any]:
        """
        Return the summary of *chat* with its provenance.

        Returns:
            ``{text, source, updated_at, stale, stats}``. ``stale`` is True when
            an assistant/user summary is older than the last activity (the
            client offers a refresh).
        """
        text = str(getattr(chat, "summary", "") or "").strip()
        source = normalize_source(getattr(chat, "summary_source", ""))
        updated_at = str(getattr(chat, "summary_updated_at", "") or "")
        stats = self.stats(chat)
        last_activity = stats["last_activity_at"] or ""
        stale = bool(
            text
            and source != "auto"
            and last_activity
            and (not updated_at or last_activity > updated_at)
        )
        if not text:
            text = self.auto_summary(chat)
            source = "auto"
        return {
            "text": text,
            "source": source,
            "updated_at": updated_at,
            "stale": stale,
            "stats": stats,
        }

    def refresh(self, chat: Any, *, force: bool = False, save: bool = True) -> Dict[str, Any]:
        """
        Regenerate the automatic summary of *chat*.

        An assistant/user summary is preserved unless *force* is set: the
        channel keeps what a human or the assistant wrote instead of silently
        replacing it with the generated one.

        Args:
            chat: The channel chat (mutated in place).
            force: Replace a written summary too.
            save: Persist the chat.

        Returns:
            The summary payload (see :meth:`summary`).
        """
        source = normalize_source(getattr(chat, "summary_source", ""))
        if source != "auto" and not force:
            current = self.summary(chat)
            current["refreshed"] = False
            return current
        text = self.auto_summary(chat)
        # The section is refreshed on every read of an automatic summary: only
        # write the document when the generated text really changed, otherwise
        # a plain GET would rewrite the chat file (and its watermark) forever.
        changed = text != str(getattr(chat, "summary", "") or "")
        chat.summary = text
        chat.summary_source = "auto"
        if changed:
            chat.summary_updated_at = _now()
        if save and changed:
            self._save(chat)
        payload = self.summary(chat)
        payload["refreshed"] = True
        return payload

    def set_summary(
        self,
        chat: Any,
        text: Any,
        *,
        source: str = "ai",
        author: Optional[str] = None,
        save: bool = True,
    ) -> Dict[str, Any]:
        """
        Replace the summary of *chat* with *text*.

        Args:
            chat: The channel chat (mutated in place).
            text: New summary. An empty value restores the automatic one.
            source: ``ai`` (assistant, default) or ``user``.
            author: Who wrote it (kept in the log line, not in the summary).
            save: Persist the chat.

        Returns:
            The summary payload (see :meth:`summary`).
        """
        value = str(text or "").strip()
        if len(value) > MAX_SUMMARY_CHARS:
            raise ChannelError(
                f"The summary is too long ({len(value)} chars, "
                f"max {MAX_SUMMARY_CHARS})"
            )
        if not value:
            return self.refresh(chat, force=True, save=save)
        chat.summary = value
        chat.summary_source = normalize_source(source) if source else "ai"
        if chat.summary_source not in SUMMARY_SOURCES:  # pragma: no cover - defensive
            chat.summary_source = "ai"
        chat.summary_updated_at = _now()
        if save:
            self._save(chat)
        logger.info(
            "Channel '%s': summary written by %s (%s)",
            getattr(chat, "id", ""),
            author or "unknown",
            chat.summary_source,
        )
        return self.summary(chat)

    # ---------------------------------------------------------------------
    # Payload
    # ---------------------------------------------------------------------
    def payload(self, chat: Any, *, refresh: bool = True) -> Dict[str, Any]:
        """
        Build the payload of the channel's summary + resources section.

        Args:
            chat: The channel chat.
            refresh: Regenerate the automatic summary when the channel has none
                (or when the stored one is automatic).

        Returns:
            Dict with ``chat_id``, ``name``, ``mode``, ``summary``,
            ``resources``, ``kinds`` and ``max_resources``.
        """
        if refresh and normalize_source(getattr(chat, "summary_source", "")) == "auto":
            self.refresh(chat)
        return {
            "chat_id": str(getattr(chat, "id", "") or ""),
            "name": str(getattr(chat, "name", "") or ""),
            "mode": str(getattr(chat, "mode", "") or ""),
            "is_channel": str(getattr(chat, "mode", "") or "") == "channel",
            "summary": self.summary(chat),
            "resources": [self.resource_payload(item) for item in self.resources(chat)],
            "kinds": [
                {"kind": kind, "icon": kind_icon(kind)} for kind in RESOURCE_KINDS
            ],
            "max_resources": MAX_RESOURCES,
        }
