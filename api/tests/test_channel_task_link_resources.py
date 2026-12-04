"""Task links pinned to a channel carry the LIVE state of the task.

A channel can pin a ``task`` (a kanban chat) as a resource. The chip the user
clicks must navigate to that task AND tell, at a glance, how the task is doing:
its status and when its last message was written. That state cannot be frozen
at pin time (the task moves on), so it is resolved when the section is read:
:meth:`codx.junior.channels.manager.ChannelManager.resource_payload`.
"""

from __future__ import annotations

from types import SimpleNamespace

from codx.junior.channels.manager import ChannelManager
from codx.junior.channels.model import ChannelResource


class _Manager(ChannelManager):
    """ChannelManager whose task lookup is a plain dict (no project on disk)."""

    def __init__(self, chats: dict | None = None) -> None:
        super().__init__(None)
        self._chats = chats or {}

    def get(self, chat_id):  # noqa: D401 - test double
        return self._chats.get(chat_id)


def _task(status: str = "doing", name: str = "Fix the login", messages=None):
    return SimpleNamespace(
        id="6bde8a8c-b48e-4104-848a-1e3d55acc383",
        name=name,
        status=status,
        messages=messages or [],
    )


def test_a_task_resource_reports_name_status_and_last_message_time():
    last = SimpleNamespace(
        role="assistant",
        created_at="2026-12-04T07:00:00",
        updated_at="2026-12-04T07:05:00",
    )
    manager = _Manager({"6bde8a8c": _task(messages=[last])})
    resource = ChannelResource(kind="task", target="6bde8a8c")

    payload = manager.resource_payload(resource)

    assert payload["kind"] == "task"
    assert payload["target"] == "6bde8a8c"
    assert payload["task_name"] == "Fix the login"
    assert payload["task_status"] == "doing"
    assert payload["task_status_label"] == "In progress"
    # The newest message time, the value the "from now" label is computed from.
    assert payload["task_last_message_at"] == "2026-12-04T07:05:00"
    assert payload["task_last_message_from"] == "assistant"
    assert "task_missing" not in payload


def test_a_chat_resource_is_a_task_link_too():
    manager = _Manager({"c1": _task(status="done")})
    payload = manager.resource_payload(ChannelResource(kind="chat", target="c1"))

    assert payload["task_status_label"] == "Done"


def test_a_pin_to_a_missing_task_does_not_break_the_section():
    payload = _Manager().resource_payload(ChannelResource(kind="task", target="nope"))

    assert payload["task_missing"] is True
    assert "task_status" not in payload


def test_unknown_status_still_gets_a_readable_label():
    manager = _Manager({"t": _task(status="blocked_by_review")})
    payload = manager.resource_payload(ChannelResource(kind="task", target="t"))

    assert payload["task_status_label"] == "Blocked By Review"


def test_other_kinds_are_left_untouched():
    manager = _Manager()
    payload = manager.resource_payload(ChannelResource(kind="url", target="https://x.dev"))

    assert "task_status" not in payload
    assert payload["icon"] == "fa-solid fa-arrow-up-right-from-square"


def test_the_section_payload_uses_the_enriched_resources():
    """The REST payload (what the client reads) must use the live serialiser."""
    import inspect

    source = inspect.getsource(ChannelManager.payload)

    assert "self.resource_payload(item)" in source
