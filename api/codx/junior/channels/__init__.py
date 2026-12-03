"""
Messenger channels: the summary and the linked resources of a channel chat.

A channel is a :class:`codx.junior.db.Chat` with ``mode='channel'``. This
package owns what a channel shows next to its messages:

* :mod:`codx.junior.channels.model` — the :class:`ChannelResource` model and the
  canonical resource kinds (file, url, chat, task, board, calendar, meet,
  computer, workspace).
* :mod:`codx.junior.channels.manager` — :class:`ChannelManager`, the only
  writer of ``Chat.summary`` and ``Chat.linked_resources``.
* :mod:`codx.junior.channels.meetings` — starting a meeting from a channel.

Consumers: ``codx/junior/api/channels.py`` (REST, used by the Messenger UI) and
``codx/junior/tools/channel_tools.py`` (the assistant). Neither of them touches
the chat document directly.

``meetings`` is intentionally NOT imported here: it pulls the meets package,
which the chat model must not need.
"""

from codx.junior.channels.manager import ChannelError, ChannelManager
from codx.junior.channels.model import (
    KIND_ICONS,
    MAX_RESOURCES,
    RESOURCE_KINDS,
    SUMMARY_SOURCES,
    ChannelResource,
    kind_icon,
    normalize_kind,
    normalize_source,
)

__all__ = [
    "ChannelError",
    "ChannelManager",
    "ChannelResource",
    "KIND_ICONS",
    "MAX_RESOURCES",
    "RESOURCE_KINDS",
    "SUMMARY_SOURCES",
    "kind_icon",
    "normalize_kind",
    "normalize_source",
]
